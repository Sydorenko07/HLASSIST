"""Обробники вхідних WebSocket-повідомлень.

Парсять trades, orderbook, funding, OI та liquidations
і передають дані до індикаторів та аналізатора.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from logger.setup import get_logger
from websocket.metrics import StreamHealthMonitor
from websocket.types import AssetContext, LiquidationEvent, OrderBookSnapshot, Trade

logger = get_logger(__name__)

TradeCallback = Callable[[Trade], Awaitable[None] | None]
OrderBookCallback = Callable[[OrderBookSnapshot], Awaitable[None] | None]
AssetContextCallback = Callable[[AssetContext], Awaitable[None] | None]
LiquidationCallback = Callable[[LiquidationEvent], Awaitable[None] | None]
RawCallback = Callable[[str, Any], Awaitable[None] | None]


class MessageHandler:
    """Маршрутизатор та обробник WebSocket-повідомлень Hyperliquid."""

    def __init__(
        self,
        liquidator_address: str,
        health_monitor: StreamHealthMonitor | None = None,
        on_trade: TradeCallback | None = None,
        on_orderbook: OrderBookCallback | None = None,
        on_asset_context: AssetContextCallback | None = None,
        on_liquidation: LiquidationCallback | None = None,
        on_raw: RawCallback | None = None,
    ) -> None:
        """Ініціалізує обробник повідомлень.

        Args:
            liquidator_address: Адреса liquidator vault для детекції ліквідацій у trades.
            health_monitor: Монітор здоров'я потоків (опційно).
            on_trade: Callback для нових угод.
            on_orderbook: Callback для orderbook.
            on_asset_context: Callback для funding/OI.
            on_liquidation: Callback для ліквідацій.
            on_raw: Callback для сирих повідомлень (debug).
        """
        self._liquidator_address = liquidator_address
        self._health = health_monitor or StreamHealthMonitor()
        self._on_trade = on_trade
        self._on_orderbook = on_orderbook
        self._on_asset_context = on_asset_context
        self._on_liquidation = on_liquidation
        self._on_raw = on_raw

    @property
    def health_monitor(self) -> StreamHealthMonitor:
        """Монітор здоров'я потоків."""
        return self._health

    async def handle(self, message: dict[str, Any]) -> None:
        """Обробляє одне WebSocket-повідомлення.

        Args:
            message: Розпарсене JSON-повідомлення Hyperliquid.
        """
        channel = message.get("channel")
        data = message.get("data")

        if channel in (None, "subscriptionResponse"):
            return

        if channel == "error":
            logger.error("Hyperliquid WS error: %s", data)
            return

        if self._on_raw is not None:
            await self._dispatch(self._on_raw, channel, data)

        received_at_ms = int(time.time() * 1000)

        if channel == "trades":
            await self._handle_trades(data, received_at_ms)
        elif channel == "l2Book":
            await self._handle_orderbook(data, received_at_ms)
        elif channel == "activeAssetCtx":
            await self._handle_asset_context(data, received_at_ms)
        elif channel == "user":
            await self._handle_user_event(data, received_at_ms)
        else:
            logger.debug("Unhandled channel: %s", channel)

    async def _handle_trades(self, data: list[dict[str, Any]], received_at_ms: int) -> None:
        """Обробляє масив угод."""
        if not data:
            return

        server_time_ms = int(data[-1]["time"])
        self._health.record("trades", server_time_ms)

        for raw_trade in data:
            trade = Trade.from_ws(raw_trade, received_at_ms)

            if self._on_trade is not None:
                await self._dispatch(self._on_trade, trade)

            liquidation = LiquidationEvent.from_trade(
                trade,
                self._liquidator_address,
                received_at_ms,
            )
            if liquidation is not None and self._on_liquidation is not None:
                self._health.record("liquidations", trade.time_ms)
                await self._dispatch(self._on_liquidation, liquidation)

    async def _handle_orderbook(self, data: dict[str, Any], received_at_ms: int) -> None:
        """Обробляє знімок orderbook."""
        snapshot = OrderBookSnapshot.from_ws(data, received_at_ms)
        self._health.record("l2Book", snapshot.time_ms)

        if self._on_orderbook is not None:
            await self._dispatch(self._on_orderbook, snapshot)

    async def _handle_asset_context(self, data: dict[str, Any], received_at_ms: int) -> None:
        """Обробляє funding та open interest."""
        ctx = AssetContext.from_ws(data, received_at_ms)
        self._health.record("activeAssetCtx", received_at_ms)
        self._health.record("funding", received_at_ms)
        self._health.record("openInterest", received_at_ms)

        if self._on_asset_context is not None:
            await self._dispatch(self._on_asset_context, ctx)

    async def _handle_user_event(self, data: dict[str, Any], received_at_ms: int) -> None:
        """Обробляє user events (ліквідації liquidator vault)."""
        liquidation = LiquidationEvent.from_user_event(data, received_at_ms)
        if liquidation is None:
            return

        self._health.record("liquidations", received_at_ms)

        if self._on_liquidation is not None:
            await self._dispatch(self._on_liquidation, liquidation)

    @staticmethod
    async def _dispatch(callback: Callable[..., Awaitable[None] | None], *args: Any) -> None:
        """Викликає sync або async callback."""
        result = callback(*args)
        if result is not None:
            await result
