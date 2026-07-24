"""文本预处理（PDF 噪声清理等）。"""

import re
_CHAPTER_LINE = re.compile(
    r"^(?:[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）|\d+\.\s|【|发布时间\s*\|)"
)
_SECTION_TITLE = re.compile(
    r"^(?:[一二三四五六七八九十]+、)?(?:"
    r"灾情概述|灾情发展过程|灾情对电网的影响|灾情处置概况|"
    r"灾情处置详细情况|不足与建议|气象局及防指预警信息情况|"
    r"气象及应急管理部门预警信息情况|总体情况|重要事项|"
    r"安全生产情况|灾害性天气应急处置情况|预警发布及响应情况|"
    r"应急响应工作情况|水电厂（站）防汛情况"
    r")$"
)
_SENTENCE_END = re.compile(r"[。！？；：】）\"\"]$")


def preprocess_text(text: str) -> str:
    """清理 PDF 解析噪声并合并被错误断行的句子。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"---\s*第\d+页\s*---", "\n", text)
    text = re.sub(r"(?m)^-\s*\d+\s*-\s*$", "", text)
    text = re.sub(r"内部测试文件\s*\|\s*电网应急演练专用", "", text)
    text = re.sub(r"电网应急处置工作报告\s*第\s*\d+\s*页", "", text)
    text = re.sub(r"第\s*\d+\s*页", "", text)
    text = re.sub(r"•\s*", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = _merge_broken_lines(text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _merge_broken_lines(text: str) -> str:
    """合并 PDF 抽取时因换行被拆开的连续句子。"""
    lines = text.split("\n")
    merged: list[str] = []
    buffer = ""

    def flush() -> None:
        nonlocal buffer
        if buffer:
            merged.append(buffer)
            buffer = ""

    for raw in lines:
        line = raw.strip()
        if not line:
            flush()
            merged.append("")
            continue

        if not buffer:
            buffer = line
            continue

        if _should_merge(buffer, line):
            joiner = "" if _join_without_space(buffer, line) else " "
            buffer = f"{buffer}{joiner}{line}"
        else:
            flush()
            buffer = line

    flush()
    return "\n".join(merged)


def _should_merge(prev: str, nxt: str) -> bool:
    if _SECTION_TITLE.match(nxt) or _SECTION_TITLE.match(prev):
        return False
    if re.match(r"\d{1,2}月", nxt):
        return False
    if _CHAPTER_LINE.match(nxt):
        return False
    if "|" in prev or "|" in nxt:
        return False
    if _SENTENCE_END.search(prev):
        return False
    if nxt.startswith(("【", "（", "(", "---", "图", "表")):
        return False
    if len(prev) < 2:
        return False
    return True


def _join_without_space(prev: str, nxt: str) -> bool:
    """中文与中文之间直接拼接；数字/英文之间保留空格。"""
    if not prev or not nxt:
        return False
    return not (prev[-1].isascii() and prev[-1].isalnum() and nxt[0].isascii())
