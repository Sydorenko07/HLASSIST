"""Перевірка WebSocket-підключення до Hyperliquid.

Запуск:
    python scripts/verify_websocket.py
    python scripts/verify_websocket.py --duration 30 --coins BTC,ETH
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import Settings
from logger.setup import get_logger, setup_logging
from websocket.client import HyperliquidWebSocketClient
from websocket.handlers import MessageHandler
from websocket.types import AssetContext, LiquidationEvent, OrderBookSnapshot, Trade

logger = get_logger(__name__)

REQUIRED_CHANNELS = {"trades", "l2Book", "funding", "openInterest"}


async def verify_websocket(duration: float, coins: tuple[str, ...]) -> int:
    """Підключається до Hyperliquid WS і перевіряє потоки даних.

    Args:
        duration: Тривалість тесту в секундах.
        coins: Монети для підписки.

    Returns:
        0 при успіху, 1 при помилці.
    """
    settings = Settings.from_env()
    settings = Settings(
        hyperliquid_ws_url=settings.hyperliquid_ws_url,
        hyperliquid_rest_url=settings.hyperliquid_rest_url,
        hyperliquid_coins=coins,
        hyperliquid_liquidator_address=settings.hyperliquid_liquidator_address,
        ws_ping_interval=settings.ws_ping_interval,
        ws_ping_timeout=settings.ws_ping_timeout,
        ws_reconnect_base_delay=settings.ws_reconnect_base_delay,
        ws_reconnect_max_delay=settings.ws_reconnect_max_delay,
        log_level=settings.log_level,
        log_file=settings.log_file,
    )

    samples: dict[str, object] = {}

    async def on_trade(trade: Trade) -> None:
        samples.setdefault("trade", trade)

    async def on_orderbook(book: OrderBookSnapshot) -> None:
        samples.setdefault("orderbook", book)

    async def on_asset_context(ctx: AssetContext) -> None:
        samples.setdefault("asset_context", ctx)

    async def on_liquidation(event: LiquidationEvent) -> None:
        samples.setdefault("liquidation", event)
        logger.info("Liquidation detected: %s", event)

    handler = MessageHandler(
        liquidator_address=settings.hyperliquid_liquidator_address,
        on_trade=on_trade,
        on_orderbook=on_orderbook,
        on_asset_context=on_asset_context,
        on_liquidation=on_liquidation,
    )

    client = HyperliquidWebSocketClient(settings, handler, coins=coins)

    logger.info("Starting WebSocket verification for %s seconds...", duration)
    await client.run_for(duration)

    summary = handler.health_monitor.summary()
    print("\n" + "=" * 60)
    print("WEBSOCKET VERIFICATION REPORT")
    print("=" * 60)
    print(json.dumps(summary, indent=2))

    if samples.get("trade"):
        trade = samples["trade"]
        assert isinstance(trade, Trade)
        print(f"\nSample Trade: {trade.coin} {trade.side} {trade.size} @ {trade.price}")

    if samples.get("orderbook"):
        book = samples["orderbook"]
        assert isinstance(book, OrderBookSnapshot)
        print(
            f"Sample OrderBook: {book.coin} "
            f"bids={len(book.bids)} asks={len(book.asks)} "
            f"best_bid={book.bids[0].price if book.bids else 'N/A'}"
        )

    if samples.get("asset_context"):
        ctx = samples["asset_context"]
        assert isinstance(ctx, AssetContext)
        print(
            f"Sample Funding/OI: {ctx.coin} "
            f"funding={ctx.funding} OI={ctx.open_interest} mark={ctx.mark_price}"
        )

    if samples.get("liquidation"):
        liq = samples["liquidation"]
        assert isinstance(liq, LiquidationEvent)
        print(f"Sample Liquidation: {liq.coin} user={liq.liquidated_user[:10]}...")

    missing = REQUIRED_CHANNELS - set(summary.keys())
    unhealthy = [
        name
        for name in REQUIRED_CHANNELS
        if name in summary and not summary[name]["healthy"]
    ]

    if missing:
        print(f"\nFAIL: Missing channels: {missing}")
        return 1

    if unhealthy:
        print(f"\nFAIL: Unhealthy channels: {unhealthy}")
        return 1

    max_inter_arrival = max(summary[ch]["avg_inter_arrival_ms"] for ch in REQUIRED_CHANNELS)
    print(f"\nMax avg inter-arrival: {max_inter_arrival:.1f} ms")

    if max_inter_arrival > 10_000:
        print("WARN: High inter-arrival latency (>10s) — перевірте мережу або активність ринку")

    liq_count = summary.get("liquidations", {}).get("count", 0)
    if liq_count == 0:
        print(
            "\nNOTE: Liquidations — 0 подій за період тесту (рідкісна подія). "
            "Підписка userEvents + фільтр trades активні."
        )
    else:
        print(f"\nLiquidations received: {liq_count}")

    print("\nPASS: Trades, OrderBook, Funding, Open Interest — OK")
    return 0


def main() -> None:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description="Verify Hyperliquid WebSocket streams")
    parser.add_argument("--duration", type=float, default=20.0, help="Test duration (seconds)")
    parser.add_argument("--coins", type=str, default="BTC,ETH", help="Comma-separated coins")
    parser.add_argument("--log-level", type=str, default="INFO")
    args = parser.parse_args()

    setup_logging(level=args.log_level)
    coins = tuple(c.strip().upper() for c in args.coins.split(",") if c.strip())
    exit_code = asyncio.run(verify_websocket(args.duration, coins))
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
