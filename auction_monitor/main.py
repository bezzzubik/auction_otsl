from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import threading

from .config import AppConfig, load_config
from .device import META_LAST_CONFIG_FETCH_AT, fetch_config_if_due, send_heartbeat_if_due, send_pending, utc_now
from .local_queue import LocalEventQueue
from .matcher import AddressMatcher
from .monitor import AuctionMonitor
from .vps_client import VpsApiClient

log = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="RU device мониторинга торгов для схемы RU device -> VPS")
    p.add_argument(
        "command",
        nargs="?",
        choices=["run-once", "send-pending", "send-heartbeat", "fetch-config", "daemon"],
        help="Режим запуска. По умолчанию: run-once",
    )
    p.add_argument("--config", default="config.yaml", help="Путь к config.yaml")
    p.add_argument("--once", action="store_true", help="Совместимость: один запуск и выход")
    p.add_argument("--loop", action="store_true", help="Совместимость: циклический daemon-режим")
    p.add_argument("--dry-run", action="store_true", help="Печатать найденное, но не ставить события в очередь и не слать VPS")
    p.add_argument("--show-queries", action="store_true", help="Показать поисковые запросы и выйти")
    p.add_argument("--log-level", default="INFO", help="DEBUG, INFO, WARNING, ERROR")
    return p


def _resolve_command(args: argparse.Namespace) -> str:
    if args.loop:
        return "daemon"
    if args.once:
        return "run-once"
    return args.command or "run-once"


def _make_client(config: AppConfig) -> VpsApiClient:
    return VpsApiClient(config.vps)


def ensure_vps_available(client: VpsApiClient) -> bool:
    if client.check_health():
        return True
    log.warning("VPS is unavailable, skipping VPS requests until the next cycle")
    return False


def run_monitor_once(config: AppConfig, queue: LocalEventQueue, dry_run: bool) -> int:
    monitor = AuctionMonitor(config, queue=queue, dry_run=dry_run)
    try:
        stats = monitor.run_once()
    finally:
        monitor.close()
    return stats.queued


def run_device_cycle(config: AppConfig, queue: LocalEventQueue, client: VpsApiClient, dry_run: bool = False, force_config: bool = False) -> None:
    if not dry_run and not ensure_vps_available(client):
        return

    try:
        fetch_config_if_due(config, queue, client, force=force_config)
    except Exception as exc:  # noqa: BLE001
        log.warning("Cannot fetch VPS config, using local config for this cycle: %s", exc)

    queued_now = run_monitor_once(config, queue, dry_run=dry_run)
    if dry_run:
        return
    if not ensure_vps_available(client):
        return

    sent_now = send_pending(config, queue, client)
    if queued_now == 0 and sent_now == 0:
        send_heartbeat_if_due(config, queue, client)


def run_daemon(config: AppConfig, queue: LocalEventQueue, client: VpsApiClient, dry_run: bool = False) -> None:
    stop = threading.Event()

    def _stop(signum: int, _frame: object) -> None:
        log.info("Received signal %s, stopping after current cycle", signum)
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    first = True
    while not stop.is_set():
        run_device_cycle(config, queue, client, dry_run=dry_run, force_config=first)
        first = False
        interval = max(config.check_interval_minutes, 1) * 60
        stop.wait(interval)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config(args.config)
    if args.show_queries:
        matcher = AddressMatcher(config)
        for q in matcher.generated_search_queries():
            print(q)
        return 0

    command = _resolve_command(args)
    queue = LocalEventQueue(config.vps.local_queue_db_path)
    try:
        if args.dry_run and command in {"run-once", "daemon"}:
            run_monitor_once(config, queue, dry_run=True)
            return 0

        client = _make_client(config)

        if command == "fetch-config":
            if not ensure_vps_available(client):
                return 1
            data = client.fetch_config()
            from .config import apply_remote_config

            apply_remote_config(config, data)
            queue.set_meta(META_LAST_CONFIG_FETCH_AT, utc_now())
            print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))
        elif command == "send-pending":
            if not ensure_vps_available(client):
                return 1
            send_pending(config, queue, client)
        elif command == "send-heartbeat":
            if not ensure_vps_available(client):
                return 1
            sent = send_pending(config, queue, client)
            if sent == 0:
                send_heartbeat_if_due(config, queue, client, force=True)
        elif command == "daemon":
            run_daemon(config, queue, client, dry_run=False)
        else:
            run_device_cycle(config, queue, client, dry_run=False, force_config=True)
    finally:
        queue.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
