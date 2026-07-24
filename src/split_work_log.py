"""工作日志章节切分。"""

import re

PHASE_PATTERN = re.compile(r"(?m)^([一二三四五六七八九十]+)、(.+)$")
APPENDIX_MARKER = "日志附录"
SEPARATOR_LINE = re.compile(r"^─+$")


def split_work_log_body(text: str) -> tuple[str, str, str]:
    """切分为：头部+前置说明、阶段正文、附录。"""
    appendix_idx = text.find(APPENDIX_MARKER)
    body = text[:appendix_idx].strip() if appendix_idx >= 0 else text.strip()
    appendix = text[appendix_idx:].strip() if appendix_idx >= 0 else ""

    first_phase = PHASE_PATTERN.search(body)
    if not first_phase:
        return body, "", appendix

    preface = body[: first_phase.start()].strip()
    phases_text = body[first_phase.start() :].strip()
    return preface, phases_text, appendix


def split_work_log_phases(phases_text: str) -> list[tuple[str, str, str]]:
    """按「一、」「二、」切分阶段，返回 (序号, 标题, 正文)。"""
    matches = list(PHASE_PATTERN.finditer(phases_text))
    if not matches:
        return []

    phases: list[tuple[str, str, str]] = []
    for i, match in enumerate(matches):
        marker, title = match.group(1), match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(phases_text)
        content = phases_text[start:end].strip()
        phases.append((marker, title, content))
    return phases


def list_work_log_sections(text: str) -> list[str]:
    """列出工作日志识别到的结构块，供 CLI 展示。"""
    preface, phases_text, appendix = split_work_log_body(text)
    sections = ["log_preface"]
    for marker, title, _ in split_work_log_phases(phases_text):
        sections.append(f"{marker}{title}")
    if appendix:
        sections.append(APPENDIX_MARKER)
    if not phases_text and preface:
        sections = ["log_preface"]
    return sections
