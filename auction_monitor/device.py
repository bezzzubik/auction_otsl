from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from .config import AppConfig, apply_remote_config
from .local_queue import LocalEventQueue
from .models import AuctionLot, MatchResult
from .vps_client import VpsApiClient

log = logging.getLogger(__name__)

META_LAST_HEARTBEAT_AT = "last_successful_heartbeat_at"
META_LAST_EVENTS_SENT_AT = "last_successful_events_sent_at"
META_LAST_CONFIG_FETCH_AT = "last_successful_config_fetch_at"
META_LAST_ACTIVITY_AT = "last_successful_activity_at"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def parse_price(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))

    text = str(value).strip().replace("\u00a0", " ")
    if not text:
        return None
    match = re.search(r"[-+]?\d[\d\s.,]*", text)
    if not match:
        return None

    raw = match.group(0).strip(" .,")
    raw = re.sub(r"\s+", "", raw)
    if not raw:
        return None

    comma = raw.rfind(",")
    dot = raw.rfind(".")
    if comma >= 0 and dot >= 0:
        decimal_sep = "," if comma > dot else "."
        thousands_sep = "." if decimal_sep == "," else ","
        raw = raw.replace(thousands_sep, "").replace(decimal_sep, ".")
    elif comma >= 0:
        fractional = raw.rsplit(",", 1)[1]
        raw = raw.replace(",", ".") if 0 < len(fractional) <= 2 else raw.replace(",", "")
    elif dot >= 0:
        fractional = raw.rsplit(".", 1)[1]
        if not (0 < len(fractional) <= 2):
            raw = raw.replace(".", "")

    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)

    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass

    for fmt in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def decimal_to_json_number(value: Decimal | None) -> int | float | None:
    if value is None:
        return None
    if value == value.to_integral_value():
        return int(value)
    return float(value)


def datetime_to_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def normalize_event_payload(event: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ValueError("event payload must be an object")

    normalized = dict(event)
    source = str(normalized.get("source") or "").strip()
    external_id = str(normalized.get("external_id") or "").strip()
    if not source:
        raise ValueError("event source is required")
    if not external_id:
        raise ValueError("event external_id is required")

    normalized["source"] = source
    normalized["external_id"] = external_id
    normalized["price"] = decimal_to_json_number(parse_price(normalized.get("price")))
    normalized["published_at"] = datetime_to_iso(parse_datetime(normalized.get("published_at")))
    observed_at = parse_datetime(normalized.get("observed_at")) or datetime.now(timezone.utc)
    normalized["observed_at"] = datetime_to_iso(observed_at)
    if not isinstance(normalized.get("raw"), dict):
        normalized["raw"] = {}
    return normalized


def external_id_for_lot(lot: AuctionLot) -> str:
    if lot.lot_id:
        return str(lot.lot_id)
    if lot.url:
        return lot.url
    return lot.stable_id()


def currency_from_price(price: str) -> str:
    text = price.lower()
    if "₽" in text or "руб" in text or "rub" in text:
        return "RUB"
    if "$" in text or "usd" in text:
        return "USD"
    if "€" in text or "eur" in text:
        return "EUR"
    return ""


def event_from_lot(lot: AuctionLot, result: MatchResult) -> dict[str, Any]:
    raw = dict(lot.raw or {})
    raw.update({
        "address": lot.address,
        "text": lot.text,
        "bid_period": lot.bid_period,
        "source_type": lot.source_type,
        "match": {
            "score": result.score,
            "confidence": result.confidence,
            "reasons": result.reasons,
            "warnings": result.warnings,
        },
    })
    price = parse_price(lot.price)
    return {
        "source": lot.source,
        "external_id": external_id_for_lot(lot),
        "title": lot.title,
        "url": lot.url,
        "status": lot.status,
        "price": decimal_to_json_number(price),
        "currency": currency_from_price(str(lot.price or "")),
        "published_at": datetime_to_iso(parse_datetime(lot.published_at)),
        "observed_at": utc_now(),
        "raw": raw,
    }


def fetch_config_if_due(config: AppConfig, queue: LocalEventQueue, client: VpsApiClient, force: bool = False) -> bool:
    last = parse_iso_datetime(queue.get_meta(META_LAST_CONFIG_FETCH_AT))
    now_dt = datetime.now(timezone.utc)
    due = last is None or (now_dt - last).total_seconds() >= config.vps.config_refresh_interval_seconds
    if not force and not due:
        return False
    data = client.fetch_config()
    apply_remote_config(config, data)
    queue.set_meta(META_LAST_CONFIG_FETCH_AT, utc_now())
    log.info("VPS config fetched successfully")
    return True


def send_pending(config: AppConfig, queue: LocalEventQueue, client: VpsApiClient) -> int:
    sent = 0
    batches = 0
    max_batches = max(int(config.vps.send_max_batches_per_cycle), 1)
    while queue.has_pending() and batches < max_batches:
        rows = queue.get_pending_batch(config.vps.batch_size)
        if not rows:
            break
        ids: list[int] = []
        events: list[dict[str, Any]] = []
        skipped_ids: list[int] = []
        for row in rows:
            row_id = int(row["id"])
            try:
                events.append(normalize_event_payload(row["payload"]))
                ids.append(row_id)
            except ValueError as exc:
                skipped_ids.append(row_id)
                log.warning("Skipping invalid queued event id=%s error=%s", row_id, sanitize_log_text(str(exc)))
        if skipped_ids:
            queue.mark_skipped(skipped_ids, "invalid event payload")
        if not events:
            break
        try:
            client.send_events_batch(events)
        except Exception as exc:  # noqa: BLE001
            queue.mark_failed(ids, sanitize_log_text(str(exc)))
            log.warning("Pending events delivery failed: batch_size=%s error=%s", len(events), sanitize_log_text(str(exc)))
            break
        queue.mark_sent(ids)
        now = utc_now()
        queue.set_meta(META_LAST_EVENTS_SENT_AT, now)
        queue.set_meta(META_LAST_HEARTBEAT_AT, now)
        queue.set_meta(META_LAST_ACTIVITY_AT, now)
        sent += len(events)
        batches += 1
        log.info("Sent %s pending events to VPS", len(events))
    if queue.has_pending() and batches >= max_batches:
        log.info("Pending delivery paused after %s batch attempts in this cycle", batches)
    return sent


def send_heartbeat_if_due(config: AppConfig, queue: LocalEventQueue, client: VpsApiClient, force: bool = False) -> bool:
    if queue.has_pending():
        log.info("Heartbeat skipped because pending events must be delivered first")
        return False
    last = parse_iso_datetime(queue.get_meta(META_LAST_HEARTBEAT_AT))
    now_dt = datetime.now(timezone.utc)
    if not force and last is not None:
        elapsed = (now_dt - last).total_seconds()
        if elapsed < config.vps.heartbeat_interval_seconds:
            log.info("Heartbeat skipped: last successful heartbeat was %.0f seconds ago", elapsed)
            return False
    client.send_heartbeat()
    now = utc_now()
    queue.set_meta(META_LAST_HEARTBEAT_AT, now)
    queue.set_meta(META_LAST_ACTIVITY_AT, now)
    log.info("Heartbeat sent to VPS")
    return True


def sanitize_log_text(text: str) -> str:
    return re.sub(r"Bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer ***", text)
