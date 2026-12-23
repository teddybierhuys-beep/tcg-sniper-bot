"""Telegram delivery of stored notifications.

- Uses the official Bot API (sendMessage) with your own bot; the token comes from the
  environment (TELEGRAM_BOT_TOKEN) and is never stored in the database or logged.
- Each notification is sent at most once (sent_at is set after a successful send; the
  notification itself is unique per event through its dedupe_key).
- Demo notifications are never sent: no alert may be based on fictional data.
- Respects Telegram's rate limits: stops the run on HTTP 429 and tries again next minute.
- Goes to the main chat (Settings) and to every account's personal chat (Team page), with a
  button that opens the product page directly. Buying is always done by hand.
"""
import logging
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import redact
from app.models import Notification, Shop, User, UserSettings

log = logging.getLogger(__name__)

CATEGORIES = {
    "restock": "Weer op voorraad", "new_listing": "Nieuw te koop", "price_drop": "Goedkoper geworden",
    "opportunity": "Nieuwe kansen", "release": "Volgen voor een release begonnen",
    "new_page": "Nieuwe productpagina's bij een winkel",
}
MAX_PER_RUN = 20
MAX_AGE_HOURS = 6


class TelegramError(Exception):
    def __init__(self, message: str, rate_limited: bool = False):
        super().__init__(message)
        self.rate_limited = rate_limited


def configured() -> bool:
    return bool(get_settings().telegram_bot_token)


def _client() -> httpx.Client:
    return httpx.Client(timeout=10)


def send_text(chat_id: str, text: str, client: httpx.Client | None = None,
              button: tuple[str, str] | None = None) -> None:
    """Send a message; button = (label, https url) adds a tap-to-open button under it."""
    cfg = get_settings()
    if not cfg.telegram_bot_token:
        raise TelegramError("De Telegram-bot is nog niet ingesteld door de beheerder.")
    own = client is None
    client = client or _client()
    try:
        payload = {"chat_id": chat_id, "text": text[:4000], "link_preview_options": {"is_disabled": True}}
        if button and button[1].startswith("https://"):
            payload["reply_markup"] = {"inline_keyboard": [[{"text": button[0][:60], "url": button[1]}]]}
        r = client.post(f"{cfg.telegram_api_base}/bot{cfg.telegram_bot_token}/sendMessage", json=payload)
    except httpx.HTTPError as e:
        raise TelegramError(redact(f"Telegram is niet bereikbaar: {e}")) from e
    finally:
        if own:
            client.close()
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 429:
        retry = (data.get("parameters") or {}).get("retry_after")
        raise TelegramError(f"Telegram vraagt om {retry} seconden te wachten." if retry else "Telegram vraagt om even te wachten.",
                            rate_limited=True)
    if r.status_code != 200 or not data.get("ok"):
        raise TelegramError(redact(f"Telegram weigerde het bericht ({r.status_code}): {data.get('description', 'geen uitleg')}"))


def format_notification(n: Notification) -> str:
    lines = [n.title]
    if n.body:
        lines.append(n.body)
    if n.url:
        lines.append(n.url)
    lines.append("Kijk zelf op de winkelpagina voordat je koopt en houd je aan het maximum per klant.")
    return "\n".join(lines)


def button_for(db: Session, n: Notification) -> tuple[str, str] | None:
    if not n.url:
        return None
    shop = db.get(Shop, n.shop_id) if n.shop_id else None
    return (f"🛒 Open bij {shop.name}" if shop else "🛒 Open productpagina", n.url)


def recipients(db: Session, settings: UserSettings) -> list[str]:
    """Main chat (when switched on) plus each account's personal chat, without duplicates."""
    chats = [settings.telegram_chat_id] if settings.telegram_enabled and settings.telegram_chat_id else []
    chats += [c for c in db.scalars(select(User.telegram_chat_id).where(User.telegram_chat_id.is_not(None))).all()]
    return list(dict.fromkeys(c for c in chats if c))


def pending(db: Session, settings: UserSettings) -> list[Notification]:
    stmt = select(Notification).where(Notification.sent_at.is_(None), Notification.is_demo.is_(False))
    if settings.telegram_categories is not None:
        stmt = stmt.where(Notification.category.in_(settings.telegram_categories))
    # Never push stale alerts (e.g. after Telegram was off for a while): only the last few hours.
    stmt = stmt.where(Notification.created_at >= datetime.now(timezone.utc) - timedelta(hours=MAX_AGE_HOURS))
    return list(db.scalars(stmt.order_by(Notification.created_at).limit(MAX_PER_RUN)).all())


def deliver_pending(db: Session, settings: UserSettings, client: httpx.Client | None = None) -> int:
    """Send unsent notifications. Returns how many were sent."""
    chats = recipients(db, settings)
    if not (chats and configured()):
        return 0
    sent = 0
    for n in pending(db, settings):
        delivered, error = 0, None
        for chat in chats:
            try:
                send_text(chat, format_notification(n), client, button=button_for(db, n))
                delivered += 1
            except TelegramError as e:
                error = e
                if e.rate_limited:
                    break
        if error is not None:
            settings.telegram_last_error = str(error)
            log.warning("Telegram delivery problem: %s", error)
        if not delivered or (error is not None and error.rate_limited):
            db.commit()
            break  # try again next minute (one bad chat never blocks the others: they got it)
        n.sent_at = datetime.now(timezone.utc)
        settings.telegram_last_sent_at = n.sent_at
        if error is None:
            settings.telegram_last_error = None
        db.commit()
        sent += 1
    return sent
