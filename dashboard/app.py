"""FastAPI-додаток Dashboard (Етап 10).

Відображає графіки, статистику сигналів, Win Rate, PnL,
середній прибуток, drawdown та рейтинг найкращих/найгірших монет.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from config.settings import Settings, settings
from dashboard.routes import router
from database.session import init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Ініціалізувати схему БД перед обслуговуванням запитів.

    Args:
        app: Екземпляр FastAPI-додатку (не використовується безпосередньо).
    """
    await init_db()
    yield


def create_app(config: Settings = settings) -> FastAPI:
    """Створити та налаштувати FastAPI-додаток Dashboard.

    Реєструє маршрути JSON-API та HTML-сторінки та підключає lifespan-
    хук для ініціалізації таблиць БД.

    Args:
        config: Налаштування додатку (використовуються для ініціалізації БД).

    Returns:
        Налаштований екземпляр ``FastAPI`` з маршрутом Dashboard.
    """
    app = FastAPI(
        title="Hyperliquid Trading Assistant — Dashboard",
        description="Графіки, статистика сигналів, Win Rate, PnL та рейтинг монет.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(router)
    return app
