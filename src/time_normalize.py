"""时间表达归一化模块。"""

import re
from datetime import datetime
from typing import Optional


def extract_report_year(text: str) -> int:
    match = re.search(r"报告日期[：:]\s*(\d{4})年", text)
    if match:
        return int(match.group(1))
    match = re.search(r"(\d{4})年\d{1,2}月", text)
    if match:
        return int(match.group(1))
    return datetime.now().year


def normalize_chinese_date(text: str, default_year: int) -> Optional[str]:
    """将中文日期转为 YYYY-MM-DD。"""
    match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", text)
    if match:
        y, m, d = map(int, match.groups())
        return f"{y:04d}-{m:02d}-{d:02d}"

    match = re.search(r"(\d{1,2})月(\d{1,2})日", text)
    if match:
        m, d = map(int, match.groups())
        return f"{default_year:04d}-{m:02d}-{d:02d}"
    return None


def normalize_datetime(text: str, default_year: int) -> Optional[str]:
    """将中文日期时间转为 ISO 8601。"""
    match = re.search(
        r"(\d{4})年(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：](\d{2})",
        text,
    )
    if match:
        y, m, d, h, mi = map(int, match.groups())
        return f"{y:04d}-{m:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    match = re.search(r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：](\d{2})", text)
    if match:
        m, d, h, mi = map(int, match.groups())
        return f"{default_year:04d}-{m:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    match = re.search(r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})点(\d{1,2})分", text)
    if match:
        m, d, h, mi = map(int, match.groups())
        return f"{default_year:04d}-{m:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    match = re.search(r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})时", text)
    if match:
        m, d, h = map(int, match.groups())
        return f"{default_year:04d}-{m:02d}-{d:02d}T{h:02d}:00:00"

    match = re.search(r"(\d{1,2})月(\d{1,2})日(\d{1,2})[:：](\d{2})", text)
    if match:
        m, d, h, mi = map(int, match.groups())
        return f"{default_year:04d}-{m:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日(\d{1,2})时(\d{1,2})分", text)
    if match:
        y, m, d, h, mi = map(int, match.groups())
        return f"{y:04d}-{m:02d}-{d:02d}T{h:02d}:{mi:02d}:00"

    date_only = normalize_chinese_date(text, default_year)
    if date_only:
        return f"{date_only}T00:00:00"
    return None


def _clamp_hour(h: int, mi: int) -> tuple[int, int, int]:
    """将 24:00 归一为次日 00:00 的 day offset。"""
    if h == 24 and mi == 0:
        return 0, 0, 1
    return h, mi, 0


def parse_time_range(text: str, default_year: int) -> tuple[Optional[str], Optional[str], str]:
    """解析时间段，返回 (start, end, 原文描述)。"""
    original = text.strip()
    start = end = None

    full_range = re.search(
        r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：](\d{2})\s*-\s*(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：](\d{2})",
        text,
    )
    if full_range:
        m1, d1, h1, mi1, m2, d2, h2, mi2 = map(int, full_range.groups())
        h1, mi1, day_off1 = _clamp_hour(h1, mi1)
        h2, mi2, day_off2 = _clamp_hour(h2, mi2)
        from datetime import timedelta
        start_dt = datetime(default_year, m1, d1, h1, mi1) + timedelta(days=day_off1)
        end_dt = datetime(default_year, m2, d2, h2, mi2) + timedelta(days=day_off2)
        return start_dt.isoformat(timespec="seconds"), end_dt.isoformat(timespec="seconds"), original

    date_only = re.search(
        r"(\d{1,2})月(\d{1,2})日\s*-\s*(\d{1,2})月(\d{1,2})日",
        text,
    )
    if date_only:
        m1, d1, m2, d2 = map(int, date_only.groups())
        start = f"{default_year:04d}-{m1:02d}-{d1:02d}T00:00:00"
        end = f"{default_year:04d}-{m2:02d}-{d2:02d}T23:59:00"
        return start, end, original

    cross_day = re.search(
        r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：](\d{2})\s*-\s*(?:(\d{1,2})月)?(\d{1,2})日\s*(\d{1,2})[:：](\d{2})",
        text,
    )
    if cross_day:
        m1, d1, h1, mi1, m2, d2, h2, mi2 = cross_day.groups()
        m1, d1, h1, mi1 = int(m1), int(d1), int(h1), int(mi1)
        m2 = int(m2) if m2 else m1
        d2, h2, mi2 = int(d2), int(h2), int(mi2)
        h1, mi1, day_off1 = _clamp_hour(h1, mi1)
        h2, mi2, day_off2 = _clamp_hour(h2, mi2)
        from datetime import timedelta
        start_dt = datetime(default_year, m1, d1, h1, mi1) + timedelta(days=day_off1)
        end_dt = datetime(default_year, m2, d2, h2, mi2) + timedelta(days=day_off2)
        return start_dt.isoformat(timespec="seconds"), end_dt.isoformat(timespec="seconds"), original

    same_day = re.search(
        r"(\d{1,2})月(\d{1,2})日\s*(\d{1,2})[:：](\d{2})\s*-\s*(\d{1,2})[:：](\d{2})",
        text,
    )
    if same_day:
        m, d, h1, mi1, h2, mi2 = map(int, same_day.groups())
        start = f"{default_year:04d}-{m:02d}-{d:02d}T{h1:02d}:{mi1:02d}:00"
        end = f"{default_year:04d}-{m:02d}-{d:02d}T{h2:02d}:{mi2:02d}:00"
        return start, end, original

    return start, end, original


def parse_day_time_range(
    text: str,
    year: int,
    month: int,
) -> tuple[Optional[str], Optional[str]]:
    """解析「8 日6 时至9 日6 时」类日报时间范围。"""
    match = re.search(
        r"(\d{1,2})\s*日\s*(\d{1,2})\s*时\s*至\s*(\d{1,2})\s*日\s*(\d{1,2})\s*时",
        text,
    )
    if not match:
        return None, None
    sd, sh, ed, eh = map(int, match.groups())
    start = normalize_datetime(f"{month}月{sd}日{sh}时", year)
    end = normalize_datetime(f"{month}月{ed}日{eh}时", year)
    return start, end


def is_valid_iso_datetime(value: Optional[str]) -> bool:
    if value is None:
        return True
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False
