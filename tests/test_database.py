"""Tests for async database persistence."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from database.repository import SignalRepository
from database.session import create_engine, drop_db, init_db


@pytest.mark.asyncio
async def test_signal_repository_persists_signal() -> None:
    """Repository stores and reads a complete market signal record."""
    engine = create_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    await init_db(engine)
    try:
        async with session_factory() as session:
            repository = SignalRepository(session)
            record = await repository.create_signal(
                event_time=datetime(2026, 6, 29, tzinfo=UTC),
                coin="btc",
                twap=1_000_000.0,
                price=61_500.0,
                open_interest=500_000_000.0,
                funding=0.0001,
                volume=25_000_000.0,
                cvd=1_500_000.0,
                liquidity=4_200_000.0,
                direction="LONG",
                score=87.5,
                signal_result="pending",
                profit=0.0,
                max_drawdown=0.0,
            )

            assert record.id is not None
            assert record.coin == "BTC"
            assert await repository.count() == 1

            recent = await repository.list_recent(coin="BTC")
            assert len(recent) == 1
            assert recent[0].price == 61_500.0
    finally:
        await drop_db(engine)
        await engine.dispose()
