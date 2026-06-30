"""Parser for Telegram TWAP alert messages."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from twap_detector.types import TwapDirection, TwapSignal

COIN_PATTERN = re.compile(r"(?:coin|symbol|asset|pair)\s*[:=\-]?\s*\$?([A-Z0-9]{2,15})", re.I)
DIRECTION_PATTERN = re.compile(r"\b(long|short|buy|sell|bid|ask)\b", re.I)
SIZE_PATTERN = re.compile(
    r"(?:size|amount|notional|value|twap)\s*[:=\-]?\s*\$?([0-9][0-9,]*(?:\.[0-9]+)?)([kmb])?",
    re.I,
)
DURATION_PATTERN = re.compile(
    r"(?:duration|time|for|over)\s*[:=\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*(m|min|mins|minute|minutes|h|hr|hour|hours)?",
    re.I,
)
TICKER_PATTERN = re.compile(r"\$([A-Z0-9]{2,15})\b")


def parse_twap_message(
    text: str,
    *,
    received_at: datetime | None = None,
    message_id: int | None = None,
    source: str = "telegram",
) -> TwapSignal | None:
    """Parse a Telegram message into a TWAP signal when possible."""
    normalized_text = text.strip()
    if not normalized_text or "twap" not in normalized_text.lower():
        return None

    coin = _parse_coin(normalized_text)
    if coin is None:
        return None

    return TwapSignal(
        coin=coin,
        direction=_parse_direction(normalized_text),
        size=_parse_size(normalized_text),
        duration_minutes=_parse_duration_minutes(normalized_text),
        received_at=received_at or datetime.now(UTC),
        raw_text=normalized_text,
        source=source,
        message_id=message_id,
    )


def _parse_coin(text: str) -> str | None:
    """Extract a coin symbol from common alert formats."""
    match = COIN_PATTERN.search(text)
    if match:
        return _clean_coin(match.group(1))

    ticker_match = TICKER_PATTERN.search(text)
    if ticker_match:
        return _clean_coin(ticker_match.group(1))

    words = re.findall(r"\b[A-Z0-9]{2,15}\b", text)
    ignored = {"TWAP", "LONG", "SHORT", "BUY", "SELL", "USD", "USDC", "USDT"}
    for word in words:
        if word.upper() not in ignored:
            return _clean_coin(word)
    return None


def _parse_direction(text: str) -> TwapDirection:
    """Extract and normalize TWAP direction."""
    match = DIRECTION_PATTERN.search(text)
    if match is None:
        return TwapDirection.UNKNOWN

    value = match.group(1).upper()
    if value in {"LONG", "BUY", "BID"}:
        return TwapDirection.LONG
    if value in {"SHORT", "SELL", "ASK"}:
        return TwapDirection.SHORT
    return TwapDirection.UNKNOWN


def _parse_size(text: str) -> float | None:
    """Extract TWAP size and expand k/m/b suffixes."""
    match = SIZE_PATTERN.search(text)
    if match is None:
        return None
    value = float(match.group(1).replace(",", ""))
    suffix = (match.group(2) or "").lower()
    multiplier = {"": 1.0, "k": 1_000.0, "m": 1_000_000.0, "b": 1_000_000_000.0}[suffix]
    return value * multiplier


def _parse_duration_minutes(text: str) -> float | None:
    """Extract TWAP duration in minutes."""
    match = DURATION_PATTERN.search(text)
    if match is None:
        return None
    value = float(match.group(1))
    unit = (match.group(2) or "m").lower()
    if unit in {"h", "hr", "hour", "hours"}:
        return value * 60.0
    return value


def _clean_coin(value: str) -> str:
    """Normalize parsed coin symbols for downstream modules."""
    return value.upper().replace("-PERP", "").replace("/USDC", "").replace("USDC", "")
