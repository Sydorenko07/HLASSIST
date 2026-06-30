"""Real-time Liquidity Zones indicator."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LiquidityZone:
    """Price area with unusually concentrated orderbook liquidity."""

    side: str
    price: float
    size: float
    distance_pct: float


class LiquidityZonesIndicator:
    """Find high-liquidity bid and ask zones near the current mid price."""

    def __init__(self, depth: int = 20, min_size_multiplier: float = 1.5) -> None:
        """Create a liquidity zone detector."""
        if depth <= 0:
            raise ValueError("depth must be positive")
        if min_size_multiplier <= 0:
            raise ValueError("min_size_multiplier must be positive")
        self.depth = depth
        self.min_size_multiplier = min_size_multiplier
        self._zones: list[LiquidityZone] = []
        self._total_liquidity = 0.0

    @property
    def zones(self) -> list[LiquidityZone]:
        """Return detected liquidity zones from the last update."""
        return list(self._zones)

    @property
    def value(self) -> float:
        """Return total detected liquidity size from the last update."""
        return self._total_liquidity

    def update(self, bids: Sequence[object], asks: Sequence[object]) -> list[LiquidityZone]:
        """Update liquidity zones from orderbook levels."""
        parsed_bids = self._parse_levels(bids[: self.depth])
        parsed_asks = self._parse_levels(asks[: self.depth])
        mid_price = self._mid_price(parsed_bids, parsed_asks)
        if mid_price is None:
            self._zones = []
            self._total_liquidity = 0.0
            return []

        zones = []
        zones.extend(self._detect_side("bid", parsed_bids, mid_price))
        zones.extend(self._detect_side("ask", parsed_asks, mid_price))
        self._zones = sorted(zones, key=lambda zone: zone.size, reverse=True)
        self._total_liquidity = sum(zone.size for zone in self._zones)
        return self.zones

    def reset(self) -> None:
        """Clear last liquidity zone state."""
        self._zones = []
        self._total_liquidity = 0.0

    def _detect_side(
        self, side: str, levels: list[tuple[float, float]], mid_price: float
    ) -> list[LiquidityZone]:
        """Detect large levels on one side of the book."""
        if not levels:
            return []
        average_size = sum(size for _, size in levels) / len(levels)
        threshold = average_size * self.min_size_multiplier
        return [
            LiquidityZone(
                side=side,
                price=price,
                size=size,
                distance_pct=abs(price - mid_price) / mid_price * 100.0,
            )
            for price, size in levels
            if size >= threshold
        ]

    @staticmethod
    def _parse_levels(levels: Sequence[object]) -> list[tuple[float, float]]:
        """Parse orderbook levels from objects or dictionaries."""
        parsed = []
        for level in levels:
            if isinstance(level, dict):
                price = float(level.get("price", level.get("px", 0.0)))
                size = float(level.get("size", level.get("sz", 0.0)))
            else:
                price = float(getattr(level, "price"))
                size = float(getattr(level, "size"))
            parsed.append((price, size))
        return parsed

    @staticmethod
    def _mid_price(bids: list[tuple[float, float]], asks: list[tuple[float, float]]) -> float | None:
        """Calculate mid price from the best bid and ask."""
        if not bids or not asks:
            return None
        return (bids[0][0] + asks[0][0]) / 2.0
