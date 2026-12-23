"""Sending e-mail (password reset, waiting list, changed address) through Resend's HTTP API.

Without RESEND_API_KEY and MAIL_FROM nothing is sent and configured() is False."""
import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)


def configured() -> bool:
    cfg = get_settings()
    return bool(cfg.resend_api_key and cfg.mail_from)


def send(to: str, subject: str, text: str, client: httpx.Client | None = None) -> bool:
    cfg = get_settings()
    if not configured():
        return False
    own = client is None
    client = client or httpx.Client(timeout=10)
    try:
        r = client.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {cfg.resend_api_key}"},
                        json={"from": cfg.mail_from, "to": [to], "subject": subject, "text": text,
                              **({"reply_to": cfg.support_email} if cfg.support_email else {})})
        if r.status_code >= 400:
            log.warning("E-mail not sent (%s)", r.status_code)
            return False
        return True
    except httpx.HTTPError:
        log.warning("E-mail service not reachable")
        return False
    finally:
        if own:
            client.close()
