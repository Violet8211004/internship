"""构建 scenario_mini 格式 LoRA 训练集。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.document_type import detect_document_type
from src.extract_rules import extract_all as extract_to_scenario_rules
from src.finetune_scenario_data import build_scenario_samples
from src.main import parse_document

SUPPORTED_SUFFIXES = {".docx", ".pdf"}


def collect_files(input_dir: Path, focus_daily: bool) -> list[Path]:
    files = sorted(
        p for p in input_dir.iterdir() if p.suffix.lower() in SUPPORTED_SUFFIXES
    )
    if not focus_daily:
        return files
    daily = [f for f in files if "日报" in f.name]
    return daily if daily else files


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 scenario_mini 格式 LoRA 训练 JSONL")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=ROOT.parent / "1",
        help="原始文档目录",
    )
    parser.add_argument(
        "--focus-daily",
        action="store_true",
        help="仅使用日报文件（默认包含目录下全部 docx/pdf 以增加样本）",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "data" / "labels" / "lora_scenario_train.jsonl",
    )
    args = parser.parse_args()

    files = collect_files(args.input_dir, args.focus_daily)
    if not files:
        raise SystemExit(f"未在 {args.input_dir} 找到可处理文件")

    all_samples: list[dict] = []
    manifest: list[dict] = []

    for file_path in files:
        text = parse_document(file_path)
        doc_type = detect_document_type(text, file_path.name)
        scenario = extract_to_scenario_rules(text, filename=file_path.name)
        parsed_path = ROOT / "data" / "parsed" / f"{file_path.stem}_parsed.txt"
        parsed_path.parent.mkdir(parents=True, exist_ok=True)
        parsed_path.write_text(text, encoding="utf-8")
        samples = build_scenario_samples(text, scenario, filename=file_path.name)
        all_samples.extend(samples)
        manifest.append(
            {
                "file": file_path.name,
                "document_type": doc_type,
                "parsed": str(parsed_path),
                "sample_count": len(samples),
            }
        )
        print(f"  {file_path.name}: {doc_type}, {len(samples)} 条样本")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        for sample in all_samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

    manifest_path = args.output.with_name("lora_scenario_manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"文件数: {len(files)}")
    print(f"训练样本总数: {len(all_samples)}")
    print(f"训练集: {args.output}")
    print(f"清单: {manifest_path}")


if __name__ == "__main__":
    main()
