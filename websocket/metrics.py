"""Метрики затримки та здоров'я WebSocket-потоків."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class ChannelMetrics:
    """Статистика одного каналу даних."""

    name: str
    message_count: int = 0
    last_received_at_ms: int = 0
    inter_arrival_ms: deque[float] = field(default_factory=lambda: deque(maxlen=500))
    server_latency_ms: deque[float] = field(default_factory=lambda: deque(maxlen=500))

    def record(self, server_time_ms: int | None = None) -> None:
        """Реєструє отримання повідомлення.

        Args:
            server_time_ms: Timestamp біржі (мс), якщо доступний.
        """
        now_ms = int(time.time() * 1000)

        if self.last_received_at_ms > 0:
            self.inter_arrival_ms.append(now_ms - self.last_received_at_ms)

        if server_time_ms is not None and server_time_ms > 0:
            self.server_latency_ms.append(now_ms - server_time_ms)

        self.last_received_at_ms = now_ms
        self.message_count += 1

    @property
    def avg_inter_arrival_ms(self) -> float:
        """Середній інтервал між повідомленнями (мс)."""
        if not self.inter_arrival_ms:
            return 0.0
        return sum(self.inter_arrival_ms) / len(self.inter_arrival_ms)

    @property
    def avg_server_latency_ms(self) -> float:
        """Середня різниця між локальним часом і timestamp біржі (мс)."""
        if not self.server_latency_ms:
            return 0.0
        return sum(self.server_latency_ms) / len(self.server_latency_ms)

    @property
    def is_healthy(self) -> bool:
        """Чи надходили дані протягом останніх 30 секунд."""
        if self.message_count == 0:
            return False
        return (int(time.time() * 1000) - self.last_received_at_ms) < 30_000


@dataclass
class StreamHealthMonitor:
    """Монітор здоров'я всіх WebSocket-каналів."""

    channels: dict[str, ChannelMetrics] = field(default_factory=dict)

    def get_or_create(self, channel: str) -> ChannelMetrics:
        """Повертає метрики каналу, створюючи їх за потреби."""
        if channel not in self.channels:
            self.channels[channel] = ChannelMetrics(name=channel)
        return self.channels[channel]

    def record(self, channel: str, server_time_ms: int | None = None) -> None:
        """Реєструє повідомлення для каналу."""
        self.get_or_create(channel).record(server_time_ms)

    def summary(self) -> dict[str, dict[str, float | int | bool]]:
        """Повертає зведену статистику по всіх каналах."""
        return {
            name: {
                "count": metrics.message_count,
                "avg_inter_arrival_ms": round(metrics.avg_inter_arrival_ms, 2),
                "avg_server_latency_ms": round(metrics.avg_server_latency_ms, 2),
                "healthy": metrics.is_healthy,
            }
            for name, metrics in sorted(self.channels.items())
        }

    def all_required_healthy(self, required: set[str]) -> bool:
        """Перевіряє, чи всі обов'язкові канали активні."""
        return all(
            self.channels.get(name) is not None
            and self.channels[name].message_count > 0
            and self.channels[name].is_healthy
            for name in required
        )
