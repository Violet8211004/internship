"""工作日志 rules 模式抽取。"""

import re
from typing import Any, Optional

from .text_preprocess import preprocess_text
from .split_work_log import split_work_log_body, split_work_log_phases
from .time_normalize import extract_report_year, normalize_chinese_date, normalize_datetime

CN_NUMS = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

ENTRY_MARKER = re.compile(r"^▌\s*(.+)$")
DAILY_SUMMARY = re.compile(r"^【(.+?日终小结)】$")
TITLE_LINE = re.compile(r"^【(.+)】$")
TABLE_ROW = re.compile(r"^(.+?)\s*\|\s*(.+)$")
LESSON_ITEM = re.compile(r"^(\d+)\.\s*(.+)$")
SEPARATOR = "────────────────"


def extract_work_log(text: str) -> dict[str, Any]:
    text = preprocess_text(text)
    year = _extract_log_year(text)
    preface, phases_text, appendix = split_work_log_body(text)

    return {
        "document_type": "work_log",
        "log_meta": _extract_log_meta(preface, appendix, year),
        "disaster_summary": _extract_disaster_summary(preface, year),
        "phases": _extract_phases(phases_text, year),
        "appendix": _extract_appendix(appendix, year),
    }


def _extract_log_year(text: str) -> int:
    m = re.search(r"日志期间[：:]\s*(\d{4})年", text)
    if m:
        return int(m.group(1))
    return extract_report_year(text)


def _search(pattern: str, text: str) -> Optional[str]:
    m = re.search(pattern, text)
    return m.group(1).strip() if m else None


def _clean(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    cleaned = re.sub(r"\s+", " ", text.strip())
    return cleaned or None


def _extract_log_meta(preface: str, appendix: str, year: int) -> dict[str, Any]:
    lines = [ln.strip() for ln in preface.splitlines() if ln.strip()]
    lines = [ln for ln in lines if not ln.startswith("─") and ln != "灾情关键数据"]

    organization = lines[0] if lines else None
    log_title = lines[1] if len(lines) > 1 else None

    period_raw = _search(r"日志期间[：:]\s*(.+)", preface) or ""
    period_start = normalize_chinese_date(
        _search(r"(\d{4}年\d{1,2}月\d{1,2}日)", period_raw) or period_raw.split("—")[0].strip(),
        year,
    )
    period_end = None
    end_part = period_raw.split("—")[-1].strip() if "—" in period_raw else ""
    end_part = re.sub(r"（.+）", "", end_part).strip()
    if end_part:
        period_end = normalize_chinese_date(end_part, year)

    recording_block = _search(r"记录单位[：:]\s*(.+)", preface) or ""
    recording_unit = recording_block.split("值班指挥长")[0].strip() if recording_block else None
    duty_officer = _search(r"值班指挥长[：:]\s*([^\n]+?)(?:\s*日志编号|$)", preface)
    if duty_officer:
        duty_officer = duty_officer.split("日志编号")[0].strip()

    log_id = _search(r"日志编号[：:]\s*(\S+)", preface)
    security_level = _search(r"密级[：:]\s*(\S+)", preface)
    recorder = _search(r"记录人[：:]\s*(.+)", appendix)
    archive_date = normalize_chinese_date(
        _search(r"归档日期[：:]\s*(\d{4}年\d{1,2}月\d{1,2}日)", appendix) or "", year
    )

    return {
        "organization": _clean(organization),
        "log_title": _clean(log_title),
        "log_period": _clean(period_raw),
        "log_period_start": period_start,
        "log_period_end": period_end,
        "recording_unit": _clean(recording_unit),
        "duty_officer": _clean(duty_officer),
        "log_id": _clean(log_id),
        "security_level": _clean(security_level),
        "recorder": _clean(recorder),
        "archive_date": archive_date,
    }


def _extract_disaster_summary(preface: str, year: int) -> dict[str, Any]:
    summary_text = ""
    if "日志前置说明" in preface:
        block = preface.split("日志前置说明", 1)[-1]
        block = re.sub(r"^[：:]\s*灾情概况\s*", "", block)
        summary_text = block.split("灾情关键数据")[0].strip()
        summary_text = re.sub(r"^灾情概况\s*", "", summary_text).strip()

    stats_block = ""
    if "灾情关键数据" in preface:
        stats_block = preface.split("灾情关键数据", 1)[-1]

    combined = preface + summary_text
    return {
        "disaster_name": _infer_disaster_name(combined),
        "disaster_type": _infer_disaster_type(combined),
        "summary": _clean(summary_text),
        "key_statistics": _parse_table_rows(stats_block),
    }


def _infer_disaster_type(text: str) -> Optional[str]:
    if "地震" in text:
        return "地震"
    if "台风" in text:
        return "台风"
    if "暴雨" in text or "洪涝" in text:
        return "暴雨洪涝"
    if "冰灾" in text or "覆冰" in text or "冰冻" in text or "雨雪冰冻" in text:
        return "冰灾"
    if "泥石流" in text:
        return "泥石流"
    return None


def _infer_disaster_name(text: str) -> Optional[str]:
    if "汶川" in text and "地震" in text:
        return "汶川8.0级特大地震"
    m = re.search(r"抗击(.+?)·", text)
    if m:
        return _clean(m.group(1))
    m = re.search(r"台风[“\"]?([^”\"\s]+)[”\"]?", text)
    if m:
        return f"台风{m.group(1)}"
    m = re.search(r"(\d+[·\.]\d+).{0,20}(特大暴雨|洪涝)", text)
    if m:
        return f"{m.group(1)}{m.group(2)}"
    if "冰灾" in text or "覆冰" in text:
        return "低温雨雪冰冻灾害"
    return None


def _parse_table_rows(block: str) -> list[dict[str, Optional[str]]]:
    rows: list[dict[str, Optional[str]]] = []
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("─"):
            continue
        m = TABLE_ROW.match(line)
        if not m:
            continue
        indicator, value = m.group(1).strip(), m.group(2).strip()
        if indicator in {"受损核心指标", "关键数据", "数据", "数值"}:
            continue
        rows.append({"indicator": _clean(indicator), "value": _clean(value)})
    return rows


def _extract_phases(phases_text: str, year: int) -> list[dict[str, Any]]:
    phases: list[dict[str, Any]] = []
    for marker, title, content in split_work_log_phases(phases_text):
        phase_index = CN_NUMS.get(marker, len(phases) + 1)
        time_range, context_note = _parse_phase_header(content)
        entries = _parse_phase_entries(content, year)
        phases.append(
            {
                "phase_index": phase_index,
                "phase_name": _clean(title),
                "time_range": time_range,
                "context_note": context_note,
                "entries": entries,
            }
        )
    return phases


def _parse_phase_header(content: str) -> tuple[Optional[str], Optional[str]]:
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    if not lines:
        return None, None
    first = lines[0]
    if first.startswith("（") and "）" in first:
        m = re.match(r"^（(.+?)）(.+)?$", first)
        if m:
            return _clean(m.group(1)), _clean(m.group(2))
    if first.startswith("(") and ")" in first:
        m = re.match(r"^\((.+?)\)(.+)?$", first)
        if m:
            return _clean(m.group(1)), _clean(m.group(2))
    return None, _clean(first) if not first.startswith("▌") else None


def _parse_phase_entries(content: str, year: int) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    blocks = _split_entry_blocks(content)
    entry_index = 0

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue

        is_daily = bool(DAILY_SUMMARY.match(lines[0]))
        if is_daily:
            m = DAILY_SUMMARY.match(lines[0])
            entry_index += 1
            entries.append(
                {
                    "entry_index": entry_index,
                    "timestamp_text": _clean(m.group(1) if m else lines[0]),
                    "timestamp": normalize_datetime(lines[0], year),
                    "title": "日终小结",
                    "personnel_deployed": None,
                    "equipment_deployed": None,
                    "content": _clean("".join(lines[1:])),
                    "is_daily_summary": True,
                }
            )
            continue

        timestamp_text = None
        title = None
        personnel = None
        equipment = None
        body_lines: list[str] = []
        idx = 0

        entry_match = ENTRY_MARKER.match(lines[0])
        if entry_match:
            timestamp_text = _clean(entry_match.group(1))
            idx = 1

        if idx < len(lines):
            tm = TITLE_LINE.match(lines[idx])
            if tm and "日终小结" not in tm.group(1):
                title = _clean(tm.group(1))
                idx += 1

        while idx < len(lines):
            line = lines[idx]
            if line.startswith("出动人员"):
                personnel = _clean(line.split("：", 1)[-1].split(":", 1)[-1])
            elif line.startswith("投入装备"):
                equipment = _clean(line.split("：", 1)[-1].split(":", 1)[-1])
            elif not line.startswith("─"):
                body_lines.append(line)
            idx += 1

        entry_index += 1
        entries.append(
            {
                "entry_index": entry_index,
                "timestamp_text": timestamp_text,
                "timestamp": normalize_datetime(timestamp_text or "", year),
                "title": title,
                "personnel_deployed": personnel,
                "equipment_deployed": equipment,
                "content": _clean("".join(body_lines)),
                "is_daily_summary": False,
            }
        )
    return entries


def _split_entry_blocks(content: str) -> list[str]:
    lines = content.splitlines()
    blocks: list[str] = []
    current: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("（") and not current and not stripped.startswith("▌"):
            continue
        if stripped.startswith("(") and not current and not stripped.startswith("▌"):
            continue
        if ENTRY_MARKER.match(stripped) or DAILY_SUMMARY.match(stripped):
            if current:
                blocks.append("\n".join(current))
            current = [stripped]
        elif stripped.startswith(SEPARATOR[:4]):
            if current:
                blocks.append("\n".join(current))
                current = []
        else:
            current.append(stripped)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _extract_appendix(appendix: str, year: int) -> dict[str, Any]:
    if not appendix:
        return {"statistics_summary": [], "lessons_learned": []}

    stats_block = appendix
    lessons_block = ""
    if "经验教训记录" in appendix:
        stats_block, lessons_block = appendix.split("经验教训记录", 1)

    lessons: list[dict[str, Any]] = []
    for line in lessons_block.splitlines():
        line = line.strip()
        m = LESSON_ITEM.match(line)
        if not m:
            continue
        body = m.group(2).strip()
        issue, suggestion = body, None
        if "——" in body:
            issue, suggestion = [p.strip() for p in body.split("——", 1)]
        elif "建议" in body:
            parts = re.split(r"建议[：:]", body, maxsplit=1)
            issue = parts[0].strip()
            suggestion = parts[1].strip() if len(parts) > 1 else None
        lessons.append(
            {
                "serial_number": int(m.group(1)),
                "issue": _clean(issue),
                "suggestion": _clean(suggestion),
            }
        )

    return {
        "statistics_summary": _parse_table_rows(stats_block),
        "lessons_learned": lessons,
    }
