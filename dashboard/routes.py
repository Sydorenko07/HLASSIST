"""Маршрути Dashboard API та HTML-сторінки (Етап 10).

Надає JSON-endpoints для метрик/рейтингів/часового ряду PnL,
окремий endpoint зведення, а також головну сторінку Dashboard.
Усі маршрути читають дані з БД через session-dependency.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from dashboard.schemas import CoinPerformance, DashboardData, SummaryStats
from dashboard.service import DashboardConfig, DashboardService
from database.repository import SignalRepository
from database.session import SessionLocal

# Шаблон HTML лежить поруч із модулем у dashboard/templates/.
_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))

router = APIRouter()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Надати async-сесію БД та закрити її після запиту.

    Yields:
        Активну ``AsyncSession`` для одного HTTP-запиту.
    """
    async with SessionLocal() as session:
        yield session


def _service(session: AsyncSession, *, config: DashboardConfig | None = None) -> DashboardService:
    """Створити сервіс Dashboard для переданої сесії.

    Args:
        session: Активна async-сесія БД.
        config: Опціональні межі вибірок.

    Returns:
        ``DashboardService`` загорнутий у ``SignalRepository``.
    """
    return DashboardService(SignalRepository(session), config=config)


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def dashboard_page(request: Request) -> HTMLResponse:
    """Повернути HTML-сторінку Dashboard.

    Args:
        request: Вхідний HTTP-запит (для шаблонізатора).

    Returns:
        Готовану HTML-сторінку Dashboard; дані підтягуються клієнтом
        через JSON-endpoints.
    """
    return templates.TemplateResponse(request, "dashboard.html")


@router.get("/api/dashboard", response_model=DashboardData)
async def get_dashboard(
    session: AsyncSession = Depends(get_db_session),
) -> DashboardData:
    """Повернути повний набір даних Dashboard (метрики, рейтинг, PnL).

    Args:
        session: Вставлена async-сесія БД.

    Returns:
        ``DashboardData`` зі статистикою, рейтингами монет, рядом PnL
        та останніми сигналами.
    """
    try:
        return await _service(session).build()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"dashboard error: {exc}") from exc


@router.get("/api/dashboard/summary", response_model=SummaryStats)
async def get_summary(
    session: AsyncSession = Depends(get_db_session),
) -> SummaryStats:
    """Повернути лише зведені KPI (Win Rate, PnL, просадка).

    Args:
        session: Вставлена async-сесія БД.

    Returns:
        ``SummaryStats`` з ключовими показниками ефективності.
    """
    try:
        return await _service(session).summary()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"summary error: {exc}") from exc


@router.get("/api/dashboard/coins/top", response_model=list[CoinPerformance])
async def get_top_coins(
    session: AsyncSession = Depends(get_db_session),
) -> list[CoinPerformance]:
    """Повернути рейтинг найкращих монет за прибутком.

    Args:
        session: Вставлена async-сесія БД.

    Returns:
        Список ``CoinPerformance``, відсортований за спаданням PnL.
    """
    data = await _service(session).build()
    return data.top_coins


@router.get("/api/dashboard/coins/worst", response_model=list[CoinPerformance])
async def get_worst_coins(
    session: AsyncSession = Depends(get_db_session),
) -> list[CoinPerformance]:
    """Повернути рейтинг найгірших монет за прибутком.

    Args:
        session: Вставлена async-сесія БД.

    Returns:
        Список ``CoinPerformance``, відсортований за зростанням PnL.
    """
    data = await _service(session).build()
    return data.worst_coins


def override_db_session(session_factory: Any) -> dict[Any, Any]:
    """Побудувати overrides-словник, що підставляє тестову сесію.

    Використовується у тестах для підміни глобального SessionLocal.

    Args:
        session_factory: Фабрика async-сесій (наприклад, ``async_sessionmaker``).

    Returns:
        Словник ``{get_db_session: override}`` для ``app.dependency_overrides``.
    """

    async def _override() -> AsyncIterator[AsyncSession]:
        """Надати сесію з переданої тестової фабрики."""
        async with session_factory() as session:
            yield session

    return {get_db_session: _override}
