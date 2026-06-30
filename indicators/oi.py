"""Real-time Open Interest indicator."""

from __future__ import annotations

from collections import deque


class OpenInterestIndicator:
    """Track current Open Interest and its rolling change."""

    def __init__(self, window: int = 20) -> None:
        """Create an Open Interest tracker with a fixed rolling window."""
        if window <= 0:
            raise ValueError("window must be positive")
        self._values: deque[float] = deque(maxlen=window)
        self._timestamps_ms: deque[int | None] = deque(maxlen=window)

    @property
    def value(self) -> float | None:
        """Return the latest Open Interest value."""
        return self._values[-1] if self._values else None

    @property
    def previous_value(self) -> float | None:
        """Return the previous Open Interest value when available."""
        return self._values[-2] if len(self._values) >= 2 else None

    @property
    def change(self) -> float:
        """Return absolute Open Interest change from the previous update."""
        if self.value is None or self.previous_value is None:
            return 0.0
        return self.value - self.previous_value

    @property
    def change_pct(self) -> float:
        """Return percentage Open Interest change from the previous update."""
        previous = self.previous_value
        if previous in (None, 0):
            return 0.0
        return (self.change / previous) * 100.0

    def update(self, open_interest: float, timestamp_ms: int | None = None) -> float:
        """Add a new Open Interest value and return the latest value."""
        self._values.append(float(open_interest))
        self._timestamps_ms.append(timestamp_ms)
        return self._values[-1]

    def reset(self) -> None:
        """Clear all stored Open Interest values."""
        self._values.clear()
        self._timestamps_ms.clear()
