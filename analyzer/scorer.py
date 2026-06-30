"""Weighted scoring system for TWAP-based trading signals."""

from __future__ import annotations

from dataclasses import dataclass, field

from indicators.realtime import IndicatorSnapshot
from twap_detector.types import TwapDirection, TwapSignal


@dataclass(frozen=True, slots=True)
class ScoreWeights:
    """Maximum score allocation for every signal component."""

    twap_size: float = 30.0
    twap_duration: float = 20.0
    open_interest: float = 15.0
    funding: float = 10.0
    cvd: float = 10.0
    orderbook: float = 10.0
    liquidity: float = 5.0
    volume: float = 5.0
    final_cap: float = 100.0


@dataclass(frozen=True, slots=True)
class ScoringThresholds:
    """Thresholds used to convert raw market values into component scores."""

    strong_twap_size: float = 5_000_000.0
    strong_twap_duration_minutes: float = 60.0
    strong_open_interest_change_pct: float = 5.0
    strong_funding_abs: float = 0.001
    strong_cvd: float = 10_000.0
    strong_orderbook_imbalance: float = 0.35
    strong_liquidity: float = 100_000.0
    strong_volume: float = 25_000.0


@dataclass(frozen=True, slots=True)
class ComponentScore:
    """Score contribution and explanation for one component."""

    name: str
    value: float | None
    score: float
    max_score: float
    reason: str


@dataclass(frozen=True, slots=True)
class SignalScore:
    """Complete scoring result for a signal."""

    coin: str
    direction: TwapDirection
    score: float
    raw_score: float
    components: tuple[ComponentScore, ...] = field(default_factory=tuple)

    @property
    def reasons(self) -> tuple[str, ...]:
        """Return human-readable reasons for non-zero component scores."""
        return tuple(component.reason for component in self.components if component.score > 0)

    def component_map(self) -> dict[str, ComponentScore]:
        """Return component scores keyed by component name."""
        return {component.name: component for component in self.components}


class SignalScorer:
    """Calculate a weighted 0-100 score for TWAP trading signals."""

    def __init__(
        self,
        weights: ScoreWeights | None = None,
        thresholds: ScoringThresholds | None = None,
    ) -> None:
        """Create a scorer with configurable weights and thresholds."""
        self.weights = weights or ScoreWeights()
        self.thresholds = thresholds or ScoringThresholds()

    def score(
        self,
        twap: TwapSignal,
        indicators: IndicatorSnapshot,
        *,
        funding: float | None = None,
    ) -> SignalScore:
        """Score one TWAP signal against the latest realtime indicators."""
        self._validate_coin(twap, indicators)
        components = (
            self._score_twap_size(twap),
            self._score_twap_duration(twap),
            self._score_open_interest(indicators),
            self._score_funding(funding),
            self._score_cvd(twap.direction, indicators.cvd),
            self._score_orderbook(twap.direction, indicators.orderbook_imbalance),
            self._score_liquidity(indicators.liquidity),
            self._score_volume(indicators.rolling_volume),
        )
        raw_score = sum(component.score for component in components)
        final_score = min(raw_score, self.weights.final_cap)
        return SignalScore(
            coin=twap.coin.upper(),
            direction=twap.direction,
            score=round(final_score, 2),
            raw_score=round(raw_score, 2),
            components=components,
        )

    def _score_twap_size(self, twap: TwapSignal) -> ComponentScore:
        """Score TWAP notional size."""
        score = self._linear_score(twap.size, self.thresholds.strong_twap_size, self.weights.twap_size)
        return ComponentScore(
            name="twap_size",
            value=twap.size,
            score=score,
            max_score=self.weights.twap_size,
            reason=f"TWAP size score {score:.2f}/{self.weights.twap_size:.0f}",
        )

    def _score_twap_duration(self, twap: TwapSignal) -> ComponentScore:
        """Score TWAP duration."""
        score = self._linear_score(
            twap.duration_minutes,
            self.thresholds.strong_twap_duration_minutes,
            self.weights.twap_duration,
        )
        return ComponentScore(
            name="twap_duration",
            value=twap.duration_minutes,
            score=score,
            max_score=self.weights.twap_duration,
            reason=f"TWAP duration score {score:.2f}/{self.weights.twap_duration:.0f}",
        )

    def _score_open_interest(self, indicators: IndicatorSnapshot) -> ComponentScore:
        """Score Open Interest expansion using percentage change."""
        value = indicators.open_interest_change_pct
        score = self._linear_score(
            abs(value),
            self.thresholds.strong_open_interest_change_pct,
            self.weights.open_interest,
        )
        return ComponentScore(
            name="open_interest",
            value=value,
            score=score,
            max_score=self.weights.open_interest,
            reason=f"OI change {value:.2f}% adds {score:.2f} points",
        )

    def _score_funding(self, funding: float | None) -> ComponentScore:
        """Score funding pressure by absolute funding magnitude."""
        score = self._linear_score(
            abs(funding) if funding is not None else None,
            self.thresholds.strong_funding_abs,
            self.weights.funding,
        )
        return ComponentScore(
            name="funding",
            value=funding,
            score=score,
            max_score=self.weights.funding,
            reason=f"Funding score {score:.2f}/{self.weights.funding:.0f}",
        )

    def _score_cvd(self, direction: TwapDirection, cvd: float) -> ComponentScore:
        """Score CVD only when it agrees with the signal direction."""
        aligned_value = self._directional_value(direction, cvd)
        score = self._linear_score(aligned_value, self.thresholds.strong_cvd, self.weights.cvd)
        return ComponentScore(
            name="cvd",
            value=cvd,
            score=score,
            max_score=self.weights.cvd,
            reason=f"CVD alignment score {score:.2f}/{self.weights.cvd:.0f}",
        )

    def _score_orderbook(
        self, direction: TwapDirection, orderbook_imbalance: float | None
    ) -> ComponentScore:
        """Score orderbook imbalance only when it agrees with direction."""
        aligned_value = self._directional_value(direction, orderbook_imbalance)
        score = self._linear_score(
            aligned_value,
            self.thresholds.strong_orderbook_imbalance,
            self.weights.orderbook,
        )
        return ComponentScore(
            name="orderbook",
            value=orderbook_imbalance,
            score=score,
            max_score=self.weights.orderbook,
            reason=f"Orderbook alignment score {score:.2f}/{self.weights.orderbook:.0f}",
        )

    def _score_liquidity(self, liquidity: float) -> ComponentScore:
        """Score nearby detected liquidity."""
        score = self._linear_score(liquidity, self.thresholds.strong_liquidity, self.weights.liquidity)
        return ComponentScore(
            name="liquidity",
            value=liquidity,
            score=score,
            max_score=self.weights.liquidity,
            reason=f"Liquidity score {score:.2f}/{self.weights.liquidity:.0f}",
        )

    def _score_volume(self, rolling_volume: float) -> ComponentScore:
        """Score recent rolling trade volume."""
        score = self._linear_score(rolling_volume, self.thresholds.strong_volume, self.weights.volume)
        return ComponentScore(
            name="volume",
            value=rolling_volume,
            score=score,
            max_score=self.weights.volume,
            reason=f"Volume score {score:.2f}/{self.weights.volume:.0f}",
        )

    @staticmethod
    def _linear_score(value: float | None, strong_value: float, max_score: float) -> float:
        """Map a value linearly to a capped component score."""
        if value is None or value <= 0:
            return 0.0
        if strong_value <= 0:
            raise ValueError("strong_value must be positive")
        return round(min(value / strong_value, 1.0) * max_score, 2)

    @staticmethod
    def _directional_value(direction: TwapDirection, value: float | None) -> float | None:
        """Return positive aligned value for LONG/SHORT directional metrics."""
        if value is None:
            return None
        if direction == TwapDirection.LONG:
            return max(value, 0.0)
        if direction == TwapDirection.SHORT:
            return max(-value, 0.0)
        return abs(value)

    @staticmethod
    def _validate_coin(twap: TwapSignal, indicators: IndicatorSnapshot) -> None:
        """Ensure TWAP and indicator data belong to the same coin."""
        if twap.coin.upper() != indicators.coin.upper():
            raise ValueError(f"TWAP coin {twap.coin} does not match indicators {indicators.coin}")
