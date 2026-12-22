"""Security middleware: response headers, cross-site request protection and a size limit."""
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# Server-to-server calls that never use the login cookie and verify themselves (Mollie posts a
# form with only a payment id; the payment is then fetched from Mollie).
WEBHOOKS = {"/api/billing/webhook"}

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


MAX_BODY_BYTES = 256 * 1024   # the longest real request (feedback, notes) is a few kilobytes


class BodyLimitMiddleware:
    """Refuses oversized requests, before they are read into the small server's memory. The announced
    size is checked first; what really comes in is counted too, because the announcement can be missing."""

    def __init__(self, app: ASGIApp, limit: int = MAX_BODY_BYTES):
        self.app, self.limit = app, limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        refuse = JSONResponse({"detail": "Dit verzoek is te groot."}, status_code=413, headers={"Connection": "close"})
        announced = dict(scope["headers"]).get(b"content-length", b"0")
        if not announced.isdigit() or int(announced) > self.limit:
            return await refuse(scope, receive, send)
        chunks, size, more = [], 0, True
        if scope["method"] not in UNSAFE:
            return await self.app(scope, receive, send)
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            size += len(message.get("body", b""))
            if size > self.limit:
                return await refuse(scope, receive, send)
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": b"".join(chunks), "more_body": False}

        await self.app(scope, replay, send)


def _origin(value: str) -> str:
    parts = urlsplit(value)
    return f"{parts.scheme}://{parts.netloc}".lower()


class SecurityMiddleware(BaseHTTPMiddleware):
    """- Rejects state-changing requests that come from another website (Origin/Referer check).
    - Requires JSON for request bodies, so a plain HTML form on another site can't post here.
    - Adds security headers and stops caching of API responses."""

    def __init__(self, app, allowed_origins: list[str], hsts: bool = False):
        super().__init__(app)
        self.allowed = {_origin(o) for o in allowed_origins if o}
        self.hsts = hsts

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in UNSAFE and request.url.path not in WEBHOOKS:
            source = request.headers.get("origin") or request.headers.get("referer")
            if source and _origin(source) not in self.allowed and _origin(source) != _origin(str(request.base_url)):
                return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
            has_body = request.headers.get("content-length", "0") not in ("", "0") or "transfer-encoding" in request.headers
            ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if has_body and ctype != "application/json":
                return JSONResponse({"detail": "Requests must be sent as JSON"}, status_code=415)
        response = await call_next(request)
        for k, v in HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        if self.hsts:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response
