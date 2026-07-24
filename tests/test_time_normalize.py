from src.time_normalize import (
    is_valid_iso_datetime,
    normalize_datetime,
    parse_day_time_range,
    parse_time_range,
)


def test_normalize_datetime_with_minutes():
    assert normalize_datetime("5月12日14:28", 2008) == "2008-05-12T14:28:00"


def test_parse_cross_day_time_range():
    start, end, _ = parse_time_range("5月12日 15:00 - 13日 06:00", 2026)
    assert start == "2026-05-12T15:00:00"
    assert end == "2026-05-13T06:00:00"


def test_parse_day_time_range_for_daily_report():
    start, end = parse_day_time_range("8 日6 时至9 日6 时", 2025, 7)
    assert start == "2025-07-08T06:00:00"
    assert end == "2025-07-09T06:00:00"


def test_is_valid_iso_datetime():
    assert is_valid_iso_datetime("2025-07-08T06:00:00")
    assert not is_valid_iso_datetime("not-a-date")
