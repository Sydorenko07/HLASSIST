"""Tests for AI training and prediction."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from ai import ModelTrainer, SignalPredictor, features_from_record, features_from_signal
from indicators.realtime import IndicatorSnapshot
from twap_detector import TwapDirection, TwapSignal


@dataclass(slots=True)
class SimpleRecord:
    """Small record object with the same fields used by AI features."""

    event_time: datetime
    coin: str
    direction: str
    score: float
    twap: float
    price: float
    open_interest: float
    funding: float
    volume: float
    cvd: float
    liquidity: float
    signal_result: str
    profit: float | None
    max_drawdown: float | None


def make_record(index: int, *, profit: float | None = 0.01) -> SimpleRecord:
    """Build a synthetic historical signal record."""
    direction = "LONG" if index % 2 == 0 else "SHORT"
    return SimpleRecord(
        event_time=datetime(2026, 6, 29, tzinfo=UTC),
        coin="BTC",
        direction=direction,
        score=float(50 + (index % 50)),
        twap=1_000_000.0 + index,
        price=60_000.0 + index,
        open_interest=100_000_000.0 + index,
        funding=0.0001,
        volume=20_000.0 + index,
        cvd=5_000.0 if direction == "LONG" else -5_000.0,
        liquidity=100_000.0,
        signal_result="win" if (profit or 0.0) > 0 else "loss",
        profit=profit,
        max_drawdown=0.005 + (index % 10) / 10_000,
    )


def make_twap() -> TwapSignal:
    """Build a synthetic live TWAP signal."""
    return TwapSignal(
        coin="BTC",
        direction=TwapDirection.LONG,
        size=2_000_000.0,
        duration_minutes=30.0,
        received_at=datetime(2026, 6, 29, tzinfo=UTC),
        raw_text="TWAP BTC",
    )


def make_snapshot() -> IndicatorSnapshot:
    """Build a synthetic live indicator snapshot."""
    return IndicatorSnapshot(
        coin="BTC",
        open_interest=100_000_000.0,
        open_interest_change_pct=2.0,
        cvd=5_000.0,
        volume_delta=5_000.0,
        rolling_volume=20_000.0,
        atr=100.0,
        vwap=60_000.0,
        ema=60_100.0,
        rsi=55.0,
        orderbook_imbalance=0.2,
        liquidity=100_000.0,
        liquidity_zones=(),
    )


def test_features_from_record_and_signal() -> None:
    """Feature builders produce aligned feature vectors."""
    record_features = features_from_record(make_record(1))
    live_features = features_from_signal(
        twap=make_twap(), indicators=make_snapshot(), score=82.0, funding=0.0001
    )

    assert record_features.names == live_features.names
    assert record_features.as_dict()["direction_short"] == 1.0
    assert live_features.as_dict()["direction_long"] == 1.0


def test_trainer_waits_for_minimum_sample_count(tmp_path) -> None:
    """Trainer refuses to train before the minimum completed signal count."""
    trainer = ModelTrainer(min_samples=3, model_path=tmp_path / "model.pkl")
    result = trainer.train([make_record(1), make_record(2)])

    assert result.trained is False
    assert result.sample_count == 2
    assert "Need at least" in result.reason


def test_trainer_and_predictor_baseline_roundtrip(tmp_path) -> None:
    """Trainer saves an artifact and predictor returns all required AI outputs."""
    records = [make_record(index, profit=0.01 if index % 3 else -0.005) for index in range(12)]
    model_path = tmp_path / "model.pkl"
    trainer = ModelTrainer(min_samples=10, model_path=model_path)
    result = trainer.train(records)

    assert result.trained is True
    assert model_path.exists()
    assert result.sample_count == 12

    predictor = SignalPredictor(model_path=model_path)
    prediction = predictor.predict(
        twap=make_twap(), indicators=make_snapshot(), score=82.0, funding=0.0001
    )

    assert 0.0 <= prediction.success_probability <= 1.0
    assert isinstance(prediction.expected_profit, float)
    assert prediction.risk >= 0.0
    assert prediction.explanation
    assert prediction.top_factors


def test_trainer_ignores_incomplete_records(tmp_path) -> None:
    """Records without outcomes are not used for AI training."""
    records = [make_record(1), make_record(2, profit=None), make_record(3)]
    result = ModelTrainer(min_samples=3, model_path=tmp_path / "model.pkl").train(records)

    assert result.trained is False
    assert result.sample_count == 2
