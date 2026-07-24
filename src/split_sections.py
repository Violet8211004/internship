"""报告章节切分模块。"""

import re
from typing import Optional

SECTION_MARKERS = [
    ("一、", "disaster_overview"),
    ("二、", "disaster_development_process"),
    ("三、", "grid_impact"),
    ("四、", "disaster_disposal_overview"),
    ("五、", "disaster_disposal_details"),
    ("六、", "shortcomings_and_suggestions"),
    ("七、", "meteorological_warning_info"),
]

REPAIR_SECTION_TITLES = [
    ("灾情概述", "disaster_overview"),
    ("灾情发展过程", "disaster_development_process"),
    ("灾情对电网的影响", "grid_impact"),
    ("灾情处置概况", "disaster_disposal_overview"),
    ("灾情处置详细情况", "disaster_disposal_details"),
    ("不足与建议", "shortcomings_and_suggestions"),
    ("气象局及防指预警信息情况", "meteorological_warning_info"),
    ("气象及应急管理部门预警信息情况", "meteorological_warning_info"),
]


def split_sections(text: str) -> dict[str, str]:
    """按章节标题切分抢修报告正文。"""
    numbered = list(re.finditer(r"(?m)^(一、|二、|三、|四、|五、|六、|七、)", text))
    if numbered:
        return _split_by_matches(text, numbered, use_marker_key=True)

    title_pattern = "|".join(re.escape(title) for title, _ in REPAIR_SECTION_TITLES)
    titled = list(re.finditer(rf"(?m)^({title_pattern})\s*$", text))
    if not titled:
        spans = _find_repair_section_spans(text, title_pattern)
        if spans:
            return _split_by_spans(text, spans)
    if titled:
        return _split_by_matches(text, titled, use_marker_key=False)

    return {}


def _find_repair_section_spans(text: str, title_pattern: str) -> list[tuple[str, int, int]]:
    spans: list[tuple[str, int, int]] = []
    for match in re.finditer(
        rf"({title_pattern})(?=\d{{4}}年|\n|本次|灾害期间|以下为)",
        text,
    ):
        title = match.group(1)
        if title:
            spans.append((title, match.start(), match.end()))
    return spans


def _split_by_spans(text: str, spans: list[tuple[str, int, int]]) -> dict[str, str]:
    sections: dict[str, str] = {}
    for i, (title, _start, end) in enumerate(spans):
        next_start = spans[i + 1][1] if i + 1 < len(spans) else len(text)
        content = text[end:next_start].strip()
        key = _title_to_key(title)
        if key:
            sections[key] = content
        sections[title] = content
    return sections

def _split_by_matches(
    text: str,
    matches: list[re.Match[str]],
    *,
    use_marker_key: bool,
) -> dict[str, str]:
    sections: dict[str, str] = {}
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        marker = match.group(1)
        title_line = content.split("\n", 1)[0] if content else ""
        title = f"{marker}{title_line}" if use_marker_key else marker
        key = _marker_to_key(marker) if use_marker_key else _title_to_key(marker)
        if key:
            sections[key] = content
        sections[title] = content
    return sections


def _title_to_key(title: str) -> Optional[str]:
    for name, key in REPAIR_SECTION_TITLES:
        if name == title:
            return key
    return None


def _marker_to_key(marker: str) -> Optional[str]:
    for m, key in SECTION_MARKERS:
        if m == marker:
            return key
    return None


def extract_header(text: str) -> str:
    """提取章节一之前的报告头部元信息区域。"""
    match = re.search(r"(?m)^一、", text)
    if not match:
        match = re.search(r"(?m)^(灾情概述|一、灾情概述)\s*$", text)
    if not match:
        match = re.search(r"灾情概述(?=\d{4}年)", text)
    if match:
        return text[: match.start()].strip()
    return text.strip()
