"""Tests for weighted signal scoring."""

from __future__ import annotations

from datetime import UTC, datetime

from analyzer import SignalScorer
from indicators.realtime import IndicatorSnapshot
from twap_detector import TwapDirection, TwapSignal


def make_twap(direction: TwapDirection = TwapDirection.LONG) -> TwapSignal:
    """Build a test TWAP signal."""
    return TwapSignal(
        coin="BTC",
        direction=direction,
        size=5_000_000.0,
        duration_minutes=60.0,
        received_at=datetime(2026, 6, 29, tzinfo=UTC),
        raw_text="TWAP BTC",
    )


def make_snapshot(
    *,
    coin: str = "BTC",
    cvd: float = 10_000.0,
    orderbook_imbalance: float = 0.35,
) -> IndicatorSnapshot:
    """Build a test indicator snapshot."""
    return IndicatorSnapshot(
        coin=coin,
        open_interest=100_000_000.0,
        open_interest_change_pct=5.0,
        cvd=cvd,
        volume_delta=cvd,
        rolling_volume=25_000.0,
        atr=100.0,
        vwap=60_000.0,
        ema=60_100.0,
        rsi=55.0,
        orderbook_imbalance=orderbook_imbalance,
        liquidity=100_000.0,
        liquidity_zones=(),
    )


def test_signal_scorer_returns_component_scores() -> None:
    """Scorer returns a capped total and named component scores."""
    result = SignalScorer().score(make_twap(), make_snapshot(), funding=0.001)

    assert result.score == 100.0
    assert result.raw_score == 105.0
    assert result.component_map()["twap_size"].score == 30.0
    assert result.component_map()["twap_duration"].score == 20.0
    assert result.component_map()["funding"].score == 10.0
    assert len(result.components) == 8


def test_signal_scorer_respects_directional_alignment() -> None:
    """CVD and orderbook only score when aligned with signal direction."""
    scorer = SignalScorer()
    long_result = scorer.score(make_twap(TwapDirection.LONG), make_snapshot(cvd=-10_000.0, orderbook_imbalance=-0.35))
    short_result = scorer.score(make_twap(TwapDirection.SHORT), make_snapshot(cvd=-10_000.0, orderbook_imbalance=-0.35))

    assert long_result.component_map()["cvd"].score == 0.0
    assert long_result.component_map()["orderbook"].score == 0.0
    assert short_result.component_map()["cvd"].score == 10.0
    assert short_result.component_map()["orderbook"].score == 10.0


def test_signal_scorer_handles_missing_twap_values() -> None:
    """Missing TWAP size or duration contributes zero to those components."""
    twap = TwapSignal(
        coin="BTC",
        direction=TwapDirection.LONG,
        size=None,
        duration_minutes=None,
        received_at=datetime(2026, 6, 29, tzinfo=UTC),
        raw_text="TWAP BTC",
    )
    result = SignalScorer().score(twap, make_snapshot(), funding=None)

    assert result.component_map()["twap_size"].score == 0.0
    assert result.component_map()["twap_duration"].score == 0.0
    assert result.component_map()["funding"].score == 0.0


def test_signal_scorer_rejects_coin_mismatch() -> None:
    """Scorer rejects TWAP and indicator data from different coins."""
    try:
        SignalScorer().score(make_twap(), make_snapshot(coin="ETH"))
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("expected ValueError")
