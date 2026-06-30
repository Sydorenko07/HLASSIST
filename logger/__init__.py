"""Модуль логування.

Централізоване налаштування логів для всіх модулів системи
з підтримкою рівнів, форматування та запису у файл.
"""

from logger.setup import get_logger, setup_logging

__all__ = ["get_logger", "setup_logging"]
