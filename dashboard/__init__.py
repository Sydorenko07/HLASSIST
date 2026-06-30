"""Модуль Dashboard (Етап 10).

Web-інтерфейс з графіками, статистикою Win Rate, PnL,
середнім прибутком, drawdown та рейтингом монет.
"""

from dashboard.app import create_app
from dashboard.routes import router
from dashboard.schemas import (
    CoinPerformance,
    DashboardData,
    PnLPoint,
    SignalSummary,
    SummaryStats,
)
from dashboard.service import DashboardConfig, DashboardService

__all__ = [
    "CoinPerformance",
    "DashboardConfig",
    "DashboardData",
    "DashboardService",
    "PnLPoint",
    "SignalSummary",
    "SummaryStats",
    "create_app",
    "router",
]
