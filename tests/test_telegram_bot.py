"""Tests for Telegram signal message formatting."""

from __future__ import annotations

from datetime import UTC, datetime

from analyzer import ComponentScore, SignalScore
from indicators.realtime import IndicatorSnapshot
from telegram import TelegramSignalBot
from twap_detector import TwapDirection, TwapSignal


def make_twap(direction: TwapDirection = TwapDirection.LONG) -> TwapSignal:
    """Build a TWAP signal for Telegram tests."""
    return TwapSignal(
        coin="BTC",
        direction=direction,
        size=2_500_000.0,
        duration_minutes=30.0,
        received_at=datetime(2026, 6, 29, tzinfo=UTC),
        raw_text="TWAP BTC",
    )


def make_score(score: float = 88.0, direction: TwapDirection = TwapDirection.LONG) -> SignalScore:
    """Build a score object with component reasons."""
    return SignalScore(
        coin="BTC",
        direction=direction,
        score=score,
        raw_score=score,
        components=(
            ComponentScore("twap_size", 2_500_000.0, 15.0, 30.0, "TWAP size confirms flow"),
            ComponentScore("cvd", 10_000.0, 10.0, 10.0, "CVD confirms direction"),
        ),
    )


def make_snapshot() -> IndicatorSnapshot:
    """Build an indicator snapshot for Telegram tests."""
    return IndicatorSnapshot(
        coin="BTC",
        open_interest=100_000_000.0,
        open_interest_change_pct=3.5,
        cvd=10_000.0,
        volume_delta=5_000.0,
        rolling_volume=25_000.0,
        atr=100.0,
        vwap=60_000.0,
        ema=59_900.0,
        rsi=55.0,
        orderbook_imbalance=0.25,
        liquidity=150_000.0,
        liquidity_zones=(),
    )


def test_telegram_message_contains_required_fields() -> None:
    """Formatted message includes all fields required by stage 8."""
    message = TelegramSignalBot().build_signal_message(
        twap=make_twap(),
        score=make_score(),
        indicators=make_snapshot(),
        funding=0.0001,
    )

    assert "BTC LONG" in message
    assert "Score:" in message
    assert "Probability:" in message
    assert "Reasons" in message
    assert "TWAP:" in message
    assert "OI:" in message
    assert "Funding:" in message
    assert "CVD:" in message
    assert "Volume:" in message
    assert "Recommended Stop Loss:" in message
    assert "Take Profit:" in message
    assert "Risk Reward:" in message


def test_risk_levels_for_long_and_short() -> None:
    """Risk levels use ATR below long entries and above short entries."""
    snapshot = make_snapshot()
    long_risk = TelegramSignalBot.calculate_risk_levels(
        direction=TwapDirection.LONG, indicators=snapshot
    )
    short_risk = TelegramSignalBot.calculate_risk_levels(
        direction=TwapDirection.SHORT, indicators=snapshot
    )

    assert long_risk.entry_price == 60_000.0
    assert long_risk.stop_loss == 59_850.0
    assert long_risk.take_profit == 60_300.0
    assert short_risk.stop_loss == 60_150.0
    assert short_risk.take_profit == 59_700.0
    assert long_risk.risk_reward == 2.0


class RecordingBot(TelegramSignalBot):
    """Telegram bot test double that records messages instead of sending them."""

    def __init__(self) -> None:
        """Create a recording bot."""
        super().__init__()
        self.messages = []

    async def send_message(self, text: str) -> None:
        """Record outgoing messages."""
        self.messages.append(text)


async def test_send_signal_skips_ignored_signals() -> None:
    """Ignored signals are not sent unless explicitly requested."""
    bot = RecordingBot()
    sent = await bot.send_signal(
        twap=make_twap(),
        score=make_score(score=20.0),
        indicators=make_snapshot(),
    )

    assert sent is False
    assert bot.messages == []


async def test_send_signal_sends_actionable_signals() -> None:
    """Actionable signals are formatted and sent."""
    bot = RecordingBot()
    sent = await bot.send_signal(
        twap=make_twap(),
        score=make_score(score=88.0),
        indicators=make_snapshot(),
    )

    assert sent is True
    assert len(bot.messages) == 1
    assert "Strong Entry" in bot.messages[0]
