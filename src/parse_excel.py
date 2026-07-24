"""Excel 灾损明细解析（台风巴威台账格式）。"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

try:
    import openpyxl
except ImportError as exc:  # pragma: no cover - runtime guard
    raise ImportError("Excel 解析需要 openpyxl，请运行: pip install openpyxl") from exc

SHEET_DAMAGE_DETAIL = ("表5", "灾损明细")
SHEET_REPAIR_FORCE = ("表4", "抢修力量")


def parse_excel(file_path: str | Path) -> dict[str, Any]:
    """解析灾损明细 xlsx，返回结构化数据与可读文本摘要。"""
    path = Path(file_path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        detail_rows = _read_sheet_rows(wb, SHEET_DAMAGE_DETAIL)
        force_rows = _read_sheet_rows(wb, SHEET_REPAIR_FORCE)
        summary_rows = {
            "substation": _read_sheet_rows(wb, ("表1", "变电站")),
            "transmission": _read_sheet_rows(wb, ("表2", "输电线路")),
            "distribution": _read_sheet_rows(wb, ("表3", "台区")),
        }
    finally:
        wb.close()

    return {
        "filename": path.name,
        "source_path": str(path.resolve()),
        "damage_details": detail_rows,
        "repair_forces": force_rows,
        "summary_tables": summary_rows,
        "text_summary": build_excel_text_summary(path.name, detail_rows, force_rows),
    }


def build_excel_text_summary(
    filename: str,
    detail_rows: list[dict[str, Any]],
    force_rows: list[dict[str, Any]],
) -> str:
    lines = [f"灾损明细Excel: {filename}", f"表5灾损明细: {len(detail_rows)} 条"]
    if force_rows:
        lines.append(f"表4抢修力量: {len(force_rows)} 条")
        sample = force_rows[0]
        if sample.get("单位名称"):
            lines.append(f"示例单位: {sample.get('单位名称')}")
    if detail_rows:
        sample = detail_rows[0]
        lines.append(
            "示例故障: "
            f"{sample.get('设备名称')} | {sample.get('电压等级')} | {sample.get('故障时间')}"
        )
    return "\n".join(lines)


def _read_sheet_rows(wb: Any, keywords: tuple[str, ...]) -> list[dict[str, Any]]:
    sheet_name = _find_sheet_name(wb.sheetnames, keywords)
    if not sheet_name:
        return []
    ws = wb[sheet_name]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []

    header_idx = _find_header_row(rows)
    if header_idx is None:
        return []

    headers = [_normalize_header(cell) for cell in rows[header_idx]]
    parsed: list[dict[str, Any]] = []
    for raw in rows[header_idx + 1 :]:
        if _row_empty(raw):
            continue
        item = {
            headers[i]: _normalize_cell(raw[i])
            for i in range(min(len(headers), len(raw)))
            if headers[i]
        }
        if item.get("单位名称") or item.get("设备名称"):
            parsed.append(item)
    return parsed


def _find_sheet_name(sheetnames: list[str], keywords: tuple[str, ...]) -> str | None:
    for name in sheetnames:
        if any(keyword in name for keyword in keywords):
            return name
    return None


def _find_header_row(rows: list[tuple[Any, ...]]) -> int | None:
    for idx, row in enumerate(rows[:8]):
        text = " ".join(str(cell) for cell in row if cell is not None)
        if "单位名称" in text and ("设备名称" in text or "抢修" in text or "人员" in text):
            return idx
    return None


def _normalize_header(value: Any) -> str:
    if value is None:
        return ""
    text = re.sub(r"\s+", "", str(value).strip())
    return text


def _normalize_cell(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _row_empty(row: tuple[Any, ...]) -> bool:
    return all(cell is None or str(cell).strip() == "" for cell in row)
