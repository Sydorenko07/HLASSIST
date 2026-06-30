"""Telegram bot for sending formatted trading signal alerts."""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any

from analyzer import SignalAction, SignalDecision, SignalRules, SignalScore
from config.settings import Settings, settings
from indicators.realtime import IndicatorSnapshot
from logger.setup import get_logger
from twap_detector import TwapDirection, TwapSignal

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RiskLevels:
    """Recommended stop loss and take profit levels for a signal."""

    entry_price: float | None
    stop_loss: float | None
    take_profit: float | None
    risk_reward: float | None


class TelegramSignalBot:
    """Async Telegram bot that sends signal analysis messages."""

    def __init__(
        self,
        config: Settings = settings,
        *,
        rules: SignalRules | None = None,
        bot_api_base_url: str = "https://api.telegram.org",
    ) -> None:
        """Create a Telegram signal bot from application settings."""
        self._settings = config
        self._rules = rules or SignalRules()
        self._bot_api_base_url = bot_api_base_url.rstrip("/")

    @property
    def is_configured(self) -> bool:
        """Return whether bot token and target chat id are configured."""
        return bool(self._settings.telegram_bot_token and self._settings.telegram_chat_id)

    async def send_signal(
        self,
        *,
        twap: TwapSignal,
        score: SignalScore,
        indicators: IndicatorSnapshot,
        funding: float | None = None,
        entry_price: float | None = None,
        notify_ignored: bool = False,
    ) -> bool:
        """Format and send a trading signal to Telegram."""
        decision = self._rules.classify(score)
        if not decision.should_notify and not notify_ignored:
            logger.info("Signal ignored by rules: %s score %.2f", score.coin, score.score)
            return False
        message = self.build_signal_message(
            twap=twap,
            score=score,
            decision=decision,
            indicators=indicators,
            funding=funding,
            entry_price=entry_price,
        )
        await self.send_message(message)
        return True

    async def send_message(self, text: str) -> None:
        """Send raw HTML-formatted text to the configured Telegram chat."""
        if not self.is_configured:
            raise RuntimeError("Telegram bot token and chat id are not configured")

        aiohttp = self._load_aiohttp()
        url = f"{self._bot_api_base_url}/bot{self._settings.telegram_bot_token}/sendMessage"
        payload = {
            "chat_id": self._settings.telegram_chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=15) as response:
                body = await response.text()
                if response.status >= 400:
                    raise RuntimeError(f"Telegram sendMessage failed: {response.status} {body}")

    def build_signal_message(
        self,
        *,
        twap: TwapSignal,
        score: SignalScore,
        decision: SignalDecision | None = None,
        indicators: IndicatorSnapshot,
        funding: float | None = None,
        entry_price: float | None = None,
    ) -> str:
        """Build the Telegram message required by stage 8."""
        decision = decision or self._rules.classify(score)
        risk = self.calculate_risk_levels(
            direction=twap.direction,
            indicators=indicators,
            entry_price=entry_price,
        )
        probability = self._probability_from_score(score.score)
        reasons = self._format_reasons(score)

        lines = [
            f"<b>{html.escape(score.coin)} {html.escape(twap.direction.value)}</b>",
            f"Signal: <b>{html.escape(decision.action.value)}</b>",
            f"Score: <b>{score.score:.2f}/100</b>",
            f"Probability: <b>{probability:.1f}%</b>",
            "",
            "<b>Reasons</b>",
            reasons,
            "",
            "<b>Market Data</b>",
            f"TWAP: {self._format_number(twap.size)} over {self._format_duration(twap.duration_minutes)}",
            f"OI: {self._format_number(indicators.open_interest)} ({indicators.open_interest_change_pct:.2f}%)",
            f"Funding: {self._format_percent(funding)}",
            f"CVD: {self._format_number(indicators.cvd)}",
            f"Volume: {self._format_number(indicators.rolling_volume)}",
            "",
            "<b>Risk Plan</b>",
            f"Entry Price: {self._format_price(risk.entry_price)}",
            f"Recommended Stop Loss: {self._format_price(risk.stop_loss)}",
            f"Take Profit: {self._format_price(risk.take_profit)}",
            f"Risk Reward: {self._format_risk_reward(risk.risk_reward)}",
        ]
        return "\n".join(lines)

    @staticmethod
    def calculate_risk_levels(
        *,
        direction: TwapDirection,
        indicators: IndicatorSnapshot,
        entry_price: float | None = None,
        atr_multiplier: float = 1.5,
        reward_multiplier: float = 2.0,
    ) -> RiskLevels:
        """Calculate recommended SL, TP, and risk-reward from ATR."""
        price = entry_price or indicators.vwap or indicators.ema
        atr = indicators.atr
        if price is None or atr is None or atr <= 0:
            return RiskLevels(entry_price=price, stop_loss=None, take_profit=None, risk_reward=None)

        risk_distance = atr * atr_multiplier
        reward_distance = risk_distance * reward_multiplier
        if direction == TwapDirection.SHORT:
            stop_loss = price + risk_distance
            take_profit = price - reward_distance
        else:
            stop_loss = price - risk_distance
            take_profit = price + reward_distance
        return RiskLevels(
            entry_price=price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            risk_reward=reward_multiplier,
        )

    @staticmethod
    def _probability_from_score(score: float) -> float:
        """Convert score into a simple probability estimate for notification text."""
        return max(0.0, min(float(score), 100.0))

    @staticmethod
    def _format_reasons(score: SignalScore, limit: int = 5) -> str:
        """Format strongest component reasons for Telegram."""
        components = sorted(score.components, key=lambda item: item.score, reverse=True)
        reasons = [component.reason for component in components if component.score > 0][:limit]
        if not reasons:
            return "- No strong confirming factors yet"
        return "\n".join(f"- {html.escape(reason)}" for reason in reasons)

    @staticmethod
    def _format_number(value: float | None) -> str:
        """Format compact numeric market values."""
        if value is None:
            return "n/a"
        abs_value = abs(value)
        if abs_value >= 1_000_000_000:
            return f"{value / 1_000_000_000:.2f}B"
        if abs_value >= 1_000_000:
            return f"{value / 1_000_000:.2f}M"
        if abs_value >= 1_000:
            return f"{value / 1_000:.2f}K"
        return f"{value:.4f}"

    @staticmethod
    def _format_price(value: float | None) -> str:
        """Format price levels for Telegram."""
        if value is None:
            return "n/a"
        return f"{value:,.4f}"

    @staticmethod
    def _format_percent(value: float | None) -> str:
        """Format funding values as percentages."""
        if value is None:
            return "n/a"
        return f"{value * 100:.4f}%"

    @staticmethod
    def _format_duration(value: float | None) -> str:
        """Format TWAP duration in minutes."""
        if value is None:
            return "n/a"
        return f"{value:.0f} min"

    @staticmethod
    def _format_risk_reward(value: float | None) -> str:
        """Format risk-reward ratio."""
        if value is None:
            return "n/a"
        return f"1:{value:.2f}"

    @staticmethod
    def _load_aiohttp() -> Any:
        """Import aiohttp lazily so message formatting can be tested without it."""
        try:
            import aiohttp
        except ImportError as exc:
            raise RuntimeError("aiohttp is required to send Telegram messages") from exc
        return aiohttp
