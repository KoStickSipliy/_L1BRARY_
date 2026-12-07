"""UUID и даты: разделы 2 и 6 ТЗ."""

from datetime import datetime, timedelta, timezone, tzinfo
from uuid import UUID
import pytest
from PySide6.QtCore import QTimeZone

import mylibrary.metadata as metadata


def test_generated_metadata_uses_injected_sources(fixed_now, fixed_uuid):
    identifier, added_at = metadata.new_metadata(now=fixed_now, uuid_factory=fixed_uuid)
    assert identifier == "12345678-1234-4234-8234-123456789abc"
    assert added_at == datetime(2026, 10, 7, 12, 30, 45, tzinfo=timezone.utc)
    assert added_at.microsecond == 0


class NoOffset(tzinfo):
    def utcoffset(self, value):
        return None


@pytest.mark.parametrize("zone", [None, NoOffset()])
def test_metadata_rejects_clock_without_timezone(zone):
    with pytest.raises(ValueError, match="часовой пояс"):
        metadata.new_metadata(now=lambda: datetime(2026, 10, 7, tzinfo=zone))


def test_offset_clock_is_converted_to_utc(fixed_uuid):
    _, moment = metadata.new_metadata(now=lambda: datetime(2026, 10, 7, 15, 30, 45, 999999,
        tzinfo=timezone(timedelta(hours=3))), uuid_factory=fixed_uuid)
    assert moment == datetime(2026, 10, 7, 12, 30, 45, tzinfo=timezone.utc)


def test_real_sources_generate_unique_ids_and_current_seconds():
    before = datetime.now(timezone.utc).replace(microsecond=0)
    first_id, first_time = metadata.new_metadata()
    second_id, second_time = metadata.new_metadata()
    after = datetime.now(timezone.utc)
    assert first_id != second_id
    assert UUID(first_id).version == UUID(second_id).version == 4
    assert before <= first_time <= second_time <= after
    assert first_time.microsecond == second_time.microsecond == 0


@pytest.mark.parametrize("value", ["12345678-1234-4234-8234-123456789abc",
    "12345678-1234-4234-8234-123456789ABC", "00000000-0000-0000-0000-000000000000",
    "12345678-1234-1234-8234-123456789abc"])
def test_standard_uuid_representation(value):
    assert metadata.parse_uuid(value) == UUID(value)


@pytest.mark.parametrize("value", [None, 5, "12345678123442348234123456789abc",
    "{12345678-1234-4234-8234-123456789abc}", "urn:uuid:12345678-1234-4234-8234-123456789abc",
    " 12345678-1234-4234-8234-123456789abc", "12345678-1234-4234-8234-123456789abc\n",
    "12345678-1234-4234-8234-123456789abg", "１２345678-1234-4234-8234-123456789abc"])
def test_nonstandard_uuid_not_silently_corrected(value):
    with pytest.raises(ValueError, match="UUID"):
        metadata.parse_uuid(value)


@pytest.mark.parametrize("moment,expected", [
    (datetime(2026, 10, 7, 12, 30, 45, 999999, tzinfo=timezone.utc), "2026-10-07T12:30:45Z"),
    (datetime(2026, 10, 7, 15, 30, 45, tzinfo=timezone(timedelta(hours=3))), "2026-10-07T12:30:45Z"),
    (datetime(1, 1, 1, tzinfo=timezone.utc), "0001-01-01T00:00:00Z"),
])
def test_utc_serialization_exact_seconds(moment, expected):
    assert metadata.format_utc(moment) == expected
    assert len(metadata.format_utc(moment)) == 20


def test_utc_serialization_rejects_undefined_timezone():
    with pytest.raises(ValueError, match="часовой пояс"):
        metadata.format_utc(datetime(2026, 1, 1))


@pytest.mark.parametrize("value", ["2026-10-07T12:30:45Z", "0001-01-01T00:00:00Z", "2024-02-29T23:59:59Z"])
def test_parse_utc_preserves_exact_representation(value):
    moment = metadata.parse_utc(value)
    assert moment.tzinfo is timezone.utc
    assert metadata.format_utc(moment) == value


@pytest.mark.parametrize("value", [None, 5, "2026-1-07T12:30:45Z", "2026-10-07 12:30:45Z",
    "2026-10-07T12:30:45+00:00", "2026-10-07T12:30:45.000Z", "2026-10-07T12:30:45z",
    "2026-10-07T12:30Z", " 2026-10-07T12:30:45Z", "2026-10-07T12:30:45Z\n",
    "２０２６-10-07T12:30:45Z", "2026-02-30T00:00:00Z", "2026-02-29T00:00:00Z",
    "0000-01-01T00:00:00Z", "2026-01-01T24:00:00Z", "2026-01-01T00:00:60Z"])
def test_parse_utc_rejects_format_or_calendar_errors(value):
    with pytest.raises(ValueError, match="UTC"):
        metadata.parse_utc(value)


def test_seconds_are_preserved_for_later_sorting():
    first = metadata.parse_utc("2026-10-07T12:30:45Z")
    second = metadata.parse_utc("2026-10-07T12:30:46Z")
    assert first < second
    assert (second - first).total_seconds() == 1


def test_display_utc_plus_three():
    moment = metadata.parse_utc("2026-10-07T12:30:45Z")
    assert metadata.display_added_at(moment, QTimeZone(3 * 3600)) == "07.10.2026 15:30"
    assert moment.second == 45


@pytest.mark.parametrize("value,expected", [
    ("2010-07-01T12:00:00Z", "01.07.2010 14:00"),
    ("2026-01-01T12:00:00Z", "01.01.2026 13:00"),
    ("2026-03-29T00:30:00Z", "29.03.2026 01:30"),
    ("2026-03-29T01:30:00Z", "29.03.2026 03:30"),
    ("2026-10-25T00:30:00Z", "25.10.2026 02:30"),
    ("2026-10-25T01:30:00Z", "25.10.2026 02:30"),
])
def test_display_uses_rules_for_record_date(value, expected):
    zone = QTimeZone(b"Europe/Berlin")
    assert zone.isValid()
    assert metadata.display_added_at(metadata.parse_utc(value), zone) == expected


def test_display_obtains_system_timezone(monkeypatch):
    monkeypatch.setattr(QTimeZone, "systemTimeZone", lambda: QTimeZone(-5 * 3600))
    assert metadata.display_added_at(metadata.parse_utc("2026-10-07T02:30:45Z")) == "06.10.2026 21:30"
