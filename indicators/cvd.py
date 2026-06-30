"""Real-time Cumulative Volume Delta indicator."""

from __future__ import annotations


class CVDIndicator:
    """Accumulate buy volume minus sell volume from trade flow."""

    def __init__(self) -> None:
        """Create a CVD accumulator."""
        self._value = 0.0
        self._buy_volume = 0.0
        self._sell_volume = 0.0

    @property
    def value(self) -> float:
        """Return cumulative volume delta."""
        return self._value

    @property
    def buy_volume(self) -> float:
        """Return cumulative aggressive buy volume."""
        return self._buy_volume

    @property
    def sell_volume(self) -> float:
        """Return cumulative aggressive sell volume."""
        return self._sell_volume

    def update(self, side: str, size: float) -> float:
        """Update CVD with one trade and return the new CVD value."""
        signed_size = self._signed_size(side, size)
        if signed_size >= 0:
            self._buy_volume += signed_size
        else:
            self._sell_volume += abs(signed_size)
        self._value += signed_size
        return self._value

    def reset(self) -> None:
        """Reset CVD and cumulative volume counters."""
        self._value = 0.0
        self._buy_volume = 0.0
        self._sell_volume = 0.0

    @staticmethod
    def _signed_size(side: str, size: float) -> float:
        """Convert a Hyperliquid trade side into signed volume."""
        normalized = side.upper()
        if normalized in {"B", "BUY", "BID", "LONG"}:
            return float(size)
        if normalized in {"A", "SELL", "ASK", "SHORT"}:
            return -float(size)
        raise ValueError(f"unknown trade side: {side}")
