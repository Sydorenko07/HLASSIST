"""Realtime orchestration for all technical indicators."""

from __future__ import annotations

from dataclasses import dataclass

from indicators.atr import ATRIndicator
from indicators.cvd import CVDIndicator
from indicators.ema import EMAIndicator
from indicators.liquidity import LiquidityZone, LiquidityZonesIndicator
from indicators.oi import OpenInterestIndicator
from indicators.orderbook_imbalance import OrderbookImbalanceIndicator
from indicators.rsi import RSIIndicator
from indicators.volume_delta import VolumeDeltaIndicator
from indicators.vwap import VWAPIndicator
from websocket.types import AssetContext, OrderBookSnapshot, Trade


@dataclass(frozen=True, slots=True)
class IndicatorSnapshot:
    """Point-in-time view of all realtime indicator values for one coin."""

    coin: str
    open_interest: float | None
    open_interest_change_pct: float
    cvd: float
    volume_delta: float
    rolling_volume: float
    atr: float | None
    vwap: float | None
    ema: float | None
    rsi: float | None
    orderbook_imbalance: float | None
    liquidity: float
    liquidity_zones: tuple[LiquidityZone, ...]


class RealtimeIndicatorSet:
    """Maintain and update all indicators for a single trading coin."""

    def __init__(
        self,
        coin: str,
        *,
        atr_period: int = 14,
        ema_period: int = 20,
        rsi_period: int = 14,
        volume_delta_window: int = 200,
        vwap_window: int | None = None,
        orderbook_depth: int = 10,
        liquidity_depth: int = 20,
    ) -> None:
        """Create a realtime indicator bundle for one coin."""
        self.coin = coin.upper()
        self.open_interest = OpenInterestIndicator()
        self.cvd = CVDIndicator()
        self.volume_delta = VolumeDeltaIndicator(window=volume_delta_window)
        self.atr = ATRIndicator(period=atr_period)
        self.vwap = VWAPIndicator(window=vwap_window)
        self.ema = EMAIndicator(period=ema_period)
        self.rsi = RSIIndicator(period=rsi_period)
        self.orderbook_imbalance = OrderbookImbalanceIndicator(depth=orderbook_depth)
        self.liquidity = LiquidityZonesIndicator(depth=liquidity_depth)

        self._current_candle: _TradeCandle | None = None

    def update_trade(self, trade: Trade) -> IndicatorSnapshot:
        """Update trade-driven indicators and return a fresh snapshot."""
        self._ensure_coin(trade.coin)
        self.cvd.update(trade.side, trade.size)
        self.volume_delta.update(trade.side, trade.size)
        self.vwap.update(trade.price, trade.size)
        self.ema.update(trade.price)
        self.rsi.update(trade.price)
        self._update_atr_from_trade(trade)
        return self.snapshot()

    def update_orderbook(self, orderbook: OrderBookSnapshot) -> IndicatorSnapshot:
        """Update orderbook-driven indicators and return a fresh snapshot."""
        self._ensure_coin(orderbook.coin)
        self.orderbook_imbalance.update(orderbook.bids, orderbook.asks)
        self.liquidity.update(orderbook.bids, orderbook.asks)
        return self.snapshot()

    def update_asset_context(self, context: AssetContext) -> IndicatorSnapshot:
        """Update asset context indicators and return a fresh snapshot."""
        self._ensure_coin(context.coin)
        self.open_interest.update(context.open_interest, context.received_at_ms)
        return self.snapshot()

    def snapshot(self) -> IndicatorSnapshot:
        """Return the latest values from all indicators."""
        return IndicatorSnapshot(
            coin=self.coin,
            open_interest=self.open_interest.value,
            open_interest_change_pct=self.open_interest.change_pct,
            cvd=self.cvd.value,
            volume_delta=self.volume_delta.value,
            rolling_volume=self.volume_delta.volume,
            atr=self.atr.value,
            vwap=self.vwap.value,
            ema=self.ema.value,
            rsi=self.rsi.value,
            orderbook_imbalance=self.orderbook_imbalance.value,
            liquidity=self.liquidity.value,
            liquidity_zones=tuple(self.liquidity.zones),
        )

    def reset(self) -> None:
        """Reset all indicators in the bundle."""
        self.open_interest.reset()
        self.cvd.reset()
        self.volume_delta.reset()
        self.atr.reset()
        self.vwap.reset()
        self.ema.reset()
        self.rsi.reset()
        self.orderbook_imbalance.reset()
        self.liquidity.reset()
        self._current_candle = None

    def _ensure_coin(self, coin: str) -> None:
        """Reject updates for a different coin."""
        if coin.upper() != self.coin:
            raise ValueError(f"indicator set is for {self.coin}, got {coin}")

    def _update_atr_from_trade(self, trade: Trade) -> None:
        """Build one-minute candles from trades and feed completed candles into ATR."""
        bucket_ms = trade.time_ms - (trade.time_ms % 60_000)
        if self._current_candle is None:
            self._current_candle = _TradeCandle.from_trade(bucket_ms, trade.price)
            return

        if bucket_ms != self._current_candle.bucket_ms:
            candle = self._current_candle
            self.atr.update(candle.high, candle.low, candle.close)
            self._current_candle = _TradeCandle.from_trade(bucket_ms, trade.price)
            return

        self._current_candle.update(trade.price)


@dataclass(slots=True)
class _TradeCandle:
    """Internal one-minute candle built from trade ticks."""

    bucket_ms: int
    high: float
    low: float
    close: float

    @classmethod
    def from_trade(cls, bucket_ms: int, price: float) -> _TradeCandle:
        """Create a candle initialized with the first trade price."""
        price = float(price)
        return cls(bucket_ms=bucket_ms, high=price, low=price, close=price)

    def update(self, price: float) -> None:
        """Update candle high, low, and close with a new trade price."""
        price = float(price)
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
