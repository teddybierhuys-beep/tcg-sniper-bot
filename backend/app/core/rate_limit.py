"""Rate limits (slowapi), counted per visitor.

On Render the request passes Cloudflare and Render's own proxy (and in the free setup also the
Next.js server) before it reaches the API, so the connection's address is one of Render's internal
10.x addresses and every visitor would share one counter. Cloudflare puts the visitor's real
address in the True-Client-IP header and overwrites any value the visitor sends, so that header is
used when it is present (setting CLIENT_IP_HEADER; empty = use the connection's address).
"""
import ipaddress

from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from app.core.config import get_settings


def client_ip(request: Request) -> str:
    header = get_settings().client_ip_header
    if header:
        value = request.headers.get(header, "").split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
    return get_remote_address(request)


limiter = Limiter(key_func=client_ip, default_limits=[get_settings().default_rate_limit])
