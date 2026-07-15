from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from auction_monitor.models import AuctionLot


class Source(ABC):
    name: str

    @abstractmethod
    def fetch(self, queries: list[str]) -> Iterable[AuctionLot]:
        raise NotImplementedError
