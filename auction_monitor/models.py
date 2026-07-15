from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class AuctionLot:
    source: str
    title: str
    url: str
    text: str = ""
    address: str = ""
    price: str = ""
    bid_period: str = ""
    status: str = ""
    lot_id: str = ""
    published_at: str = ""
    source_type: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def stable_id(self) -> str:
        if self.lot_id:
            return f"{self.source}:{self.lot_id}"
        if self.url:
            return f"{self.source}:{self.url}"
        return f"{self.source}:{self.title}:{self.address}"

    def combined_text(self) -> str:
        parts = [
            self.title,
            self.address,
            self.text,
            self.price,
            self.bid_period,
            self.status,
            self.published_at,
            self.source_type,
        ]
        return "\n".join(p for p in parts if p)


@dataclass(slots=True)
class MatchResult:
    matched: bool
    score: int
    confidence: str
    reasons: list[str]
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class FoundMatch:
    lot: AuctionLot
    result: MatchResult
    first_seen_at: datetime
