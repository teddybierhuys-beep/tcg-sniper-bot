"""Telegram delivery of stored notifications.

- Uses the official Bot API (sendMessage) with your own bot; the token comes from the
  environment (TELEGRAM_BOT_TOKEN) and is never stored in the database or logged.
- Each notification is sent at most once (sent_at is set after a successful send; the
  notification itself is unique per event through its dedupe_key).
- Demo notifications are never sent: no alert may be based on fictional data.
- Respects Telegram's rate limits: stops the run on HTTP 429 and tries again next minute.
"""
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import redact
from app.models import Notification, UserSettings

log = logging.getLogger(__name__)

CATEGORIES = {
    "restock": "Restocks", "new_listing": "New listings", "price_drop": "Price drops",
    "opportunity": "New opportunities", "release": "Release monitoring started",
}
MAX_PER_RUN = 20
MAX_AGE_HOURS = 6


class TelegramError(Exception):
    pass


def configured() -> bool:
    return bool(get_settings().telegram_bot_token)


def _client() -> httpx.Client:
    return httpx.Client(timeout=10)


def send_text(chat_id: str, text: str, client: httpx.Client | None = None) -> None:
    cfg = get_settings()
    if not cfg.telegram_bot_token:
        raise TelegramError("TELEGRAM_BOT_TOKEN is not set on the server.")
    own = client is None
    client = client or _client()
    try:
        r = client.post(f"{cfg.telegram_api_base}/bot{cfg.telegram_bot_token}/sendMessage",
                        json={"chat_id": chat_id, "text": text[:4000], "link_preview_options": {"is_disabled": True}})
    except httpx.HTTPError as e:
        raise TelegramError(redact(f"Could not reach Telegram: {e}")) from e
    finally:
        if own:
            client.close()
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 429:
        retry = (data.get("parameters") or {}).get("retry_after")
        raise TelegramError(f"Telegram rate limit reached; retry after {retry} s." if retry else "Telegram rate limit reached.")
    if r.status_code != 200 or not data.get("ok"):
        raise TelegramError(redact(f"Telegram refused the message ({r.status_code}): {data.get('description', 'no details')}"))


def format_notification(n: Notification) -> str:
    lines = [n.title]
    if n.body:
        lines.append(n.body)
    if n.url:
        lines.append(n.url)
    lines.append("Always check the shop page yourself before buying.")
    return "\n".join(lines)


def pending(db: Session, settings: UserSettings) -> list[Notification]:
    stmt = select(Notification).where(Notification.sent_at.is_(None), Notification.is_demo.is_(False))
    if settings.telegram_categories is not None:
        stmt = stmt.where(Notification.category.in_(settings.telegram_categories))
    # Never push stale alerts (e.g. after Telegram was off for a while): only the last few hours.
    stmt = stmt.where(Notification.created_at >= datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS))
    return list(db.scalars(stmt.order_by(Notification.created_at).limit(MAX_PER_RUN)).all())


def deliver_pending(db: Session, settings: UserSettings, client: httpx.Client | None = None) -> int:
    """Send unsent notifications. Returns how many were sent."""
    if not (settings.telegram_enabled and settings.telegram_chat_id and configured()):
        return 0
    sent = 0
    for n in pending(db, settings):
        try:
            send_text(settings.telegram_chat_id, format_notification(n), client)
        except TelegramError as e:
            settings.telegram_last_error = str(e)
            db.commit()
            log.warning("Telegram delivery stopped: %s", e)
            break
        n.sent_at = datetime.now(timezone.utc)
        settings.telegram_last_sent_at = n.sent_at
        settings.telegram_last_error = None
        db.commit()
        sent += 1
    return sent
