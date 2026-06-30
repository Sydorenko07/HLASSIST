"""Tests for realtime technical indicators."""

from __future__ import annotations

from indicators import (
    ATRIndicator,
    CVDIndicator,
    EMAIndicator,
    LiquidityZonesIndicator,
    OpenInterestIndicator,
    OrderbookImbalanceIndicator,
    RSIIndicator,
    VolumeDeltaIndicator,
    VWAPIndicator,
)
from websocket.types import AssetContext, OrderBookLevel, OrderBookSnapshot, Trade
from indicators.realtime import RealtimeIndicatorSet


def test_trade_indicators_update_incrementally() -> None:
    """Trade indicators maintain expected rolling and cumulative values."""
    cvd = CVDIndicator()
    volume_delta = VolumeDeltaIndicator(window=2)
    vwap = VWAPIndicator()
    ema = EMAIndicator(period=3)
    rsi = RSIIndicator(period=2)

    assert cvd.update("B", 2.0) == 2.0
    assert cvd.update("A", 0.5) == 1.5
    assert volume_delta.update("B", 2.0) == 2.0
    assert volume_delta.update("A", 0.5) == 1.5
    assert volume_delta.update("A", 1.0) == -1.5
    assert vwap.update(100.0, 2.0) == 100.0
    assert round(vwap.update(110.0, 1.0), 4) == 103.3333
    assert ema.update(100.0) == 100.0
    assert ema.update(110.0) == 105.0
    assert rsi.update(100.0) is None
    assert rsi.update(110.0) == 100.0


def test_market_structure_indicators() -> None:
    """Orderbook and OI indicators expose current pressure and liquidity."""
    oi = OpenInterestIndicator()
    imbalance = OrderbookImbalanceIndicator(depth=2)
    liquidity = LiquidityZonesIndicator(depth=3, min_size_multiplier=1.2)

    oi.update(100.0)
    oi.update(110.0)
    assert oi.change == 10.0
    assert oi.change_pct == 10.0

    bids = [OrderBookLevel(99.0, 5.0, 1), OrderBookLevel(98.0, 3.0, 1)]
    asks = [OrderBookLevel(101.0, 2.0, 1), OrderBookLevel(102.0, 2.0, 1)]
    assert round(imbalance.update(bids, asks), 4) == 0.3333

    zones = liquidity.update(
        bids + [OrderBookLevel(97.0, 1.0, 1)],
        asks + [OrderBookLevel(103.0, 8.0, 1)],
    )
    assert zones
    assert liquidity.value > 0


def test_atr_uses_true_range() -> None:
    """ATR uses high-low and gaps against the previous close."""
    atr = ATRIndicator(period=3)
    assert atr.update(12.0, 10.0, 11.0) == 2.0
    assert atr.update(15.0, 14.0, 14.5) == 3.0


def test_realtime_indicator_set_accepts_websocket_models() -> None:
    """The realtime bundle updates from parsed WebSocket domain models."""
    indicators = RealtimeIndicatorSet("BTC", volume_delta_window=10)
    trade = Trade(
        coin="BTC",
        side="B",
        price=100.0,
        size=2.0,
        time_ms=60_000,
        hash="hash",
        tid=1,
        users=("u1", "u2"),
    )
    snapshot = indicators.update_trade(trade)
    assert snapshot.cvd == 2.0
    assert snapshot.vwap == 100.0

    book = OrderBookSnapshot(
        coin="BTC",
        bids=(OrderBookLevel(99.0, 5.0, 1),),
        asks=(OrderBookLevel(101.0, 1.0, 1),),
        time_ms=60_001,
    )
    snapshot = indicators.update_orderbook(book)
    assert snapshot.orderbook_imbalance is not None

    context = AssetContext(
        coin="BTC",
        funding=0.0001,
        open_interest=123.0,
        mark_price=100.0,
        day_volume=10_000.0,
        prev_day_price=99.0,
        oracle_price=100.0,
    )
    snapshot = indicators.update_asset_context(context)
    assert snapshot.open_interest == 123.0
