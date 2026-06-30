"""Налаштування та фабрика логерів.

Конфігурує формат, рівень та вихід (консоль/файл)
для всього додатку.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

_CONFIGURED = False


def setup_logging(level: str = "INFO", log_file: Path | None = None) -> None:
    """Ініціалізує глобальну конфігурацію логування.

    Args:
        level: Рівень логування (DEBUG, INFO, WARNING, ERROR).
        log_file: Шлях до файлу логів. Якщо ``None`` — лише консоль.
    """
    global _CONFIGURED
    if _CONFIGURED:
        return

    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Повертає іменований логер для модуля.

    Args:
        name: Ім'я модуля (наприклад, ``websocket.client``).

    Returns:
        Налаштований екземпляр логера.
    """
    return logging.getLogger(name)
