"""抽取业务逻辑，供 FastAPI 路由调用。"""

import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

from src.document_type import detect_document_type, schema_path_for_result
from src.main import ROOT
from src.multi_extract import SUPPORTED_SUFFIXES, extract_and_merge_files, is_excel_file, parse_document
from src.scenario_merge import merge_scenarios, strip_internal_fields
from src.validate_json import normalize_empty_fields, validate_result

from .lora_engine import get_lora_engine
from .schemas import (
    BatchExtractItemResult,
    BatchExtractResponse,
    BatchMode,
    BatchStyle,
    ExtractMeta,
    ExtractMode,
    ExtractResponse,
)

MAX_BATCH_FILES = 20
OUTPUT_FORMAT = "scenario_mini"


def _build_extract_meta(
    result: dict[str, Any],
    *,
    source_files: list[str],
    mode: ExtractMode | BatchMode,
    doc_type: str,
    parsed_path: str | None = None,
    output_path: str | None = None,
    lora_model_dir: str | None = None,
) -> ExtractMeta:
    basic = result.get("scenario_basic_description") or {}
    entities = result.get("entities") or {}
    squads = entities.get("squads") or []
    grid_lines = entities.get("grid_line") or []
    return ExtractMeta(
        filename=source_files[0] if len(source_files) == 1 else "merged",
        source_files=source_files,
        mode=mode,  # type: ignore[arg-type]
        output_format=OUTPUT_FORMAT,
        document_type=doc_type,
        scenario_id=basic.get("scenario_id"),
        disaster_name=basic.get("disaster_name"),
        squad_count=len(squads) if isinstance(squads, list) else 0,
        grid_line_count=len(grid_lines) if isinstance(grid_lines, list) else 0,
        lora_model_dir=lora_model_dir,
        lora_enhanced=mode == "lora",
        parsed_path=parsed_path,
        output_path=output_path,
    )


def _resolve_doc_type(files: list[str], result: dict[str, Any]) -> str:
    if len(files) > 1:
        return "mixed"
    if files and is_excel_file(files[0]):
        return "damage_excel"
    if result.get("scenario_basic_description", {}).get("scenario_type") == "应急工作简报汇编":
        return "briefing_compilation"
    return detect_document_type("", files[0] if files else None)


def extract_report(
    file_path: Path,
    mode: ExtractMode,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    save_output: bool = False,
    lora_engine=None,
    display_filename: str | None = None,
) -> ExtractResponse:
    """从本地单文件路径执行抽取（兼容旧调用）。"""
    return extract_merged_reports(
        [file_path],
        mode,
        model_dir=model_dir,
        base_model=base_model,
        save_output=save_output,
        lora_engine=lora_engine,
        display_filenames=[display_filename or file_path.name],
    )


def extract_merged_reports(
    file_paths: list[Path],
    mode: ExtractMode | BatchMode,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    save_output: bool = False,
    lora_engine=None,
    display_filenames: list[str] | None = None,
    output_filename: str | None = None,
) -> ExtractResponse:
    """从多个本地文件抽取并语义合并为单一 scenario_mini。"""
    if not file_paths:
        raise HTTPException(status_code=400, detail="至少上传一个文件")

    names = display_filenames or [path.name for path in file_paths]
    lora_model = None
    lora_tokenizer = None
    resolved_lora_dir: str | None = None

    try:
        if mode == "lora":
            engine = lora_engine or get_lora_engine(model_dir, base_model=base_model)
            engine.load()
            lora_model = engine._model
            lora_tokenizer = engine._tokenizer
            resolved_lora_dir = str(engine.model_dir)

        result = extract_and_merge_files(
            file_paths,
            mode,  # type: ignore[arg-type]
            model_dir=model_dir,
            base_model=base_model,
            lora_model=lora_model,
            lora_tokenizer=lora_tokenizer,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = normalize_empty_fields(result)
    warnings = validate_result(result, schema_path_for_result(result))

    parsed_path: str | None = None
    output_path: Path | None = None
    if save_output:
        parsed_dir = ROOT / "data" / "parsed"
        parsed_dir.mkdir(parents=True, exist_ok=True)
        for path, name in zip(file_paths, names):
            if is_excel_file(path):
                continue
            text = parse_document(path)
            parsed_file = parsed_dir / f"{Path(name).stem}_parsed.txt"
            parsed_file.write_text(text, encoding="utf-8")
            parsed_path = str(parsed_file)

        out_dir = ROOT / "data" / "outputs"
        out_dir.mkdir(parents=True, exist_ok=True)
        if output_filename:
            out_name = (
                output_filename if output_filename.lower().endswith(".json") else f"{output_filename}.json"
            )
        elif len(names) == 1:
            out_name = f"{Path(names[0]).stem}_output.json"
        else:
            out_name = f"merged_{datetime.now().strftime('%Y%m%d_%H%M%S')}_output.json"
        output_path = out_dir / out_name
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    return ExtractResponse(
        data=result,
        warnings=warnings,
        meta=_build_extract_meta(
            result,
            source_files=names,
            mode=mode,  # type: ignore[arg-type]
            doc_type=_resolve_doc_type(names, result),
            parsed_path=parsed_path,
            output_path=str(output_path) if output_path else None,
            lora_model_dir=resolved_lora_dir,
        ),
    )


async def _save_upload_to_temp(file: UploadFile) -> tuple[Path, str] | BatchExtractItemResult:
    filename = file.filename or ""
    if not filename:
        return BatchExtractItemResult(filename="(unknown)", success=False, error="缺少文件名")

    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        return BatchExtractItemResult(
            filename=filename,
            success=False,
            error=f"不支持的文件类型: {suffix}，仅支持 {', '.join(sorted(SUPPORTED_SUFFIXES))}",
        )

    content = await file.read()
    if not content:
        return BatchExtractItemResult(filename=filename, success=False, error="上传文件为空")

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        return Path(tmp.name), filename


async def extract_from_upload(
    files: list[UploadFile],
    mode: ExtractMode,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    save_output: bool = False,
    lora_engine=None,
    output_filename: str | None = None,
) -> ExtractResponse:
    """接收 multipart 上传的一个或多个文件，合并输出单一 scenario_mini。"""
    if not files:
        raise HTTPException(status_code=400, detail="至少上传一个文件")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"单次最多上传 {MAX_BATCH_FILES} 个文件，当前 {len(files)} 个",
        )

    tmp_paths: list[Path] = []
    filenames: list[str] = []
    try:
        for file in files:
            saved = await _save_upload_to_temp(file)
            if isinstance(saved, BatchExtractItemResult):
                raise HTTPException(status_code=400, detail=saved.error or "上传文件无效")
            tmp_path, filename = saved
            tmp_paths.append(tmp_path)
            filenames.append(filename)

        return extract_merged_reports(
            tmp_paths,
            mode,
            model_dir=model_dir,
            base_model=base_model,
            save_output=save_output,
            lora_engine=lora_engine,
            display_filenames=filenames,
            output_filename=output_filename,
        )
    finally:
        for tmp_path in tmp_paths:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def extract_report_for_batch(
    file_path: Path,
    original_filename: str,
    mode: BatchMode,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    lora_engine=None,
    save_output: bool = False,
) -> BatchExtractItemResult:
    """批量单文件抽取，失败时返回错误项而不抛 HTTP 异常。"""
    try:
        response = extract_report(
            file_path,
            mode,
            model_dir=model_dir,
            base_model=base_model,
            lora_engine=lora_engine,
            save_output=save_output,
            display_filename=original_filename,
        )
        return BatchExtractItemResult(
            filename=original_filename,
            success=True,
            data=response.data,
            warnings=response.warnings,
            meta=response.meta,
        )
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return BatchExtractItemResult(filename=original_filename, success=False, error=detail)
    except Exception as exc:
        return BatchExtractItemResult(filename=original_filename, success=False, error=str(exc))


def build_merged_batch_json(
    results: list[BatchExtractItemResult],
    mode: BatchMode,
) -> dict[str, Any]:
    """将批量逐文件抽取结果再语义合并为单一 scenario_mini。"""
    succeeded_items = [item for item in results if item.success and item.data]
    if not succeeded_items:
        return {
            "output_format": OUTPUT_FORMAT,
            "mode": mode,
            "total": len(results),
            "succeeded": 0,
            "failed": len(results),
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "errors": [item.error for item in results if item.error],
        }
    merged = merge_scenarios([item.data for item in succeeded_items if item.data])
    merged = strip_internal_fields(merged)
    merged["batch_summary"] = {
        "output_format": OUTPUT_FORMAT,
        "mode": mode,
        "total": len(results),
        "succeeded": len(succeeded_items),
        "failed": len(results) - len(succeeded_items),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_files": [item.filename for item in succeeded_items],
    }
    return merged


def write_merged_batch_json(
    merged: dict[str, Any],
    output_filename: str | None = None,
) -> Path:
    out_dir = ROOT / "data" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    if output_filename:
        name = output_filename if output_filename.lower().endswith(".json") else f"{output_filename}.json"
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = f"merged_{ts}_output.json"

    path = out_dir / name
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _collect_output_paths(results: list[BatchExtractItemResult]) -> list[str]:
    paths: list[str] = []
    for item in results:
        if item.meta and item.meta.output_path:
            paths.append(item.meta.output_path)
        else:
            paths.append("")
    return paths


async def batch_extract_from_upload(
    files: list[UploadFile],
    mode: BatchMode,
    batch_style: BatchStyle,
    *,
    model_dir: Path | None = None,
    base_model: str | None = None,
    lora_engine=None,
    save_output: bool = False,
    output_filename: str | None = None,
) -> BatchExtractResponse:
    """批量 rules/lora 抽取。merged 模式语义合并为一个 scenario_mini JSON。"""
    if not files:
        raise HTTPException(status_code=400, detail="至少上传一个文件")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"单次最多上传 {MAX_BATCH_FILES} 个文件，当前 {len(files)} 个",
        )

    if batch_style == "merged":
        response = await extract_from_upload(
            files,
            mode,
            model_dir=model_dir,
            base_model=base_model,
            save_output=save_output,
            lora_engine=lora_engine,
            output_filename=output_filename,
        )
        merged_data = response.data
        output_path = response.meta.output_path
        return BatchExtractResponse(
            mode=mode,
            batch_style=batch_style,
            total=len(files),
            succeeded=len(files),
            failed=0,
            results=[
                BatchExtractItemResult(
                    filename="merged",
                    success=True,
                    data=response.data,
                    warnings=response.warnings,
                    meta=response.meta,
                )
            ],
            merged_data=merged_data,
            output_path=output_path,
        )

    save_per_file = save_output
    results: list[BatchExtractItemResult] = []

    for file in files:
        saved = await _save_upload_to_temp(file)
        if isinstance(saved, BatchExtractItemResult):
            results.append(saved)
            continue

        tmp_path, filename = saved
        try:
            results.append(
                extract_report_for_batch(
                    tmp_path,
                    filename,
                    mode,
                    model_dir=model_dir,
                    base_model=base_model,
                    lora_engine=lora_engine,
                    save_output=save_per_file,
                )
            )
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

    succeeded = sum(1 for item in results if item.success)
    failed = len(results) - succeeded
    output_paths = _collect_output_paths(results) if save_output else []

    return BatchExtractResponse(
        mode=mode,
        batch_style=batch_style,
        total=len(results),
        succeeded=succeeded,
        failed=failed,
        results=results,
        merged_data=None,
        output_path=None,
        output_paths=output_paths,
    )
