"""Pydantic-моделі відповідей Dashboard API (Етап 10).

Описують форму JSON, яку повертають маршрути Dashboard:
ключові метрики, рейтинги монет, часовий ряд PnL та останні сигнали.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SummaryStats(BaseModel):
    """Зведені KPI: Win Rate, PnL, середній прибуток, просадка, обсяг сигналів."""

    model_config = ConfigDict(frozen=True)

    total_signals: int
    completed_signals: int
    win_count: int
    loss_count: int
    win_rate: float
    total_pnl: float
    avg_profit: float
    avg_drawdown: float
    max_drawdown: float
    best_coin: str | None
    worst_coin: str | None


class CoinPerformance(BaseModel):
    """Продуктивність однієї монети: PnL, Win Rate, кількість сигналів."""

    model_config = ConfigDict(frozen=True)

    coin: str
    total_pnl: float
    avg_profit: float
    win_rate: float
    win_count: int
    completed_signals: int


class PnLPoint(BaseModel):
    """Одна точка кумулятивного PnL у часі."""

    model_config = ConfigDict(frozen=True)

    timestamp: str
    coin: str
    pnl: float


class SignalSummary(BaseModel):
    """Стислий запис останнього сигналу для таблиці."""

    model_config = ConfigDict(frozen=True)

    id: int
    event_time: datetime
    coin: str
    direction: str | None
    score: float | None
    signal_result: str | None
    profit: float | None
    max_drawdown: float | None


class DashboardData(BaseModel):
    """Повна відповідь для відображення Dashboard."""

    summary: SummaryStats
    top_coins: list[CoinPerformance]
    worst_coins: list[CoinPerformance]
    pnl_series: list[PnLPoint]
    recent_signals: list[SignalSummary]
