"""Feature engineering utilities for AI signal prediction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from database.models import SignalRecord
else:
    SignalRecord = Any
from indicators.realtime import IndicatorSnapshot
from twap_detector import TwapDirection, TwapSignal

FEATURE_NAMES = (
    "twap",
    "price",
    "open_interest",
    "funding",
    "volume",
    "cvd",
    "liquidity",
    "score",
    "direction_long",
    "direction_short",
)


@dataclass(frozen=True, slots=True)
class FeatureVector:
    """Named numeric feature vector used by the AI model."""

    names: tuple[str, ...]
    values: tuple[float, ...]

    def as_dict(self) -> dict[str, float]:
        """Return features as a mapping for explanations."""
        return dict(zip(self.names, self.values, strict=True))


def features_from_record(record: SignalRecord) -> FeatureVector:
    """Build model features from a stored historical signal record."""
    direction = (record.direction or "").upper()
    values = (
        _num(record.twap),
        _num(record.price),
        _num(record.open_interest),
        _num(record.funding),
        _num(record.volume),
        _num(record.cvd),
        _num(record.liquidity),
        _num(record.score),
        1.0 if direction == "LONG" else 0.0,
        1.0 if direction == "SHORT" else 0.0,
    )
    return FeatureVector(names=FEATURE_NAMES, values=values)


def features_from_signal(
    *,
    twap: TwapSignal,
    indicators: IndicatorSnapshot,
    score: float,
    price: float | None = None,
    funding: float | None = None,
) -> FeatureVector:
    """Build model features from the current live signal context."""
    values = (
        _num(twap.size),
        _num(price if price is not None else indicators.vwap or indicators.ema),
        _num(indicators.open_interest),
        _num(funding),
        _num(indicators.rolling_volume),
        _num(indicators.cvd),
        _num(indicators.liquidity),
        _num(score),
        1.0 if twap.direction == TwapDirection.LONG else 0.0,
        1.0 if twap.direction == TwapDirection.SHORT else 0.0,
    )
    return FeatureVector(names=FEATURE_NAMES, values=values)


def is_completed_record(record: SignalRecord) -> bool:
    """Return whether a record has enough outcome data for training."""
    return record.profit is not None and record.max_drawdown is not None


def success_label(record: SignalRecord) -> int:
    """Return binary success label based on positive realized profit."""
    return 1 if (record.profit or 0.0) > 0 else 0


def _num(value: float | None) -> float:
    """Convert optional numeric values to model-safe floats."""
    return 0.0 if value is None else float(value)
