"""Типи даних WebSocket-потоків Hyperliquid."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class TradeSide(StrEnum):
    """Сторона угоди в потоці Hyperliquid."""

    ASK = "A"
    BID = "B"


@dataclass(frozen=True, slots=True)
class Trade:
    """Окрема угода з потоку ``trades``."""

    coin: str
    side: str
    price: float
    size: float
    time_ms: int
    hash: str
    tid: int
    users: tuple[str, str]
    received_at_ms: int = 0

    @classmethod
    def from_ws(cls, raw: dict[str, Any], received_at_ms: int) -> Trade:
        """Парсить сирий об'єкт ``WsTrade`` у типізовану модель.

        Args:
            raw: Сирий trade з WebSocket.
            received_at_ms: Локальний timestamp отримання (мс).

        Returns:
            Екземпляр ``Trade``.
        """
        users = raw.get("users", ["", ""])
        return cls(
            coin=raw["coin"],
            side=raw["side"],
            price=float(raw["px"]),
            size=float(raw["sz"]),
            time_ms=int(raw["time"]),
            hash=raw["hash"],
            tid=int(raw["tid"]),
            users=(users[0], users[1]),
            received_at_ms=received_at_ms,
        )


@dataclass(frozen=True, slots=True)
class OrderBookLevel:
    """Один рівень ціни в orderbook."""

    price: float
    size: float
    order_count: int


@dataclass(frozen=True, slots=True)
class OrderBookSnapshot:
    """Знімок L2 orderbook."""

    coin: str
    bids: tuple[OrderBookLevel, ...]
    asks: tuple[OrderBookLevel, ...]
    time_ms: int
    received_at_ms: int = 0

    @classmethod
    def from_ws(cls, raw: dict[str, Any], received_at_ms: int) -> OrderBookSnapshot:
        """Парсить сирий ``WsBook`` у ``OrderBookSnapshot``.

        Args:
            raw: Сирий orderbook з WebSocket.
            received_at_ms: Локальний timestamp отримання (мс).

        Returns:
            Екземпляр ``OrderBookSnapshot``.
        """
        levels = raw["levels"]
        bids_raw, asks_raw = levels[0], levels[1]

        def parse_levels(items: list[dict[str, Any]]) -> tuple[OrderBookLevel, ...]:
            return tuple(
                OrderBookLevel(
                    price=float(item["px"]),
                    size=float(item["sz"]),
                    order_count=int(item["n"]),
                )
                for item in items
            )

        return cls(
            coin=raw["coin"],
            bids=parse_levels(bids_raw),
            asks=parse_levels(asks_raw),
            time_ms=int(raw["time"]),
            received_at_ms=received_at_ms,
        )


@dataclass(frozen=True, slots=True)
class AssetContext:
    """Funding, Open Interest та контекст активу з ``activeAssetCtx``."""

    coin: str
    funding: float
    open_interest: float
    mark_price: float
    day_volume: float
    prev_day_price: float
    oracle_price: float
    received_at_ms: int = 0

    @classmethod
    def from_ws(cls, raw: dict[str, Any], received_at_ms: int) -> AssetContext:
        """Парсить ``WsActiveAssetCtx`` у ``AssetContext``.

        Args:
            raw: Сирий контекст активу з WebSocket.
            received_at_ms: Локальний timestamp отримання (мс).

        Returns:
            Екземпляр ``AssetContext``.
        """
        ctx = raw["ctx"]
        return cls(
            coin=raw["coin"],
            funding=float(ctx["funding"]),
            open_interest=float(ctx["openInterest"]),
            mark_price=float(ctx["markPx"]),
            day_volume=float(ctx["dayNtlVlm"]),
            prev_day_price=float(ctx["prevDayPx"]),
            oracle_price=float(ctx.get("oraclePx", ctx["markPx"])),
            received_at_ms=received_at_ms,
        )


@dataclass(frozen=True, slots=True)
class LiquidationEvent:
    """Подія ліквідації (backstop або orderbook liquidation)."""

    coin: str
    liquidated_user: str
    liquidator: str
    notional: float
    account_value: float
    method: str
    time_ms: int
    received_at_ms: int = 0
    source: str = "unknown"
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_user_event(cls, raw: dict[str, Any], received_at_ms: int) -> LiquidationEvent | None:
        """Парсить ``WsUserEvent`` з ключем ``liquidation``.

        Args:
            raw: Дані каналу ``user``.
            received_at_ms: Локальний timestamp отримання (мс).

        Returns:
            ``LiquidationEvent`` або ``None``, якщо це не ліквідація.
        """
        liquidation = raw.get("liquidation")
        if liquidation is None:
            return None

        return cls(
            coin="",
            liquidated_user=liquidation.get("liquidated_user", ""),
            liquidator=liquidation.get("liquidator", ""),
            notional=float(liquidation.get("liquidated_ntl_pos", 0)),
            account_value=float(liquidation.get("liquidated_account_value", 0)),
            method="backstop",
            time_ms=received_at_ms,
            received_at_ms=received_at_ms,
            source="user_events",
            raw=liquidation,
        )

    @classmethod
    def from_trade(
        cls,
        trade: Trade,
        liquidator_address: str,
        received_at_ms: int,
    ) -> LiquidationEvent | None:
        """Визначає ліквідаційну угоду за участю liquidator vault.

        Args:
            trade: Угода з потоку trades.
            liquidator_address: Адреса liquidator vault Hyperliquid.
            received_at_ms: Локальний timestamp отримання (мс).

        Returns:
            ``LiquidationEvent`` або ``None``.
        """
        liquidator = liquidator_address.lower()
        if liquidator not in {u.lower() for u in trade.users}:
            return None

        counterparty = trade.users[1] if trade.users[0].lower() == liquidator else trade.users[0]
        notional = trade.price * trade.size

        return cls(
            coin=trade.coin,
            liquidated_user=counterparty,
            liquidator=liquidator_address,
            notional=notional,
            account_value=0.0,
            method="market",
            time_ms=trade.time_ms,
            received_at_ms=received_at_ms,
            source="trades",
            raw={"trade": trade},
        )
