"""Async WebSocket-клієнт Hyperliquid.

Підключається до API, підписується на потрібні канали
та передає отримані повідомлення обробникам.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from typing import Any

import websockets
from websockets.asyncio.client import ClientConnection

from config.settings import Settings
from logger.setup import get_logger
from websocket.handlers import MessageHandler
from websocket.subscriptions import build_market_subscriptions, subscribe_message

logger = get_logger(__name__)


class HyperliquidWebSocketClient:
    """Клієнт для real-time підключення до Hyperliquid WebSocket API."""

    def __init__(
        self,
        settings: Settings,
        handler: MessageHandler,
        coins: Sequence[str] | None = None,
    ) -> None:
        """Ініціалізує WebSocket-клієнт.

        Args:
            settings: Налаштування підключення.
            handler: Обробник вхідних повідомлень.
            coins: Монети для підписки. Якщо ``None`` — з settings.
        """
        self._settings = settings
        self._handler = handler
        self._coins = tuple(coins) if coins is not None else settings.hyperliquid_coins
        self._ws: ClientConnection | None = None
        self._running = False
        self._reconnect_attempt = 0

    @property
    def is_connected(self) -> bool:
        """Чи активне WebSocket-з'єднання."""
        return self._ws is not None and self._ws.state.name == "OPEN"

    async def connect(self) -> None:
        """Встановлює WebSocket-з'єднання та підписується на канали."""
        url = self._settings.hyperliquid_ws_url
        logger.info("Connecting to Hyperliquid WS: %s", url)

        self._ws = await websockets.connect(
            url,
            ping_interval=self._settings.ws_ping_interval,
            ping_timeout=self._settings.ws_ping_timeout,
            max_size=2**24,
        )
        self._reconnect_attempt = 0
        await self._subscribe_all()
        logger.info("Connected and subscribed for coins: %s", ", ".join(self._coins))

    async def _subscribe_all(self) -> None:
        """Надсилає підписки на trades, orderbook, funding/OI та liquidations."""
        if self._ws is None:
            raise RuntimeError("WebSocket is not connected")

        subscriptions = build_market_subscriptions(
            self._coins,
            self._settings.hyperliquid_liquidator_address,
        )

        for subscription in subscriptions:
            payload = subscribe_message(subscription)
            await self._ws.send(json.dumps(payload))
            logger.debug("Subscribed: %s", subscription)

    async def disconnect(self) -> None:
        """Закриває WebSocket-з'єднання."""
        self._running = False
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
            logger.info("WebSocket disconnected")

    async def run_forever(self) -> None:
        """Запускає нескінченний цикл отримання повідомлень з auto-reconnect."""
        self._running = True

        while self._running:
            try:
                if not self.is_connected:
                    await self.connect()

                assert self._ws is not None
                async for raw_message in self._ws:
                    if not self._running:
                        break
                    await self._process_raw(raw_message)

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("WebSocket error: %s", exc)
                await self._handle_reconnect()

    async def run_for(self, duration_seconds: float) -> None:
        """Працює обмежений час (для перевірки підключення).

        Args:
            duration_seconds: Тривалість роботи в секундах.
        """
        self._running = True
        task = asyncio.create_task(self.run_forever())

        try:
            await asyncio.sleep(duration_seconds)
        finally:
            self._running = False
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await self.disconnect()

    async def _process_raw(self, raw_message: str | bytes) -> None:
        """Парсить та передає повідомлення обробнику."""
        try:
            message: dict[str, Any] = json.loads(raw_message)
        except json.JSONDecodeError:
            logger.error("Invalid JSON from WebSocket: %s", raw_message[:200])
            return

        await self._handler.handle(message)

    async def _handle_reconnect(self) -> None:
        """Перепідключається з exponential backoff."""
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

        self._reconnect_attempt += 1
        delay = min(
            self._settings.ws_reconnect_base_delay * (2 ** (self._reconnect_attempt - 1)),
            self._settings.ws_reconnect_max_delay,
        )
        logger.info("Reconnecting in %.1fs (attempt %d)", delay, self._reconnect_attempt)
        await asyncio.sleep(delay)
