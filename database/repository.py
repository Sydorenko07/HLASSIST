"""Async repository for storing and reading market signal records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SignalRecord


class SignalRepository:
    """Repository that encapsulates database operations for signal records."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize the repository with an active async database session."""
        self._session = session

    async def create_signal(
        self,
        *,
        event_time: datetime,
        coin: str,
        twap: float | None = None,
        price: float | None = None,
        open_interest: float | None = None,
        funding: float | None = None,
        volume: float | None = None,
        cvd: float | None = None,
        liquidity: float | None = None,
        direction: str | None = None,
        score: float | None = None,
        signal_result: str | None = None,
        profit: float | None = None,
        max_drawdown: float | None = None,
        notes: str | None = None,
    ) -> SignalRecord:
        """Persist one signal snapshot and return the saved ORM object."""
        record = SignalRecord(
            event_time=event_time,
            coin=coin.upper(),
            twap=twap,
            price=price,
            open_interest=open_interest,
            funding=funding,
            volume=volume,
            cvd=cvd,
            liquidity=liquidity,
            direction=direction,
            score=score,
            signal_result=signal_result,
            profit=profit,
            max_drawdown=max_drawdown,
            notes=notes,
        )
        self._session.add(record)
        await self._session.commit()
        await self._session.refresh(record)
        return record

    async def update_result(
        self,
        signal_id: int,
        *,
        signal_result: str,
        profit: float | None = None,
        max_drawdown: float | None = None,
    ) -> SignalRecord | None:
        """Update the later outcome of a previously stored signal."""
        record = await self.get_by_id(signal_id)
        if record is None:
            return None

        record.signal_result = signal_result
        record.profit = profit
        record.max_drawdown = max_drawdown
        await self._session.commit()
        await self._session.refresh(record)
        return record

    async def get_by_id(self, signal_id: int) -> SignalRecord | None:
        """Return a signal by database identifier, or None when missing."""
        return await self._session.get(SignalRecord, signal_id)

    async def list_recent(self, *, coin: str | None = None, limit: int = 100) -> list[SignalRecord]:
        """Return the most recent signal records, optionally filtered by coin."""
        statement: Select[tuple[SignalRecord]] = select(SignalRecord).order_by(
            SignalRecord.event_time.desc()
        )
        if coin is not None:
            statement = statement.where(SignalRecord.coin == coin.upper())

        result = await self._session.execute(statement.limit(limit))
        return list(result.scalars().all())

    async def count(self) -> int:
        """Return the total number of stored signal records."""
        result = await self._session.execute(select(func.count(SignalRecord.id)))
        return int(result.scalar_one())

    async def aggregate_stats(self) -> AggregatedStats:
        """Return portfolio-wide aggregates computed from completed signals."""
        total_profit = func.coalesce(func.sum(SignalRecord.profit), 0.0)
        win_count = func.sum(
            case((SignalRecord.profit > 0, 1), else_=0)
        )
        completed_count = func.count(SignalRecord.profit)
        avg_profit = func.coalesce(
            func.avg(SignalRecord.profit), None
        )
        max_drawdown = func.coalesce(
            func.max(SignalRecord.max_drawdown), 0.0
        )
        avg_drawdown = func.coalesce(
            func.avg(SignalRecord.max_drawdown), None
        )

        statement = select(
            total_profit.label("total_profit"),
            win_count.label("win_count"),
            completed_count.label("completed_count"),
            avg_profit.label("avg_profit"),
            max_drawdown.label("max_drawdown"),
            avg_drawdown.label("avg_drawdown"),
        )
        result = await self._session.execute(statement)
        row = result.one()
        return AggregatedStats(
            total_profit=float(row.total_profit or 0.0),
            win_count=int(row.win_count or 0),
            completed_count=int(row.completed_count or 0),
            avg_profit=float(row.avg_profit) if row.avg_profit is not None else None,
            max_drawdown=float(row.max_drawdown or 0.0),
            avg_drawdown=float(row.avg_drawdown) if row.avg_drawdown is not None else None,
        )

    async def coin_stats(self, *, limit: int = 50) -> list[CoinStats]:
        """Return per-coin aggregates ordered by total profit descending."""
        total_profit = func.coalesce(func.sum(SignalRecord.profit), 0.0)
        win_count = func.sum(case((SignalRecord.profit > 0, 1), else_=0))
        completed_count = func.count(SignalRecord.profit)
        avg_profit = func.coalesce(func.avg(SignalRecord.profit), None)

        statement = (
            select(
                SignalRecord.coin.label("coin"),
                total_profit.label("total_profit"),
                win_count.label("win_count"),
                completed_count.label("completed_count"),
                avg_profit.label("avg_profit"),
            )
            .group_by(SignalRecord.coin)
            .order_by(desc(total_profit))
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return [
            CoinStats(
                coin=row.coin,
                total_profit=float(row.total_profit or 0.0),
                win_count=int(row.win_count or 0),
                completed_count=int(row.completed_count or 0),
                avg_profit=float(row.avg_profit) if row.avg_profit is not None else None,
            )
            for row in result.all()
        ]

    async def pnl_series(self, *, limit: int = 500) -> list[PnlPoint]:
        """Return cumulative PnL points ordered by event time (ascending)."""
        statement = (
            select(
                SignalRecord.event_time.label("event_time"),
                SignalRecord.coin.label("coin"),
                SignalRecord.profit.label("profit"),
            )
            .where(SignalRecord.profit.is_not(None))
            .order_by(SignalRecord.event_time.asc())
            .limit(limit)
        )
        result = await self._session.execute(statement)
        return [
            PnlPoint(
                event_time=row.event_time,
                coin=row.coin,
                profit=float(row.profit or 0.0),
            )
            for row in result.all()
        ]


@dataclass(frozen=True, slots=True)
class AggregatedStats:
    """Portfolio-wide aggregates computed from completed signals."""

    total_profit: float
    win_count: int
    completed_count: int
    avg_profit: float | None
    max_drawdown: float
    avg_drawdown: float | None


@dataclass(frozen=True, slots=True)
class CoinStats:
    """Per-coin aggregated performance metrics."""

    coin: str
    total_profit: float
    win_count: int
    completed_count: int
    avg_profit: float | None


@dataclass(frozen=True, slots=True)
class PnlPoint:
    """Single point in the cumulative profit time series."""

    event_time: datetime
    coin: str
    profit: float
