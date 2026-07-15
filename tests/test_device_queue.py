import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import auction_monitor.main as device_main
from auction_monitor.config import AppConfig, TargetAddress, VpsConfig
from auction_monitor.device import (
    META_LAST_ACTIVITY_AT,
    META_LAST_EVENTS_SENT_AT,
    META_LAST_HEARTBEAT_AT,
    parse_datetime,
    parse_price,
    send_heartbeat_if_due,
    send_pending,
)
from auction_monitor.local_queue import LocalEventQueue
from auction_monitor.vps_client import VpsApiClient


def make_config(tmp_path):
    return AppConfig(
        target=TargetAddress(),
        sources={},
        vps=VpsConfig(
            base_url="http://127.0.0.1:8080",
            device_token="secret-token",
            local_queue_db_path=str(tmp_path / "queue.sqlite3"),
            heartbeat_interval_seconds=43200,
            batch_size=10,
            request_max_attempts=1,
            retry_backoff_base_seconds=0.01,
        ),
    )


def sample_event(external_id="lot-1"):
    return {
        "source": "test-source",
        "external_id": external_id,
        "title": "Комната",
        "url": "https://example.test/lot-1",
        "status": "PUBLISHED",
        "price": "1000 руб.",
        "currency": "RUB",
        "published_at": "",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "raw": {"x": "y"},
    }


class FakeDeviceClient:
    def __init__(self, fail_events=False):
        self.fail_events = fail_events
        self.sent_batches = []
        self.heartbeats = 0

    def send_events_batch(self, events):
        if self.fail_events:
            raise RuntimeError("network is down")
        self.sent_batches.append(events)

    def send_heartbeat(self):
        self.heartbeats += 1


class HealthGateClient(FakeDeviceClient):
    def __init__(self, health_results):
        super().__init__()
        self.health_results = list(health_results)
        self.fetches = 0

    def check_health(self):
        return self.health_results.pop(0)

    def fetch_config(self):
        self.fetches += 1
        return {}


def test_local_queue_deduplicates_events(tmp_path):
    queue = LocalEventQueue(str(tmp_path / "queue.sqlite3"))
    try:
        assert queue.enqueue(sample_event())
        assert not queue.enqueue(sample_event())
        assert queue.pending_count() == 1
    finally:
        queue.close()


def test_events_are_not_lost_when_vps_fails(tmp_path):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    try:
        queue.enqueue(sample_event())
        sent = send_pending(config, queue, FakeDeviceClient(fail_events=True))
        assert sent == 0
        assert queue.pending_count() == 1
    finally:
        queue.close()


def test_parse_price_rubles_with_spaces():
    assert parse_price("2 782 000 ₽") == Decimal("2782000")


def test_parse_price_rubles_with_decimal_comma():
    assert parse_price("1 250 000,50 руб.") == Decimal("1250000.50")


def test_parse_datetime_empty_published_at_returns_none():
    assert parse_datetime("") is None


def test_parse_datetime_accepts_iso_datetime():
    parsed = parse_datetime("2026-07-14T19:48:00+03:00")
    assert parsed is not None
    assert parsed.isoformat() == "2026-07-14T19:48:00+03:00"


def test_heartbeat_sent_when_no_events(tmp_path):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    client = FakeDeviceClient()
    try:
        assert send_heartbeat_if_due(config, queue, client)
        assert client.heartbeats == 1
        assert queue.get_meta(META_LAST_HEARTBEAT_AT)
    finally:
        queue.close()


def test_heartbeat_is_not_sent_more_often_than_interval(tmp_path):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    client = FakeDeviceClient()
    try:
        queue.set_meta(META_LAST_HEARTBEAT_AT, datetime.now(timezone.utc).isoformat())
        assert not send_heartbeat_if_due(config, queue, client)
        assert client.heartbeats == 0
    finally:
        queue.close()


def test_heartbeat_is_not_sent_while_pending_exists(tmp_path):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    client = FakeDeviceClient()
    try:
        queue.set_meta(META_LAST_HEARTBEAT_AT, (datetime.now(timezone.utc) - timedelta(days=2)).isoformat())
        queue.enqueue(sample_event())
        assert not send_heartbeat_if_due(config, queue, client)
        assert client.heartbeats == 0
    finally:
        queue.close()


def test_successful_event_delivery_updates_activity_time(tmp_path):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    client = FakeDeviceClient()
    try:
        queue.enqueue(sample_event())
        assert send_pending(config, queue, client) == 1
        assert queue.pending_count() == 0
        assert queue.get_meta(META_LAST_EVENTS_SENT_AT)
        assert queue.get_meta(META_LAST_HEARTBEAT_AT)
        assert queue.get_meta(META_LAST_ACTIVITY_AT)
    finally:
        queue.close()


def test_invalid_event_does_not_break_batch_delivery(tmp_path):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    client = FakeDeviceClient()
    invalid = sample_event("invalid-1")
    invalid["source"] = ""
    try:
        queue.enqueue(sample_event("valid-1"))
        queue.enqueue(invalid)
        queue.enqueue(sample_event("valid-2"))

        assert send_pending(config, queue, client) == 2
        assert queue.pending_count() == 0
        assert len(client.sent_batches) == 1
        assert [event["external_id"] for event in client.sent_batches[0]] == ["valid-1", "valid-2"]
        assert client.sent_batches[0][0]["price"] == 1000
        assert client.sent_batches[0][0]["published_at"] is None
    finally:
        queue.close()


def test_cycle_keeps_new_events_pending_when_health_fails_before_send(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    client = HealthGateClient([True, False])

    def fake_run_monitor_once(_config, queue_arg, dry_run=False):
        assert not dry_run
        queue_arg.enqueue(sample_event())
        return 1

    def fail_send_pending(*_args, **_kwargs):
        raise AssertionError("send_pending must not run when VPS health check fails")

    monkeypatch.setattr(device_main, "run_monitor_once", fake_run_monitor_once)
    monkeypatch.setattr(device_main, "send_pending", fail_send_pending)

    try:
        device_main.run_device_cycle(config, queue, client, dry_run=False, force_config=True)
        assert queue.pending_count() == 1
        assert client.fetches == 1
    finally:
        queue.close()


class FakeResponse:
    status_code = 200
    text = "ok"

    def json(self):
        return {}


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.calls = []

    def request(self, method, url, timeout=None, **kwargs):
        self.calls.append((method, url, timeout, kwargs, dict(self.headers)))
        return FakeResponse()


def test_token_is_added_to_header_but_not_logged(tmp_path, caplog):
    config = make_config(tmp_path)
    session = FakeSession()
    client = VpsApiClient(config.vps, session=session)
    with caplog.at_level(logging.DEBUG):
        client.send_heartbeat()

    headers = session.calls[0][4]
    assert headers["Authorization"] == "Bearer secret-token"
    assert "secret-token" not in caplog.text


def test_health_check_uses_health_endpoint(tmp_path):
    config = make_config(tmp_path)
    session = FakeSession()
    client = VpsApiClient(config.vps, session=session)

    assert client.check_health()

    method, url, timeout, _, _ = session.calls[0]
    assert method == "GET"
    assert url == "http://127.0.0.1:8080/health"
    assert timeout == config.vps.request_timeout
