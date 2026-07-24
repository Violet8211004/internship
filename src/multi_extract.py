"""多文件混合抽取（Word/PDF/Excel）并合并为单一 scenario_mini。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from .document_type import detect_document_type
from .extract_excel_rules import extract_excel_damage
from .parse_docx import parse_docx
from .parse_excel import parse_excel
from .parse_pdf import is_scanned_pdf, parse_pdf
from .scenario_merge import merge_scenarios, strip_internal_fields
from .scenario_output import extract_to_scenario

ExtractMode = Literal["rules", "llm", "lora"]
SUPPORTED_SUFFIXES = {".docx", ".pdf", ".xlsx", ".xlsm"}


def parse_document(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        text = parse_pdf(str(file_path))
        if is_scanned_pdf(text):
            pass
        return text
    if suffix == ".docx":
        return parse_docx(str(file_path))
    if suffix in {".xlsx", ".xlsm"}:
        return parse_excel(file_path)["text_summary"]
    raise ValueError(f"不支持的文件类型: {suffix}")


def is_excel_file(path: Path | str) -> bool:
    return Path(path).suffix.lower() in {".xlsx", ".xlsm"}


def sort_input_files(files: list[Path]) -> list[Path]:
    """叙事文档优先，Excel 台账最后合并 grid_line。"""
    narrative: list[Path] = []
    excel: list[Path] = []
    for path in files:
        if is_excel_file(path):
            excel.append(path)
        else:
            narrative.append(path)
    return narrative + excel


def extract_single_file(
    file_path: Path,
    mode: ExtractMode,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    lora_model: Any = None,
    lora_tokenizer: Any = None,
) -> dict[str, Any]:
    filename = file_path.name
    if is_excel_file(file_path):
        scenario = extract_excel_damage(file_path)
        scenario["_provenance"]["source_kind"] = "damage_excel"
        return scenario

    text = parse_document(file_path)
    scenario = extract_to_scenario(
        text,
        mode=mode,
        filename=filename,
        model_dir=model_dir,
        base_model=base_model,
        lora_model=lora_model,
        lora_tokenizer=lora_tokenizer,
    )
    doc_type = detect_document_type(text, filename)
    scenario["_provenance"] = {
        "source_file": filename,
        "source_kind": doc_type,
        "grid_line_count": len((scenario.get("entities") or {}).get("grid_line") or []),
        "squad_count": len((scenario.get("entities") or {}).get("squads") or []),
    }
    return scenario


def extract_and_merge_files(
    files: list[Path],
    mode: ExtractMode,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    lora_model: Any = None,
    lora_tokenizer: Any = None,
) -> dict[str, Any]:
    if not files:
        raise ValueError("至少需要一个输入文件")

    parts: list[dict[str, Any]] = []
    for file_path in sort_input_files(files):
        suffix = file_path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise ValueError(f"不支持的文件类型: {suffix}")
        parts.append(
            extract_single_file(
                file_path,
                mode,
                model_dir=model_dir,
                base_model=base_model,
                lora_model=lora_model,
                lora_tokenizer=lora_tokenizer,
            )
        )

    merged = merge_scenarios(parts)
    return strip_internal_fields(merged)
