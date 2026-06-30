"""Побудова повідомлень підписки Hyperliquid WebSocket."""

from __future__ import annotations

from typing import Any


def subscribe_message(subscription: dict[str, Any]) -> dict[str, str | dict[str, Any]]:
    """Формує JSON-повідомлення підписки.

    Args:
        subscription: Об'єкт підписки Hyperliquid (поле ``type`` та параметри).

    Returns:
        Повідомлення ``{"method": "subscribe", "subscription": ...}``.
    """
    return {"method": "subscribe", "subscription": subscription}


def unsubscribe_message(subscription: dict[str, Any]) -> dict[str, str | dict[str, Any]]:
    """Формує JSON-повідомлення відписки.

    Args:
        subscription: Об'єкт підписки, що відповідає активній підписці.

    Returns:
        Повідомлення ``{"method": "unsubscribe", "subscription": ...}``.
    """
    return {"method": "unsubscribe", "subscription": subscription}


def trades_subscription(coin: str) -> dict[str, str]:
    """Підписка на потік угод для монети."""
    return {"type": "trades", "coin": coin}


def l2_book_subscription(coin: str) -> dict[str, str]:
    """Підписка на L2 orderbook для монети."""
    return {"type": "l2Book", "coin": coin}


def active_asset_ctx_subscription(coin: str) -> dict[str, str]:
    """Підписка на funding та open interest для монети."""
    return {"type": "activeAssetCtx", "coin": coin}


def user_events_subscription(user: str) -> dict[str, str]:
    """Підписка на user events (ліквідації liquidator vault)."""
    return {"type": "userEvents", "user": user}


def build_market_subscriptions(coins: tuple[str, ...], liquidator_address: str) -> list[dict[str, Any]]:
    """Будує повний набір підписок для ринкових даних.

    Args:
        coins: Список монет для моніторингу.
        liquidator_address: Адреса liquidator vault для відстеження ліквідацій.

    Returns:
        Список об'єктів підписки Hyperliquid.
    """
    subscriptions: list[dict[str, Any]] = []

    for coin in coins:
        subscriptions.append(trades_subscription(coin))
        subscriptions.append(l2_book_subscription(coin))
        subscriptions.append(active_asset_ctx_subscription(coin))

    if liquidator_address:
        subscriptions.append(user_events_subscription(liquidator_address))

    return subscriptions
