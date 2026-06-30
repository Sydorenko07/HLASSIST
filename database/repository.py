"""Async repository for storing and reading market signal records."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Select, func, select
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
