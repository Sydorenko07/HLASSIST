"""Telethon client for receiving TWAP alerts from Telegram."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from config.settings import Settings, settings
from logger.setup import get_logger
from twap_detector.parser import parse_twap_message
from twap_detector.types import TwapSignal

logger = get_logger(__name__)
TwapCallback = Callable[[TwapSignal], Awaitable[None] | None]


class TwapTelethonClient:
    """Async Telethon client that monitors a Telegram channel for TWAP alerts."""

    def __init__(
        self,
        config: Settings = settings,
        *,
        on_signal: TwapCallback | None = None,
    ) -> None:
        """Create a TWAP Telegram client from application settings."""
        self._settings = config
        self._on_signal = on_signal
        self._client: Any | None = None
        self._running = False

    @property
    def is_configured(self) -> bool:
        """Return whether Telegram credentials and channel are configured."""
        return bool(
            self._settings.telegram_api_id
            and self._settings.telegram_api_hash
            and self._settings.telegram_twap_channel
        )

    async def start(self) -> None:
        """Connect to Telegram and register the TWAP message handler."""
        if not self.is_configured:
            raise RuntimeError("Telethon TWAP client is not configured")

        TelegramClient, events = self._load_telethon()
        session_path = Path(self._settings.telegram_twap_session)
        session_path.parent.mkdir(parents=True, exist_ok=True)

        self._client = TelegramClient(
            str(session_path),
            self._settings.telegram_api_id,
            self._settings.telegram_api_hash,
        )
        await self._client.start()
        self._client.add_event_handler(
            self._handle_new_message,
            events.NewMessage(chats=self._settings.telegram_twap_channel),
        )
        self._running = True
        logger.info("Telethon TWAP client started for %s", self._settings.telegram_twap_channel)

    async def stop(self) -> None:
        """Disconnect the Telethon client if it is running."""
        self._running = False
        if self._client is not None:
            await self._client.disconnect()
            self._client = None
            logger.info("Telethon TWAP client stopped")

    async def run_forever(self) -> None:
        """Start the client and block until it is disconnected."""
        await self.start()
        assert self._client is not None
        try:
            await self._client.run_until_disconnected()
        finally:
            self._running = False

    async def parse_text(
        self,
        text: str,
        *,
        message_id: int | None = None,
        received_at: datetime | None = None,
    ) -> TwapSignal | None:
        """Parse raw Telegram text and dispatch it when it contains a TWAP signal."""
        signal = parse_twap_message(
            text,
            received_at=received_at or datetime.now(UTC),
            message_id=message_id,
            source="telegram",
        )
        if signal is not None and self._on_signal is not None:
            await self._dispatch(self._on_signal, signal)
        return signal

    async def _handle_new_message(self, event: Any) -> None:
        """Handle a Telethon NewMessage event and parse TWAP content."""
        text = getattr(event, "raw_text", "") or ""
        message_id = getattr(getattr(event, "message", None), "id", None)
        signal = await self.parse_text(text, message_id=message_id)
        if signal is not None:
            logger.info(
                "TWAP %s %s size=%s duration=%s",
                signal.coin,
                signal.direction,
                signal.size,
                signal.duration_minutes,
            )

    @staticmethod
    async def _dispatch(callback: TwapCallback, signal: TwapSignal) -> None:
        """Call a synchronous or asynchronous TWAP callback."""
        result = callback(signal)
        if result is not None:
            await result

    @staticmethod
    def _load_telethon() -> tuple[Any, Any]:
        """Import Telethon lazily so parser tests work without Telegram dependencies."""
        try:
            from telethon import TelegramClient, events
        except ImportError as exc:
            raise RuntimeError("telethon is required to run the TWAP Telegram client") from exc
        return TelegramClient, events


async def run_twap_listener(callback: TwapCallback | None = None) -> None:
    """Convenience entry point for running the configured TWAP listener."""
    client = TwapTelethonClient(on_signal=callback)
    await client.run_forever()
