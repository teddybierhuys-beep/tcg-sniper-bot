"""A polite HTTP client for permitted public pages.

- Identifies itself honestly (no browser impersonation).
- Obeys robots.txt (cached per host).
- Waits a minimum interval between requests to the same host.
- Retries only transient failures (timeouts, 5xx) with exponential backoff.
- Treats 403 / 429 / bot challenges as "blocked": stops, never works around them.
"""
import logging
import threading
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.adapters.base import AdapterError, BlockedError
from app.core.config import get_settings

log = logging.getLogger(__name__)

CHALLENGE_MARKERS = ("captcha", "cf-challenge", "challenge-platform", "incapsula", "px-captcha",
                     "are you a robot", "access denied", "queue-it")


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
                                    follow_redirects=True, max_redirects=5)
        self._robots: dict[str, RobotFileParser | None] = {}
        self._last_request: dict[str, float] = {}
        self._lock = threading.Lock()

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
                r = self._client.get(base + "/robots.txt")
                if r.status_code in (401, 403):
                    self._robots[base] = None          # robots.txt itself forbidden -> treat as disallow
                elif r.status_code >= 400:
                    parser.parse([])                   # no robots.txt -> everything allowed
                    self._robots[base] = parser
                else:
                    parser.parse(r.text.splitlines())
                    self._robots[base] = parser
            except httpx.HTTPError as e:
                raise AdapterError(f"Could not read robots.txt: {e.__class__.__name__}") from e
        parser = self._robots[base]
        return parser is not None and parser.can_fetch(self.user_agent, url)

    def get(self, url: str) -> httpx.Response:
        if urlsplit(url).scheme not in ("http", "https"):
            raise AdapterError("Only http(s) URLs can be scanned", retryable=False)
        if not self.allowed_by_robots(url):
            raise BlockedError("robots.txt does not allow automated access to this page")
        host = urlsplit(url).netloc
        last_error: AdapterError | None = None
        for attempt in range(self.retries + 1):
            if attempt:
                self._sleep(self.backoff_base * (2 ** (attempt - 1)))
            self._wait_turn(host)
            try:
                r = self._client.get(url)
            except httpx.TimeoutException:
                last_error = AdapterError("Timed out")
                continue
            except httpx.HTTPError as e:
                last_error = AdapterError(f"Connection failed: {e.__class__.__name__}")
                continue
            if r.status_code == 429:
                raise BlockedError("Shop asked us to slow down (HTTP 429)", http_status=429)
            if r.status_code in (401, 403):
                raise BlockedError(f"Access refused (HTTP {r.status_code}), probably bot protection", http_status=r.status_code)
            if r.status_code == 404:
                raise AdapterError("Product page not found (HTTP 404)", retryable=False, http_status=404)
            if r.status_code >= 500:
                last_error = AdapterError(f"Shop server error (HTTP {r.status_code})", http_status=r.status_code)
                continue
            body_start = r.text[:20000].lower()
            if any(m in body_start for m in CHALLENGE_MARKERS) and "application/ld+json" not in body_start:
                raise BlockedError("Page shows a bot check / queue. Not bypassed: use manual checks for this shop",
                                   http_status=r.status_code)
            return r
        assert last_error is not None
        raise last_error
