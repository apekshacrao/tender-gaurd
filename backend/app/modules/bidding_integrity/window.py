# Owner: Shared | Module: Bidding Integrity
"""Bidding window: start/duration, and the freeze that locks uploads once bidding starts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class BiddingWindow:
    start: datetime
    duration_minutes: int

    def __post_init__(self) -> None:
        if self.duration_minutes <= 0:
            raise ValueError("duration_minutes must be positive")

    @property
    def end(self) -> datetime:
        return self.start + timedelta(minutes=self.duration_minutes)

    def is_upload_frozen(self, now: datetime) -> bool:
        """Uploads are locked from the moment bidding starts."""
        return now >= self.start

    def phase(self, now: datetime) -> str:
        if now < self.start:
            return "pre_bidding"
        if now < self.end:
            return "live"
        return "closed"
