"""Автоматические данные книги и работа со временем без окон."""

from datetime import datetime, timezone
from collections.abc import Callable
from uuid import UUID, uuid4
import re
from PySide6.QtCore import QDateTime, QTimeZone


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_seconds(moment: datetime) -> datetime:
    if moment.utcoffset() is None:
        raise ValueError("Дата добавления: требуется определённый часовой пояс")
    return moment.astimezone(timezone.utc).replace(microsecond=0)


def new_metadata(now: Callable[[], datetime] = _utc_now,
                 uuid_factory: Callable[[], UUID] = uuid4) -> tuple[str, datetime]:
    """Получить новый ID и UTC-время; источники подменяются в тестах."""
    moment = _utc_seconds(now())
    return str(uuid_factory()), moment


def parse_uuid(value: str) -> UUID:
    """Проверить стандартную запись без исправления исходной строки."""
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}", value
    ):
        raise ValueError("Идентификатор: требуется стандартная запись UUID")
    return UUID(value)


def format_utc(moment: datetime) -> str:
    return _utc_seconds(moment).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_utc(value: str) -> datetime:
    """Строгий формат резервной копии; смещения/пробелы/доли секунд запрещены."""
    message = "Дата добавления: требуется корректная дата UTC в формате YYYY-MM-DDTHH:mm:ssZ"
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
    ):
        raise ValueError(message)
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError(message) from None


def display_added_at(moment: datetime, zone: QTimeZone | None = None) -> str:
    """Отобразить момент по правилам системного пояса для даты записи."""
    if zone is None:
        zone = QTimeZone.systemTimeZone()
    utc = QDateTime.fromSecsSinceEpoch(int(_utc_seconds(moment).timestamp()), QTimeZone.utc())
    return utc.toTimeZone(zone).toString("dd.MM.yyyy HH:mm")
