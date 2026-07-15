from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from .config import AppConfig
from .device import event_from_lot
from .local_queue import LocalEventQueue
from .matcher import AddressMatcher
from .models import AuctionLot, MatchResult
from .notifier import ConsoleNotifier, Notifier
from .sources.factory import make_source
from .storage import Storage

log = logging.getLogger(__name__)


@dataclass(slots=True)
class RunStats:
    fetched: int = 0
    matched: int = 0
    queued: int = 0
    errors: int = 0


class AuctionMonitor:
    def __init__(self, config: AppConfig, queue: LocalEventQueue | None = None, dry_run: bool = False):
        self.config = config
        self.dry_run = dry_run
        self.matcher = AddressMatcher(config)
        self.storage = Storage(config.db_path)
        self.queue = queue or LocalEventQueue(config.vps.local_queue_db_path)
        self._owns_queue = queue is None
        self.notifiers: list[Notifier] = [ConsoleNotifier()] if dry_run else []

    def close(self) -> None:
        self.storage.close()
        if self._owns_queue:
            self.queue.close()

    def _handle_lot(self, lot: AuctionLot) -> tuple[bool, bool]:
        result = self.matcher.match(lot)
        is_new = self.storage.mark_seen(lot, result)
        if not result.matched:
            return False, False

        if self.dry_run:
            for notifier in self.notifiers:
                notifier.notify(lot, result)
            return True, False

        if not is_new:
            return True, False
        queued = self.queue.enqueue(event_from_lot(lot, result))
        if queued:
            log.info("Queued event: source=%s external_id=%s", lot.source, lot.lot_id or lot.url or lot.title[:80])
        return True, queued

    def run_once(self) -> RunStats:
        stats = RunStats()
        queries = self.matcher.generated_search_queries()
        log.info("Generated %d search queries", len(queries))
        for name, source_cfg in self.config.sources.items():
            if not source_cfg.enabled:
                continue
            source = make_source(name, source_cfg, self.config.user_agent)
            log.info("Checking source: %s", name)
            try:
                for lot in source.fetch(queries):
                    stats.fetched += 1
                    matched, notified = self._handle_lot(lot)
                    if matched:
                        stats.matched += 1
                    if notified:
                        stats.queued += 1
            except Exception as exc:  # noqa: BLE001
                stats.errors += 1
                log.exception("Source %s failed: %s", name, exc)
        log.info("Run finished: fetched=%s matched=%s queued=%s errors=%s", stats.fetched, stats.matched, stats.queued, stats.errors)
        return stats

    def run_loop(self) -> None:
        while True:
            self.run_once()
            time.sleep(max(self.config.check_interval_minutes, 1) * 60)
