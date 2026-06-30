"""Real-time Average True Range indicator."""

from __future__ import annotations


class ATRIndicator:
    """Calculate ATR from streaming OHLC candles using Wilder smoothing."""

    def __init__(self, period: int = 14) -> None:
        """Create an ATR indicator for the given period."""
        if period <= 0:
            raise ValueError("period must be positive")
        self.period = period
        self._value: float | None = None
        self._previous_close: float | None = None
        self._samples = 0

    @property
    def value(self) -> float | None:
        """Return latest ATR value."""
        return self._value

    @property
    def is_ready(self) -> bool:
        """Return whether enough candles have been received for the period."""
        return self._samples >= self.period

    def update(self, high: float, low: float, close: float) -> float:
        """Add one OHLC candle and return updated ATR."""
        high = float(high)
        low = float(low)
        close = float(close)
        if high < low:
            raise ValueError("high cannot be lower than low")

        true_range = self._true_range(high, low)
        if self._value is None:
            self._value = true_range
        elif self._samples < self.period:
            self._value = ((self._value * self._samples) + true_range) / (self._samples + 1)
        else:
            self._value = ((self._value * (self.period - 1)) + true_range) / self.period

        self._previous_close = close
        self._samples += 1
        return self._value

    def reset(self) -> None:
        """Reset ATR state."""
        self._value = None
        self._previous_close = None
        self._samples = 0

    def _true_range(self, high: float, low: float) -> float:
        """Calculate true range for one candle."""
        if self._previous_close is None:
            return high - low
        return max(high - low, abs(high - self._previous_close), abs(low - self._previous_close))
