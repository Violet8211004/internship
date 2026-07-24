"""应急工作日报章节切分。"""

import re
from typing import Optional

DAILY_SECTION_MARKERS = [
    ("一、总体情况", "overview"),
    ("二、重要事项", "important_items"),
    ("三、安全生产情况", "safety_grid"),
    ("四、灾害性天气应急处置情况", "disaster_response"),
    ("五、预警发布及响应情况", "warning_response"),
    ("六、应急响应工作情况", "emergency_work"),
    ("七、水电厂（站）防汛情况", "hydropower_flood"),
]


def split_daily_report(text: str) -> dict[str, str]:
    appendix_idx = text.find("附件")
    body = text[:appendix_idx] if appendix_idx >= 0 else text
    pattern = r"(?m)^(一、总体情况|二、重要事项|三、安全生产情况|四、灾害性天气应急处置情况|五、预警发布及响应情况|六、应急响应工作情况|七、水电厂（站）防汛情况)"
    matches = list(re.finditer(pattern, body))
    sections: dict[str, str] = {}

    for i, match in enumerate(matches):
        marker = match.group(1)
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        content = body[start:end].strip()
        key = _marker_to_key(marker)
        if key:
            sections[key] = content
        sections[marker] = content
    return sections


def _marker_to_key(marker: str) -> Optional[str]:
    for m, key in DAILY_SECTION_MARKERS:
        if m == marker:
            return key
    return None


def extract_daily_header(text: str) -> str:
    match = re.search(r"(?m)^一、总体情况", text)
    if match:
        return text[: match.start()].strip()
    return text.strip()


def extract_daily_appendix(text: str) -> str:
    idx = text.find("附件")
    return text[idx:].strip() if idx >= 0 else ""
