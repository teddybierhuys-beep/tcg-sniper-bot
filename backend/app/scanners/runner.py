"""The scan runner: checks every watched product at a shop, stores what it saw, detects
changes and queues notifications. A failure at one shop never affects another."""
import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.adapters.base import AdapterError, BlockedError, Observation
from app.adapters.registry import ADAPTERS, build_adapter
from app.core.config import get_settings
from app.core.nl import STOCK_NL, euro
from app.models import (
    ConnectionStatus, PokemonSet, ReleaseSchedule, ScheduleStatus, MonitoringMethod, Notification, PriceHistory, PriceKind, Product, ProductWatchlist,
    ScannerLog, ScanResult, Shop, StockSnapshot, StockStatus, UserSettings, Workspace,
)
from app.scanners.http import PoliteClient, same_site
from app.services.billing import has_access
from app.services.matching import normalize_gtin

log = logging.getLogger(__name__)
scan_lock = threading.Lock()  # one scan at a time: scheduler and "scan now" never overlap

AUTOMATED_METHODS = (MonitoringMethod.public_page, MonitoringMethod.official_api, MonitoringMethod.product_feed)
MAX_BACKOFF = timedelta(hours=24)


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def eligibility(shop: Shop) -> str | None:
    """None if the shop may be scanned automatically, otherwise the reason why not."""
    if shop.connection_status == ConnectionStatus.unsupported or shop.monitoring_method == MonitoringMethod.unsupported:
        return "Automatisch controleren mag niet van deze winkel"
    if shop.monitoring_method not in AUTOMATED_METHODS:
        return "Deze winkel controleer je zelf via de link"
    if not shop.adapter_key or shop.adapter_key not in ADAPTERS:
        return "Er is nog geen leesmethode gekozen"
    if not shop.automation_permitted or not shop.terms_checked_at:
        return "Bevestig eerst dat automatisch controleren mag"
    return None


def scanner_state(shop: Shop, now: datetime | None = None) -> tuple[str, str]:
    """(state, explanation). States: active, paused, error, unsupported, waiting."""
    now = now or datetime.now(timezone.utc)
    if shop.connection_status == ConnectionStatus.paused:
        return "paused", "Gepauzeerd"
    reason = eligibility(shop)
    if reason:
        return "unsupported", reason
    if shop.connection_status == ConnectionStatus.error:
        return "error", shop.last_error or "De laatste controle is mislukt"
    nxt = _aware(shop.next_scan_at)
    if nxt and nxt > now:
        return "waiting", f"Volgende controle om {nxt.isoformat()}"
    return "active", "Wordt zo gecontroleerd"


def scan_targets(db: Session, shop_id: int) -> list[ProductWatchlist]:
    return db.scalars(
        select(ProductWatchlist).join(Product)
        .where(ProductWatchlist.shop_id == shop_id, ProductWatchlist.is_active, Product.is_monitored,
               ProductWatchlist.product_url.is_not(None))
        .options(selectinload(ProductWatchlist.product).selectinload(Product.identifiers))
    ).all()


@dataclass
class ShopScanSummary:
    shop_id: int
    checked: int = 0
    succeeded: int = 0
    failed: int = 0
    blocked: bool = False
    events: int = 0
    skipped_reason: str | None = None


def release_boost_active(db: Session, shop: Shop, now: datetime) -> bool:
    """True when this shop watches a product of a set that is being released right now: from
    release_boost_days_before before the release date until release_boost_days_after after it,
    or within the same window after its release schedule switched monitoring on."""
    cfg = get_settings()
    # Release mode switched on by hand (by this business, or, for the shared scanner, by any business)
    manual_until = _aware(db.scalar(select(func.max(UserSettings.release_boost_until))))
    if manual_until and now <= manual_until:
        return True
    today = now.date()
    targets = scan_targets(db, shop.id)
    set_ids = {w.product.set_id for w in targets if w.product.set_id}
    if not set_ids:
        return False
    for st in db.scalars(select(PokemonSet).where(PokemonSet.id.in_(set_ids))).all():
        if st.release_date and (st.release_date - timedelta(days=cfg.release_boost_days_before)
                                <= today <= st.release_date + timedelta(days=cfg.release_boost_days_after)):
            return True
    for sch in db.scalars(select(ReleaseSchedule).where(ReleaseSchedule.set_id.in_(set_ids),
                                                        ReleaseSchedule.status == ScheduleStatus.active)).all():
        started = _aware(sch.activated_at)
        if started and started <= now <= started + timedelta(days=cfg.release_boost_days_after):
            return True
    return False


def effective_interval(db: Session, shop: Shop, now: datetime) -> timedelta:
    minutes = shop.scan_interval_minutes
    if release_boost_active(db, shop, now):
        minutes = min(minutes, get_settings().scanner_release_interval_minutes)
    return timedelta(minutes=minutes)


def _notify(db: Session, category: str, key: str, title: str, body: str, w: ProductWatchlist) -> bool:
    """Insert a notification for the watch list's business unless it already has this event."""
    if db.scalar(select(Notification.id).where(Notification.dedupe_key == key,
                                               Notification.workspace_id == w.workspace_id)):
        return False
    db.add(Notification(category=category, title=title, body=body, product_id=w.product_id, shop_id=w.shop_id,
                        url=w.product_url, dedupe_key=key, workspace_id=w.workspace_id))
    return True


def _record(db: Session, group: list[ProductWatchlist], obs: Observation, observed_at: datetime, source: str,
            platform_ids: set[int]) -> int:
    """Store the observation and alert every business that watches this product page. Returns the
    number of new events.

    A page that the app owner linked to the product counts for everyone and is stored once. A page
    that only customers linked could be the wrong page (or a made-up one), so what it shows is
    stored for those customers alone and never changes what others see."""
    product = group[0].product
    if product.workspace_id is not None or any(w.workspace_id in platform_ids for w in group):
        return _record_for(db, product.workspace_id, group, obs, observed_at, source)
    events = 0
    for wid in sorted({w.workspace_id for w in group}):
        events += _record_for(db, wid, [w for w in group if w.workspace_id == wid], obs, observed_at, source)
    return events


def _record_for(db: Session, owner: int | None, group: list[ProductWatchlist], obs: Observation, observed_at: datetime,
                source: str) -> int:
    """Store for one owner: a business, or None = shared with everyone."""
    w = group[0]
    prev = db.scalar(select(StockSnapshot).where(StockSnapshot.product_id == w.product_id,
                                                 StockSnapshot.shop_id == w.shop_id, StockSnapshot.is_demo.is_(False),
                                                 StockSnapshot.workspace_id == owner)
                     .order_by(StockSnapshot.observed_at.desc()).limit(1))
    snap = StockSnapshot(product_id=w.product_id, shop_id=w.shop_id, observed_at=observed_at,
                         stock_status=obs.stock_status, price_cents=obs.price_cents, currency=obs.currency,
                         product_url=w.product_url, source=source, workspace_id=owner)
    db.add(snap)
    last_price = db.scalar(select(PriceHistory.price_cents).where(
        PriceHistory.product_id == w.product_id, PriceHistory.shop_id == w.shop_id, PriceHistory.kind == PriceKind.retail,
        PriceHistory.is_demo.is_(False), PriceHistory.workspace_id == owner).order_by(PriceHistory.observed_at.desc()).limit(1))
    if obs.price_cents is not None and obs.price_cents != last_price:
        db.add(PriceHistory(product_id=w.product_id, shop_id=w.shop_id, kind=PriceKind.retail,
                            price_cents=obs.price_cents, currency=obs.currency, source=source, observed_at=observed_at,
                            workspace_id=owner))
    db.flush()

    name, shop = w.product.name, w.shop.name
    price_txt = f" voor {euro(obs.price_cents)}" if obs.price_cents is not None else ""
    found = []   # (category, key, title, body without the per-business shop limit, add limit?)
    now_in = obs.stock_status == StockStatus.in_stock
    if now_in and prev is None:
        found.append(("new_listing", f"new_listing:{w.product_id}:{w.shop_id}", f"Op voorraad: {name} bij {shop}",
                      f"Bij de eerste controle meteen te koop{price_txt}.", True))
    elif now_in and prev.stock_status != StockStatus.in_stock:
        found.append(("restock", f"restock:{w.product_id}:{w.shop_id}:{snap.id}", f"Weer op voorraad: {name} bij {shop}",
                      f"Weer te koop{price_txt}.", True))
    if obs.stock_status == StockStatus.preorder and (prev is None or prev.stock_status != StockStatus.preorder):
        found.append(("restock", f"preorder:{w.product_id}:{w.shop_id}:{snap.id}", f"Pre-order open: {name} bij {shop}",
                      f"Nu vooraf te bestellen{price_txt}.", True))
    if obs.price_cents is not None and last_price is not None and obs.price_cents < last_price:
        found.append(("price_drop", f"price_drop:{w.product_id}:{w.shop_id}:{snap.id}", f"Goedkoper: {name} bij {shop}",
                      f"Van {euro(last_price)} naar {euro(obs.price_cents)}.", False))
    events = 0
    for category, key, title, body, with_limit in found:
        new = 0
        for watch in group:
            limit_txt = f" Maximaal {watch.max_per_order} per bestelling." if with_limit and watch.max_per_order else ""
            new += _notify(db, category, key, title, body + limit_txt, watch)
        events += 1 if new else 0
    return events


Group = list[ProductWatchlist]   # everyone who follows one product page
NEVER = datetime.min.replace(tzinfo=timezone.utc)
TICK = timedelta(minutes=1)      # how often the scheduler looks for work


def _last_check(group: Group) -> datetime:
    return min(_aware(w.last_checked_at) or NEVER for w in group)


def _due_at(group: Group, interval: timedelta) -> datetime:
    last = _last_check(group)
    return last if last == NEVER else last + interval


def fair_turn(groups: list[Group], due: list[Group], platform_ids: set[int], size: int) -> list[Group]:
    """Which of the `due` pages to read this turn, at most `size`.

    Every business gets one page in turn, its longest unchecked page first, so somebody who follows
    thousands of pages only uses the time that others leave over. The business that waited longest
    goes first; with more businesses than places, the others are first next time."""
    last_turn: dict[int, datetime] = {}
    for g in groups:
        for w in g:
            last_turn[w.workspace_id] = max(last_turn.get(w.workspace_id, NEVER), _aware(w.last_checked_at) or NEVER)
    queues: dict[int, list[Group]] = {}
    for g in sorted(due, key=_last_check, reverse=True):   # reversed: pop() takes the oldest
        for wid in {w.workspace_id for w in g}:
            queues.setdefault(wid, []).append(g)
    order = sorted(queues, key=lambda wid: (wid not in platform_ids, last_turn[wid], wid))
    chosen: dict[int, Group] = {}
    while len(chosen) < size and any(queues.values()):
        for wid in order:
            queue = queues[wid]
            while queue and id(queue[-1]) in chosen:   # already read for another business
                queue.pop()
            if queue and len(chosen) < size:
                g = queue.pop()
                chosen[id(g)] = g
    turn = list(chosen.values())

    # A turn with pages of only one customer says little about the shop: their links may simply be
    # wrong. Add a page of the app owner (or else of somebody else), so that one customer's mistakes
    # never make a working shop look broken.
    who = {w.workspace_id for g in turn for w in g}
    if len(who) == 1 and not who & platform_ids:
        others = [g for g in groups if any(w.workspace_id not in who for w in g)]
        if others:
            check = min(others, key=lambda g: (not any(w.workspace_id in platform_ids for w in g), _last_check(g)))
            turn = [check, *turn[:max(size - 1, 1)]]
    # The app owner's pages first, so a customer's wrong link can never keep them from being checked.
    return sorted(turn, key=lambda g: not any(w.workspace_id in platform_ids for w in g))


def scan_shop(db: Session, shop: Shop, client: PoliteClient, now_fn=lambda: datetime.now(timezone.utc),
              due_only: bool = False) -> ShopScanSummary:
    """Read one turn of pages at this shop. due_only: skip pages that were checked recently."""
    summary = ShopScanSummary(shop_id=shop.id)
    reason = eligibility(shop)
    if reason or shop.connection_status == ConnectionStatus.paused:
        summary.skipped_reason = reason or "Paused"
        return summary
    adapter = build_adapter(shop.adapter_key, client)
    errors: list[str] = []
    # One check per product page, however many businesses watch it.
    by_page: dict[tuple[int, str], Group] = {}
    pages: dict[str, Observation] = {}   # a page that belongs to several products is still read once
    workspaces = db.scalars(select(Workspace)).all()
    platform_ids = {ws.id for ws in workspaces if ws.is_platform}
    with_access = {ws.id for ws in workspaces if has_access(ws)}   # not after a trial or subscription ended
    for watch in scan_targets(db, shop.id):
        if watch.workspace_id in with_access:
            by_page.setdefault((watch.product_id, watch.product_url), []).append(watch)
    groups = list(by_page.values())
    start = now_fn()
    interval = effective_interval(db, shop, start)
    due = [g for g in groups if not due_only or _due_at(g, interval) <= start + TICK]
    turn = fair_turn(groups, due, platform_ids, get_settings().scanner_pages_per_turn)
    turn_ids = {id(g) for g in turn}
    # When the pages that are not read this turn have to be read (noted now: a failed page resets the session).
    waiting = [_due_at(g, interval) for g in groups if id(g) not in turn_ids]
    read_ids: list[int] = []
    for group in turn:
        w = group[0]
        read_ids += [x.id for x in group]
        # The log of a business's own product, or of a page only one business follows, is theirs.
        watchers = {x.workspace_id for x in group}
        log_owner = w.product.workspace_id or (None if watchers & platform_ids or len(watchers) > 1 else w.workspace_id)
        summary.checked += 1
        started = now_fn()
        t0 = time.monotonic()
        try:
            if not same_site(w.product_url, shop.website):
                raise AdapterError(f"De productlink hoort niet bij {shop.name}. Controleer de link.",
                                   retryable=False)
            obs = pages.get(w.product_url) or adapter.check(w.product_url)
            pages[w.product_url] = obs
            expected = w.product.gtin
            found = normalize_gtin(obs.gtin) if obs.gtin else None
            if expected and found and expected != found:
                raise AdapterError(f"De EAN op de pagina ({obs.gtin}) is een andere dan die van het product. Controleer de link.",
                                   retryable=False, http_status=obs.http_status)
            observed_at = now_fn()
            summary.events += _record(db, group, obs, observed_at, shop.adapter_key, platform_ids)
            db.add(ScannerLog(shop_id=shop.id, product_id=w.product_id, workspace_id=log_owner, started_at=started, finished_at=observed_at,
                              result=ScanResult.success, http_status=obs.http_status,
                              duration_ms=int((time.monotonic() - t0) * 1000),
                              message=STOCK_NL[obs.stock_status.value] + (f", {euro(obs.price_cents)}" if obs.price_cents is not None else "")))
            db.commit()
            summary.succeeded += 1
        except IntegrityError:
            db.rollback()
            summary.failed += 1
            errors.append("Dubbele meting overgeslagen")
        except AdapterError as e:
            db.rollback()
            summary.failed += 1
            errors.append(str(e))
            db.add(ScannerLog(shop_id=shop.id, product_id=w.product_id, workspace_id=log_owner, started_at=started, finished_at=now_fn(),
                              result=ScanResult.error, message=str(e)[:1000], http_status=e.http_status,
                              duration_ms=int((time.monotonic() - t0) * 1000)))
            db.commit()
            if isinstance(e, BlockedError) and e.http_status != 429 and summary.succeeded and not watchers & platform_ids:
                # The shop works, only this customer's page is refused: stop following that page
                # instead of stopping the shop for every business.
                for x in group:
                    x.is_active = False
                    _notify(db, "restock", f"refused:{x.id}:{started:%Y%m%d%H%M}", f"Volgen gestopt: {w.product.name}"[:200],
                            f"{shop.name} weigert deze pagina ({e}). Controleer de link.", x)
                db.commit()
                continue
            if isinstance(e, BlockedError):
                summary.blocked = True
                break  # stop immediately: never keep knocking on a door that says no
        except Exception as e:  # unexpected bug: isolate it to this product
            db.rollback()
            log.exception("Unexpected scanner error (shop %s, product %s)", shop.id, w.product_id)
            summary.failed += 1
            errors.append(f"Fout in de app: {e.__class__.__name__}")
            db.add(ScannerLog(shop_id=shop.id, product_id=w.product_id, workspace_id=log_owner, started_at=started, finished_at=now_fn(),
                              result=ScanResult.error, message=f"Fout in de app: {e.__class__.__name__}"))
            db.commit()

    now = now_fn()
    db.execute(update(ProductWatchlist).where(ProductWatchlist.id.in_(read_ids)).values(last_checked_at=now))
    # Pages left over? Then this shop gets another turn after the other shops.
    next_turn = max(now, min([now + interval, *waiting]))
    if summary.succeeded and not summary.blocked:
        shop.consecutive_failures = 0
        shop.connection_status = ConnectionStatus.active
        shop.last_successful_scan_at = now
        shop.last_error = f"{summary.failed} {'product' if summary.failed == 1 else 'producten'} mislukt: {errors[0]}" if errors else None
        shop.next_scan_at = next_turn
    elif summary.checked:
        shop.consecutive_failures += 1
        shop.last_error = errors[0] if errors else "Controle mislukt"
        if summary.blocked or shop.consecutive_failures >= 3:
            shop.connection_status = ConnectionStatus.error
        shop.next_scan_at = now + min(interval * (2 ** min(shop.consecutive_failures, 6)), MAX_BACKOFF)
    else:
        shop.next_scan_at = next_turn  # nothing to scan yet
    db.commit()
    log.info("Scanned shop %s: %s", shop.name, summary)
    return summary


def scan_due_shops(db: Session, client: PoliteClient, now: datetime | None = None) -> list[ShopScanSummary]:
    now = now or datetime.now(timezone.utc)
    results = []
    for shop in db.scalars(select(Shop).where(Shop.is_demo.is_(False))).all():
        if eligibility(shop) or shop.connection_status in (ConnectionStatus.paused, ConnectionStatus.error):
            continue
        nxt = _aware(shop.next_scan_at)
        if nxt and nxt > now:
            continue
        try:
            results.append(scan_shop(db, shop, client, due_only=True))
        except Exception:
            db.rollback()
            log.exception("Shop scan crashed: %s", shop.name)
    return results
