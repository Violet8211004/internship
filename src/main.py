"""报告信息抽取主程序。"""

import argparse
import json
import sys
from pathlib import Path

from .document_type import detect_document_type, schema_path_for_result
from .extract_with_lora import DEFAULT_MODEL_DIR
from .multi_extract import SUPPORTED_SUFFIXES, extract_and_merge_files, parse_document
from .validate_json import normalize_empty_fields, validate_result

ROOT = Path(__file__).resolve().parent.parent


def parse_document(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        text = parse_pdf(str(file_path))
        if is_scanned_pdf(text):
            print("警告：PDF 文本过短，可能是扫描件，需要 OCR。", file=sys.stderr)
        return text
    if suffix == ".docx":
        return parse_docx(str(file_path))
    if suffix in {".xlsx", ".xlsm"}:
        parsed = parse_excel(file_path)
        return parsed["text_summary"]
    raise ValueError(f"不支持的文件类型: {suffix}")


def run(
    file_paths: list[Path],
    mode: str = "rules",
    output_path: Path | None = None,
    model_dir: Path | None = None,
    base_model: str | None = None,
) -> dict:
    for file_path in file_paths:
        suffix = file_path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise ValueError(f"不支持的文件类型: {suffix}")

    result = extract_and_merge_files(
        file_paths,
        mode,  # type: ignore[arg-type]
        model_dir=model_dir,
        base_model=base_model,
    )
    result = normalize_empty_fields(result)
    errors = validate_result(result, schema_path_for_result(result))
    if errors:
        print("校验警告：", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)

    parsed_dir = ROOT / "data" / "parsed"
    parsed_dir.mkdir(parents=True, exist_ok=True)
    for file_path in file_paths:
        if file_path.suffix.lower() in {".xlsx", ".xlsm"}:
            continue
        text = parse_document(file_path)
        parsed_file = parsed_dir / f"{file_path.stem}_parsed.txt"
        parsed_file.write_text(text, encoding="utf-8")
        print(f"解析文本已保存: {parsed_file}")

    if len(file_paths) == 1:
        out = output_path or (ROOT / "data" / "outputs" / f"{file_paths[0].stem}_output.json")
    else:
        out = output_path or (ROOT / "data" / "outputs" / "merged_output.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    basic = result.get("scenario_basic_description") or {}
    squads = result.get("entities", {}).get("squads", [])
    grid_lines = result.get("entities", {}).get("grid_line", [])
    doc_type = detect_document_type("", file_paths[0].name if len(file_paths) == 1 else "mixed")
    print(f"输入文件数: {len(file_paths)}")
    print(f"文档类型: {doc_type}")
    print(f"抽取模式: {mode}")
    print(f"输出格式: scenario_mini.json 结构")
    print(f"灾害名称: {basic.get('disaster_name')}")
    print(f"抽取小队: {len(squads)} 条")
    print(f"线路故障: {len(grid_lines)} 条")
    print(f"抽取结果已保存: {out}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="电网文档信息抽取，支持 Word/PDF/Excel 多文件合并，输出 scenario_mini.json 结构"
    )
    parser.add_argument(
        "files",
        nargs="+",
        type=Path,
        help="Word/PDF/Excel 报告或台账路径（可多个，自动合并）",
    )
    parser.add_argument(
        "--mode",
        choices=["rules", "llm", "lora"],
        default="rules",
        help="抽取模式：rules=规则 baseline，llm=大模型 API，lora=本地 LoRA 模型",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=DEFAULT_MODEL_DIR,
        help="LoRA 适配器目录（仅 --mode lora 时生效）",
    )
    parser.add_argument(
        "--base-model",
        type=str,
        default=None,
        help="基座模型 HuggingFace ID 或本地目录（仅 --mode lora 时生效，默认读 train_meta.json）",
    )
    parser.add_argument("-o", "--output", type=Path, help="输出 JSON 路径")
    args = parser.parse_args()

    for file_path in args.files:
        if not file_path.exists():
            print(f"文件不存在: {file_path}", file=sys.stderr)
            sys.exit(1)

    run(
        args.files,
        mode=args.mode,
        output_path=args.output,
        model_dir=args.model_dir,
        base_model=args.base_model,
    )


if __name__ == "__main__":
    main()
