"""Tests for Telegram TWAP parsing."""

from __future__ import annotations

from datetime import UTC, datetime

try:
    import pytest
except ImportError:
    class _Mark:
        @staticmethod
        def asyncio(func):
            return func

    class _PytestFallback:
        mark = _Mark()

    pytest = _PytestFallback()

from twap_detector import TwapDirection, TwapTelethonClient, parse_twap_message


def test_parse_twap_message_with_explicit_fields() -> None:
    """Parser extracts coin, direction, size, and duration from clear alerts."""
    signal = parse_twap_message(
        "TWAP alert coin: BTC direction LONG size: $2.5m duration: 30 min",
        received_at=datetime(2026, 6, 29, tzinfo=UTC),
        message_id=10,
    )

    assert signal is not None
    assert signal.coin == "BTC"
    assert signal.direction == TwapDirection.LONG
    assert signal.size == 2_500_000.0
    assert signal.duration_minutes == 30.0
    assert signal.message_id == 10


def test_parse_twap_message_with_ticker_format() -> None:
    """Parser supports compact ticker-style Telegram alerts."""
    signal = parse_twap_message("TWAP SELL $ETH notional 750k over 2h")

    assert signal is not None
    assert signal.coin == "ETH"
    assert signal.direction == TwapDirection.SHORT
    assert signal.size == 750_000.0
    assert signal.duration_minutes == 120.0


def test_parse_twap_message_ignores_non_twap_text() -> None:
    """Parser ignores messages that do not mention TWAP."""
    assert parse_twap_message("BTC is moving fast") is None


@pytest.mark.asyncio
async def test_twap_client_dispatches_parsed_signal() -> None:
    """Telethon wrapper dispatches parsed signals without a live Telegram connection."""
    received = []

    async def on_signal(signal):
        received.append(signal)

    client = TwapTelethonClient(on_signal=on_signal)
    signal = await client.parse_text("TWAP buy $SOL amount 1m for 15m")

    assert signal is not None
    assert received == [signal]
    assert signal.coin == "SOL"
