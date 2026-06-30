"""Точка входу в додаток Hyperliquid Trading Assistant.

Запускає всі модулі системи: WebSocket-клієнт, аналізатор,
Telegram-бот та (за потреби) Dashboard.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from config.settings import settings
from logger.setup import get_logger, setup_logging
from websocket.client import HyperliquidWebSocketClient
from websocket.handlers import MessageHandler
from websocket.types import AssetContext, LiquidationEvent, OrderBookSnapshot, Trade

logger = get_logger(__name__)


async def run_websocket_demo(duration: float | None = None) -> None:
    """Запускає WebSocket-клієнт у demo-режимі з логуванням подій.

    Args:
        duration: Якщо задано — працює обмежений час. Інакше — безкінечно.
    """
    async def on_trade(trade: Trade) -> None:
        logger.info("TRADE %s %s %.6f @ %.2f", trade.coin, trade.side, trade.size, trade.price)

    async def on_orderbook(book: OrderBookSnapshot) -> None:
        best_bid = book.bids[0].price if book.bids else 0
        best_ask = book.asks[0].price if book.asks else 0
        logger.info("BOOK %s bid=%.2f ask=%.2f", book.coin, best_bid, best_ask)

    async def on_asset_context(ctx: AssetContext) -> None:
        logger.info(
            "CTX %s funding=%.8f OI=%.4f mark=%.2f",
            ctx.coin,
            ctx.funding,
            ctx.open_interest,
            ctx.mark_price,
        )

    async def on_liquidation(event: LiquidationEvent) -> None:
        logger.warning(
            "LIQUIDATION %s user=%s notional=%.2f source=%s",
            event.coin,
            event.liquidated_user,
            event.notional,
            event.source,
        )

    handler = MessageHandler(
        liquidator_address=settings.hyperliquid_liquidator_address,
        on_trade=on_trade,
        on_orderbook=on_orderbook,
        on_asset_context=on_asset_context,
        on_liquidation=on_liquidation,
    )
    client = HyperliquidWebSocketClient(settings, handler)

    if duration is not None:
        await client.run_for(duration)
        logger.info("Health: %s", handler.health_monitor.summary())
    else:
        await client.run_forever()


async def main() -> None:
    """Головна async-функція запуску додатку."""
    parser = argparse.ArgumentParser(description="Hyperliquid Trading Assistant")
    parser.add_argument(
        "command",
        nargs="?",
        default="ws",
        choices=["ws", "verify"],
        help="ws — demo WebSocket; verify — запуск перевірки",
    )
    parser.add_argument("--duration", type=float, default=None, help="Duration for ws demo (seconds)")
    args = parser.parse_args()

    setup_logging(level=settings.log_level, log_file=settings.log_file)

    if args.command == "verify":
        from scripts.verify_websocket import verify_websocket

        code = await verify_websocket(duration=20.0, coins=settings.hyperliquid_coins)
        raise SystemExit(code)

    await run_websocket_demo(duration=args.duration)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
