"""Сервіс підрахунку статистики Dashboard (Етап 10).

Перетворює сирі агрегати з репозиторію на готові для відображення
метрики: Win Rate, PnL, середній прибуток, просадку, рейтинг монет
та часовий ряд кумулятивного прибутку.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dashboard.schemas import (
    CoinPerformance,
    DashboardData,
    PnLPoint,
    SignalSummary,
    SummaryStats,
)
from database.repository import SignalRepository

if TYPE_CHECKING:
    pass


@dataclass(slots=True)
class DashboardConfig:
    """Налаштування вибірок Dashboard: обсяги та межі рейтингів."""

    recent_signals_limit: int = 20
    coin_ranking_limit: int = 50
    pnl_series_limit: int = 500


class DashboardService:
    """Збирає повну статистику сигналів для Dashboard з репозиторію."""

    def __init__(
        self,
        repository: SignalRepository,
        *,
        config: DashboardConfig | None = None,
    ) -> None:
        """Створити сервіс поверх репозиторію сигналів.

        Args:
            repository: Активний репозиторій з відкритою async-сесією.
            config: Обсяги вибірок (останні сигнали, рейтинги, ряд PnL).
        """
        self._repository = repository
        self._config = config or DashboardConfig()

    async def build(self) -> DashboardData:
        """Зібрати повну відповідь Dashboard за один виклик.

        Returns:
            Екземпляр ``DashboardData`` зі статистикою, рейтингами
            монет, кумулятивним PnL та останніми сигналами.
        """
        aggregated, coin_stats, pnl_points, recent, total_count = await self._collect_raw()

        summary = self._build_summary(aggregated, coin_stats, total_count)
        top_coins, worst_coins = self._split_coin_ranking(coin_stats)
        pnl_series = self._build_pnl_series(pnl_points)
        recent_signals = self._build_recent_signals(recent)

        return DashboardData(
            summary=summary,
            top_coins=top_coins,
            worst_coins=worst_coins,
            pnl_series=pnl_series,
            recent_signals=recent_signals,
        )

    async def summary(self) -> SummaryStats:
        """Повернути лише зведені KPI без рейтингів та часових рядів."""
        aggregated, coin_stats, total_count = await self._collect_summary_raw()
        return self._build_summary(aggregated, coin_stats, total_count)

    async def _collect_raw(self):
        """Виконати всі асинхронні запити агрегатів одним batch-ом."""
        aggregated = await self._repository.aggregate_stats()
        coin_stats = await self._repository.coin_stats(limit=self._config.coin_ranking_limit)
        pnl_points = await self._repository.pnl_series(limit=self._config.pnl_series_limit)
        recent = await self._repository.list_recent(limit=self._config.recent_signals_limit)
        total_count = await self._repository.count()
        return aggregated, coin_stats, pnl_points, recent, total_count

    async def _collect_summary_raw(self):
        """Виконати лише ті запити, що потрібні для зведених KPI."""
        aggregated = await self._repository.aggregate_stats()
        coin_stats = await self._repository.coin_stats(limit=self._config.coin_ranking_limit)
        total_count = await self._repository.count()
        return aggregated, coin_stats, total_count

    @staticmethod
    def _build_summary(aggregated, coin_stats, total_count) -> SummaryStats:
        """Скласти зведені метрики з портфельних і per-coin агрегатів."""
        completed = aggregated.completed_count
        win_count = aggregated.win_count
        loss_count = max(completed - win_count, 0)
        win_rate = (win_count / completed * 100.0) if completed else 0.0
        avg_profit = aggregated.avg_profit if aggregated.avg_profit is not None else 0.0
        avg_drawdown = aggregated.avg_drawdown if aggregated.avg_drawdown is not None else 0.0

        best_coin = DashboardService._extreme_coin(coin_stats, best=True)
        worst_coin = DashboardService._extreme_coin(coin_stats, best=False)

        return SummaryStats(
            total_signals=total_count,
            completed_signals=completed,
            win_count=win_count,
            loss_count=loss_count,
            win_rate=round(win_rate, 2),
            total_pnl=round(aggregated.total_profit, 4),
            avg_profit=round(avg_profit, 4),
            avg_drawdown=round(avg_drawdown, 4),
            max_drawdown=round(aggregated.max_drawdown, 4),
            best_coin=best_coin,
            worst_coin=worst_coin,
        )

    @staticmethod
    def _split_coin_ranking(coin_stats) -> tuple[list[CoinPerformance], list[CoinPerformance]]:
        """Поділити per-coin агрегати на топ-найкращих та топ-найгірших."""
        best = [DashboardService._to_coin_performance(c) for c in coin_stats[:10]]
        worst_sorted = sorted(coin_stats, key=lambda c: c.total_profit)[:10]
        worst = [DashboardService._to_coin_performance(c) for c in worst_sorted]
        return best, worst

    @staticmethod
    def _build_pnl_series(pnl_points) -> list[PnLPoint]:
        """Накопичити кумулятивний PnL із послідовності точок прибутку."""
        series: list[PnLPoint] = []
        cumulative = 0.0
        for point in pnl_points:
            cumulative += point.profit
            series.append(
                PnLPoint(
                    timestamp=point.event_time.isoformat(),
                    coin=point.coin,
                    pnl=round(cumulative, 4),
                )
            )
        return series

    @staticmethod
    def _build_recent_signals(recent) -> list[SignalSummary]:
        """Перетворити ORM-записи на стислі DTO для таблиці."""
        return [
            SignalSummary(
                id=record.id,
                event_time=record.event_time,
                coin=record.coin,
                direction=record.direction,
                score=record.score,
                signal_result=record.signal_result,
                profit=record.profit,
                max_drawdown=record.max_drawdown,
            )
            for record in recent
        ]

    @staticmethod
    def _to_coin_performance(stats) -> CoinPerformance:
        """Перетворити per-coin агрегат на DTO Win Rate та прибутку."""
        completed = stats.completed_count
        win_rate = (stats.win_count / completed * 100.0) if completed else 0.0
        avg_profit = stats.avg_profit if stats.avg_profit is not None else 0.0
        return CoinPerformance(
            coin=stats.coin,
            total_pnl=round(stats.total_profit, 4),
            avg_profit=round(avg_profit, 4),
            win_rate=round(win_rate, 2),
            win_count=stats.win_count,
            completed_signals=completed,
        )

    @staticmethod
    def _extreme_coin(coin_stats, *, best: bool) -> str | None:
        """Знайти монету з найбільшим (best) або найменшим прибутком."""
        if not coin_stats:
            return None
        ordered = sorted(coin_stats, key=lambda c: c.total_profit, reverse=best)
        return ordered[0].coin
