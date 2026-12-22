"""A polite HTTP client for permitted public pages.

- Identifies itself honestly (no browser impersonation).
- Obeys robots.txt (cached per host).
- Waits a minimum interval between requests to the same host.
- Retries only transient failures (timeouts, 5xx) with exponential backoff.
- Only opens public addresses, and follows a redirect only within the shop's own website.
- Treats 403 / 429 / bot challenges as "blocked": stops, never works around them.
"""
import ipaddress
import logging
import socket
import threading
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.adapters.base import AdapterError, BlockedError
from app.core.config import get_settings

log = logging.getLogger(__name__)

CHALLENGE_MARKERS = ("captcha", "cf-challenge", "challenge-platform", "incapsula", "px-captcha",
                     "are you a robot", "access denied", "queue-it")


MAX_REDIRECTS = 5


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def same_site(url: str, website: str) -> bool:
    """True when url is on the website itself or one of its subdomains, on the normal web port."""
    host, site = _host(url), _host(website)
    try:
        parts = urlsplit(url)
        plain = parts.username is None and parts.port in (None, 80, 443, urlsplit(website).port)
    except ValueError:
        return False
    return bool(host and site) and plain and (host == site or host.endswith("." + site))


def is_public(host: str) -> bool:
    """False when a name or address leads to our own server or network (127.0.0.1, 10.x, ...)."""
    try:
        addresses = [ipaddress.ip_address(host.strip("[]"))]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in socket.getaddrinfo(host, None)]
        except (OSError, UnicodeError):
            return True   # unknown name: the request itself will fail
    return all(a.is_global for a in addresses)


class PoliteClient:
    def __init__(self, transport: httpx.BaseTransport | None = None, sleep=time.sleep, clock=time.monotonic):
        cfg = get_settings()
        self.user_agent = cfg.scanner_user_agent
        self.min_interval = cfg.scanner_min_host_interval_seconds
        self.retries = cfg.scanner_retries
        self.backoff_base = cfg.scanner_backoff_seconds
        self._sleep, self._clock = sleep, clock
        self._client = httpx.Client(transport=transport, timeout=httpx.Timeout(cfg.scanner_timeout_seconds),
                                    headers={"User-Agent": self.user_agent, "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8"},
                                    follow_redirects=False)
        # Test transports answer for made-up shop names, so there is nothing to look up.
        self._check_address = transport is None
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last_request: dict[str, float] = {}
        self._lock = threading.Lock()

    def _fetch(self, url: str) -> httpx.Response:
        """GET, following redirects only within the same website."""
        request = self._client.build_request("GET", url)
        for _ in range(MAX_REDIRECTS + 1):
            if self._check_address and not is_public(request.url.host):
                raise AdapterError("Dit adres is geen openbare website", retryable=False)
            r = self._client.send(request)
            if r.next_request is None:
                return r
            if not same_site(str(r.next_request.url), url):
                raise AdapterError("De pagina stuurt door naar een andere website. Controleer de link.", retryable=False,
                                   http_status=r.status_code)
            request = r.next_request
        raise AdapterError("De pagina blijft doorsturen", retryable=False)

    def close(self) -> None:
        self._client.close()

    def _wait_turn(self, host: str) -> None:
        with self._lock:
            last = self._last_request.get(host)
            if last is not None:
                wait = self.min_interval - (self._clock() - last)
                if wait > 0:
                    self._sleep(wait)
            self._last_request[host] = self._clock()

    def allowed_by_robots(self, url: str) -> bool:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            parser = RobotFileParser()
            try:
                self._wait_turn(parts.netloc)
                r = self._fetch(base + "/robots.txt")
                if r.status_code in (401, 403):
                    self._robots[base] = None          # robots.txt itself forbidden -> treat as disallow
                elif r.status_code >= 400:
                    parser.parse([])                   # no robots.txt -> everything allowed
                    self._robots[base] = parser
                else:
                    parser.parse(r.text.splitlines())
                    self._robots[base] = parser
            except httpx.HTTPError as e:
                raise AdapterError(f"robots.txt was niet te lezen: {e.__class__.__name__}") from e
        parser = self._robots[base]
        return parser is not None and parser.can_fetch(self.user_agent, url)

    def get(self, url: str) -> httpx.Response:
        if urlsplit(url).scheme not in ("http", "https"):
            raise AdapterError("Alleen gewone weblinks (http of https) kunnen", retryable=False)
        if not self.allowed_by_robots(url):
            message = "De winkel staat niet toe dat deze pagina automatisch wordt gelezen (robots.txt)"
            if self.allowed_by_robots(urljoin(url, "/")):
                raise AdapterError(message, retryable=False)   # only this page: the rest of the shop is fine
            raise BlockedError(message)
        host = urlsplit(url).netloc
        last_error: AdapterError | None = None
        for attempt in range(self.retries + 1):
            if attempt:
                self._sleep(self.backoff_base * (2 ** (attempt - 1)))
            self._wait_turn(host)
            try:
                r = self._fetch(url)
            except httpx.TimeoutException:
                last_error = AdapterError("De winkel reageerde niet op tijd")
                continue
            except httpx.HTTPError as e:
                last_error = AdapterError(f"Geen verbinding met de winkel: {e.__class__.__name__}")
                continue
            if r.status_code == 429:
                raise BlockedError("De winkel vraagt om minder vaak te kijken (HTTP 429)", http_status=429)
            if r.status_code in (401, 403):
                raise BlockedError(f"Toegang geweigerd (HTTP {r.status_code}), waarschijnlijk robotbeveiliging", http_status=r.status_code)
            if r.status_code == 404:
                raise AdapterError("Productpagina bestaat niet (HTTP 404)", retryable=False, http_status=404)
            if r.status_code >= 500:
                last_error = AdapterError(f"Storing bij de winkel (HTTP {r.status_code})", http_status=r.status_code)
                continue
            body_start = r.text[:20000].lower()
            if any(m in body_start for m in CHALLENGE_MARKERS) and "application/ld+json" not in body_start:
                raise BlockedError("De pagina toont een robotcontrole of wachtrij. Controleer deze winkel zelf",
                                   http_status=r.status_code)
            return r
        assert last_error is not None
        raise last_error
