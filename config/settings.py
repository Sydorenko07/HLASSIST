"""Налаштування додатку з змінних оточення.

Завантажує конфігурацію з `.env` та надає типізований доступ
до параметрів WebSocket, Telegram, БД та AI-модуля.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True, slots=True)
class Settings:
    """Контейнер налаштувань торгового асистента."""

    hyperliquid_ws_url: str = "wss://api.hyperliquid.xyz/ws"
    hyperliquid_rest_url: str = "https://api.hyperliquid.xyz"
    hyperliquid_coins: tuple[str, ...] = ("BTC", "ETH")
    hyperliquid_liquidator_address: str = "0x2e3d94f0562703b25c83308a05046ddaf9a8dd14"

    ws_ping_interval: float = 20.0
    ws_ping_timeout: float = 20.0
    ws_reconnect_base_delay: float = 1.0
    ws_reconnect_max_delay: float = 60.0

    log_level: str = "INFO"
    log_file: Path = field(default_factory=lambda: PROJECT_ROOT / "logs" / "app.log")
    database_url: str = "sqlite+aiosqlite:///./data/trading_assistant.db"
    min_signals_for_training: int = 1000
    model_path: Path = field(
        default_factory=lambda: PROJECT_ROOT / "models" / "signal_predictor.pkl"
    )

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    telegram_api_id: int | None = None
    telegram_api_hash: str = ""
    telegram_twap_channel: str = ""
    telegram_twap_session: Path = field(
        default_factory=lambda: PROJECT_ROOT / "data" / "telethon_twap.session"
    )

    dashboard_host: str = "127.0.0.1"
    dashboard_port: int = 8080

    @classmethod
    def from_env(cls) -> Settings:
        """Створює налаштування з поточного оточення.

        Returns:
            Екземпляр ``Settings`` зі значеннями з env або дефолтами.
        """
        coins_raw = os.getenv("HYPERLIQUID_COINS", "BTC,ETH")
        coins = tuple(c.strip().upper() for c in coins_raw.split(",") if c.strip())

        log_file = Path(os.getenv("LOG_FILE", str(PROJECT_ROOT / "logs" / "app.log")))
        api_id_raw = os.getenv("TELEGRAM_API_ID", "")
        telegram_api_id = int(api_id_raw) if api_id_raw.strip() else None
        telegram_twap_session = Path(
            os.getenv("TELEGRAM_TWAP_SESSION", str(PROJECT_ROOT / "data" / "telethon_twap.session"))
        )
        model_path = Path(
            os.getenv("MODEL_PATH", str(PROJECT_ROOT / "models" / "signal_predictor.pkl"))
        )

        defaults = cls()
        return cls(
            hyperliquid_ws_url=os.getenv("HYPERLIQUID_WS_URL", defaults.hyperliquid_ws_url),
            hyperliquid_rest_url=os.getenv("HYPERLIQUID_REST_URL", defaults.hyperliquid_rest_url),
            hyperliquid_coins=coins or defaults.hyperliquid_coins,
            hyperliquid_liquidator_address=os.getenv(
                "HYPERLIQUID_LIQUIDATOR_ADDRESS",
                defaults.hyperliquid_liquidator_address,
            ),
            ws_ping_interval=float(os.getenv("WS_PING_INTERVAL", str(defaults.ws_ping_interval))),
            ws_ping_timeout=float(os.getenv("WS_PING_TIMEOUT", str(defaults.ws_ping_timeout))),
            ws_reconnect_base_delay=float(
                os.getenv("WS_RECONNECT_BASE_DELAY", str(defaults.ws_reconnect_base_delay))
            ),
            ws_reconnect_max_delay=float(
                os.getenv("WS_RECONNECT_MAX_DELAY", str(defaults.ws_reconnect_max_delay))
            ),
            log_level=os.getenv("LOG_LEVEL", defaults.log_level),
            log_file=log_file,
            database_url=os.getenv("DATABASE_URL", defaults.database_url),
            min_signals_for_training=int(
                os.getenv("MIN_SIGNALS_FOR_TRAINING", str(defaults.min_signals_for_training))
            ),
            model_path=model_path,
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", defaults.telegram_bot_token),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", defaults.telegram_chat_id),
            telegram_api_id=telegram_api_id,
            telegram_api_hash=os.getenv("TELEGRAM_API_HASH", defaults.telegram_api_hash),
            telegram_twap_channel=os.getenv(
                "TELEGRAM_TWAP_CHANNEL", defaults.telegram_twap_channel
            ),
            telegram_twap_session=telegram_twap_session,
            dashboard_host=os.getenv("DASHBOARD_HOST", defaults.dashboard_host),
            dashboard_port=int(os.getenv("DASHBOARD_PORT", str(defaults.dashboard_port))),
        )


settings = Settings.from_env()



