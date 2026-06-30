"""Typed TWAP signal models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class TwapDirection(StrEnum):
    """Normalized direction for a detected TWAP order."""

    LONG = "LONG"
    SHORT = "SHORT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class TwapSignal:
    """Parsed TWAP alert received from Telegram."""

    coin: str
    direction: TwapDirection
    size: float | None
    duration_minutes: float | None
    received_at: datetime
    raw_text: str
    source: str = "telegram"
    message_id: int | None = None

    @property
    def notional_size(self) -> float | None:
        """Return the parsed TWAP size when present."""
        return self.size
