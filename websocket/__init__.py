"""Модуль WebSocket-підключення до Hyperliquid.

Отримує ринкові дані в реальному часі: trades, orderbook,
funding, open interest та liquidations.
"""

from websocket.client import HyperliquidWebSocketClient
from websocket.handlers import MessageHandler
from websocket.metrics import StreamHealthMonitor
from websocket.subscriptions import (
    active_asset_ctx_subscription,
    build_market_subscriptions,
    l2_book_subscription,
    subscribe_message,
    trades_subscription,
    unsubscribe_message,
    user_events_subscription,
)
from websocket.types import AssetContext, LiquidationEvent, OrderBookSnapshot, Trade

__all__ = [
    "AssetContext",
    "HyperliquidWebSocketClient",
    "LiquidationEvent",
    "MessageHandler",
    "OrderBookSnapshot",
    "StreamHealthMonitor",
    "Trade",
    "active_asset_ctx_subscription",
    "build_market_subscriptions",
    "l2_book_subscription",
    "subscribe_message",
    "trades_subscription",
    "unsubscribe_message",
    "user_events_subscription",
]
