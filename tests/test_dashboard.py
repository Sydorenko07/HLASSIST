"""Тести для Dashboard (Етап 10): статистика, агрегати репозиторію, API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from dashboard import create_app
from dashboard.routes import override_db_session
from dashboard.service import DashboardConfig, DashboardService
from database.repository import SignalRepository
from database.session import create_engine, drop_db, init_db


@pytest.fixture
async def memory_engine():
    """Створити in-memory SQLite engine + схему та прибрати після тесту."""
    engine = create_engine("sqlite+aiosqlite:///:memory:")
    await init_db(engine)
    try:
        yield engine
    finally:
        await drop_db(engine)
        await engine.dispose()


async def _seed(engine, *, btc_wins: int = 3, btc_losses: int = 1, eth_signals: int = 1):
    """Заповнити БД завершеними сигналами: BTC (3W/1L) та ETH (1 програш)."""
    factory = async_sessionmaker(engine, expire_on_commit=False)
    base_time = datetime(2026, 6, 29, 12, 0, tzinfo=UTC)

    async with factory() as session:
        repo = SignalRepository(session)
        for i in range(btc_wins):
            await repo.create_signal(
                event_time=base_time + timedelta(minutes=i),
                coin="BTC",
                direction="LONG",
                score=80.0 + i,
                profit=0.02 + i * 0.001,
                max_drawdown=0.005,
                signal_result="win",
            )
        for i in range(btc_losses):
            await repo.create_signal(
                event_time=base_time + timedelta(minutes=10 + i),
                coin="BTC",
                direction="LONG",
                score=58.0,
                profit=-0.015,
                max_drawdown=0.012,
                signal_result="loss",
            )
        for i in range(eth_signals):
            await repo.create_signal(
                event_time=base_time + timedelta(minutes=20 + i),
                coin="ETH",
                direction="SHORT",
                score=62.0,
                profit=-0.03,
                max_drawdown=0.02,
                signal_result="loss",
            )


# ------------------------------------------------------------------
# Repository aggregates
# ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_repository_aggregate_stats_counts_wins_and_profit(memory_engine):
    """aggregate_stats рахує wins, completed, total PnL та просадку."""
    await _seed(memory_engine)

    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    async with factory() as session:
        stats = await SignalRepository(session).aggregate_stats()

    # BTC: 0.02 + 0.021 + 0.022 - 0.015 = 0.048 ; ETH: -0.03
    assert stats.completed_count == 5
    assert stats.win_count == 3
    assert round(stats.total_profit, 4) == round(0.048 - 0.03, 4)
    assert stats.max_drawdown == pytest.approx(0.02, abs=1e-6)


@pytest.mark.asyncio
async def test_repository_coin_stats_orders_by_profit(memory_engine):
    """coin_stats повертає per-coin агрегати, відсортовані за спаданням PnL."""
    await _seed(memory_engine)

    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    async with factory() as session:
        coins = await SignalRepository(session).coin_stats()

    assert len(coins) == 2
    assert coins[0].coin == "BTC"  # net positive
    assert coins[1].coin == "ETH"  # net negative
    assert coins[0].win_count == 3
    assert coins[1].completed_count == 1


@pytest.mark.asyncio
async def test_repository_pnl_series_is_chronological(memory_engine):
    """pnl_series повертає точки у хронологічному порядку."""
    await _seed(memory_engine)

    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    async with factory() as session:
        series = await SignalRepository(session).pnl_series()

    times = [p.event_time for p in series]
    assert times == sorted(times)
    assert len(series) == 5


# ------------------------------------------------------------------
# DashboardService
# ------------------------------------------------------------------


@pytest.mark.asyncio
async def test_service_summary_win_rate_and_extreme_coins(memory_engine):
    """Сервіс рахує Win Rate 60% та визначає best=BTC, worst=ETH."""
    await _seed(memory_engine)

    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    async with factory() as session:
        service = DashboardService(SignalRepository(session))
        summary = await service.summary()

    assert summary.total_signals == 5
    assert summary.completed_signals == 5
    assert summary.win_count == 3
    assert summary.loss_count == 2
    assert summary.win_rate == 60.0  # 3/5
    assert summary.best_coin == "BTC"
    assert summary.worst_coin == "ETH"
    assert summary.total_pnl == pytest.approx(0.048 - 0.03, abs=1e-4)


@pytest.mark.asyncio
async def test_service_build_returns_full_dashboard_data(memory_engine):
    """build() повертає метрики, рейтинги, кумулятивний PnL та останні сигнали."""
    await _seed(memory_engine)

    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    async with factory() as session:
        cfg = DashboardConfig(recent_signals_limit=3)
        service = DashboardService(SignalRepository(session), config=cfg)
        data = await service.build()

    assert data.summary.win_rate == 60.0
    assert data.top_coins[0].coin == "BTC"
    assert data.worst_coins[0].coin == "ETH"
    # Кумулятивний PnL монотонно точковий, остання точка = total PnL.
    assert len(data.pnl_series) == 5
    assert data.pnl_series[-1].pnl == pytest.approx(0.048 - 0.03, abs=1e-4)
    assert len(data.recent_signals) == 3


@pytest.mark.asyncio
async def test_service_handles_empty_database(memory_engine):
    """Порожня БД дає нульові метрики без помилок."""
    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    async with factory() as session:
        summary = await DashboardService(SignalRepository(session)).summary()

    assert summary.total_signals == 0
    assert summary.win_rate == 0.0
    assert summary.best_coin is None
    assert summary.worst_coin is None


# ------------------------------------------------------------------
# FastAPI endpoints
# ------------------------------------------------------------------


@pytest.fixture
def dashboard_app(memory_engine):
    """Створити FastAPI-додаток із підміною сесії на in-memory БД."""
    factory = async_sessionmaker(memory_engine, expire_on_commit=False)
    app = create_app()
    app.dependency_overrides.update(override_db_session(factory))
    return app


@pytest.mark.asyncio
async def test_api_dashboard_returns_aggregated_payload(memory_engine, dashboard_app):
    """/api/dashboard повертає повну статистику після seeding-у."""
    from fastapi.testclient import TestClient

    await _seed(memory_engine)
    with TestClient(dashboard_app) as client:
        response = client.get("/api/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["win_rate"] == 60.0
    assert body["summary"]["win_count"] == 3
    assert body["top_coins"][0]["coin"] == "BTC"
    assert body["worst_coins"][0]["coin"] == "ETH"
    assert body["pnl_series"][-1]["pnl"] == pytest.approx(0.048 - 0.03, abs=1e-4)


@pytest.mark.asyncio
async def test_api_summary_endpoint(memory_engine, dashboard_app):
    """/api/dashboard/summary повертає лише зведені KPI."""
    from fastapi.testclient import TestClient

    await _seed(memory_engine)
    with TestClient(dashboard_app) as client:
        response = client.get("/api/dashboard/summary")

    assert response.status_code == 200
    summary = response.json()
    assert summary["completed_signals"] == 5
    assert summary["best_coin"] == "BTC"


@pytest.mark.asyncio
async def test_api_top_and_worst_coins_endpoints(memory_engine, dashboard_app):
    """Endpoints рейтингів повертають відповідно best/worst монети."""
    from fastapi.testclient import TestClient

    await _seed(memory_engine)
    with TestClient(dashboard_app) as client:
        top = client.get("/api/dashboard/coins/top")
        worst = client.get("/api/dashboard/coins/worst")

    assert top.status_code == 200
    assert worst.status_code == 200
    assert top.json()[0]["coin"] == "BTC"
    assert worst.json()[0]["coin"] == "ETH"


@pytest.mark.asyncio
async def test_dashboard_html_page_served(memory_engine, dashboard_app):
    """Головна сторінка '/' віддає HTML-сторінку Dashboard."""
    from fastapi.testclient import TestClient

    with TestClient(dashboard_app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Trading Assistant" in response.text
