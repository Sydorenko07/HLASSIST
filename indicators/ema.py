"""Real-time Exponential Moving Average indicator."""

from __future__ import annotations


class EMAIndicator:
    """Calculate EMA incrementally from streaming prices."""

    def __init__(self, period: int = 20) -> None:
        """Create an EMA indicator for the given period."""
        if period <= 0:
            raise ValueError("period must be positive")
        self.period = period
        self.multiplier = 2.0 / (period + 1)
        self._value: float | None = None
        self._samples = 0

    @property
    def value(self) -> float | None:
        """Return the latest EMA value."""
        return self._value

    @property
    def is_ready(self) -> bool:
        """Return whether enough samples have been received for the period."""
        return self._samples >= self.period

    def update(self, price: float) -> float:
        """Add a new price and return the updated EMA."""
        price = float(price)
        if self._value is None:
            self._value = price
        else:
            self._value = (price - self._value) * self.multiplier + self._value
        self._samples += 1
        return self._value

    def reset(self) -> None:
        """Reset EMA state."""
        self._value = None
        self._samples = 0
