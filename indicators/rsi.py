"""Real-time Relative Strength Index indicator."""

from __future__ import annotations


class RSIIndicator:
    """Calculate RSI incrementally from streaming prices."""

    def __init__(self, period: int = 14) -> None:
        """Create an RSI indicator for the given period."""
        if period <= 0:
            raise ValueError("period must be positive")
        self.period = period
        self._previous_price: float | None = None
        self._avg_gain = 0.0
        self._avg_loss = 0.0
        self._samples = 0
        self._value: float | None = None

    @property
    def value(self) -> float | None:
        """Return latest RSI value."""
        return self._value

    @property
    def is_ready(self) -> bool:
        """Return whether enough price changes have been received."""
        return self._samples >= self.period

    def update(self, price: float) -> float | None:
        """Add a new price and return the current RSI value."""
        price = float(price)
        if self._previous_price is None:
            self._previous_price = price
            return self._value

        change = price - self._previous_price
        gain = max(change, 0.0)
        loss = max(-change, 0.0)

        if self._samples < self.period:
            self._avg_gain = ((self._avg_gain * self._samples) + gain) / (self._samples + 1)
            self._avg_loss = ((self._avg_loss * self._samples) + loss) / (self._samples + 1)
        else:
            self._avg_gain = ((self._avg_gain * (self.period - 1)) + gain) / self.period
            self._avg_loss = ((self._avg_loss * (self.period - 1)) + loss) / self.period

        self._samples += 1
        self._previous_price = price
        self._value = self._calculate_rsi()
        return self._value

    def reset(self) -> None:
        """Reset RSI state."""
        self._previous_price = None
        self._avg_gain = 0.0
        self._avg_loss = 0.0
        self._samples = 0
        self._value = None

    def _calculate_rsi(self) -> float:
        """Calculate RSI from current average gain and loss."""
        if self._avg_loss == 0:
            return 100.0
        relative_strength = self._avg_gain / self._avg_loss
        return 100.0 - (100.0 / (1.0 + relative_strength))
