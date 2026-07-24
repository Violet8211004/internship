"""从 parsed 文本 + rules/gold 重建 lora_scenario_train.jsonl。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.document_type import detect_document_type
from src.extract_rules import extract_all as extract_to_scenario_rules
from src.finetune_scenario_data import build_scenario_samples


def collect_parsed_files(parsed_dir: Path) -> list[Path]:
    return sorted(parsed_dir.glob("*_parsed.txt"))


def main() -> None:
    parser = argparse.ArgumentParser(description="从 parsed 文本重建 scenario LoRA 训练集")
    parser.add_argument(
        "--parsed-dir",
        type=Path,
        default=ROOT / "data" / "parsed",
        help="已解析文本目录",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "data" / "labels" / "lora_scenario_train.jsonl",
    )
    args = parser.parse_args()

    files = collect_parsed_files(args.parsed_dir)
    if not files:
        raise SystemExit(f"未在 {args.parsed_dir} 找到 *_parsed.txt")

    all_samples: list[dict] = []
    manifest: list[dict] = []

    for parsed_path in files:
        text = parsed_path.read_text(encoding="utf-8")
        stem = parsed_path.stem.replace("_parsed", "")
        filename = f"{stem}.docx"
        doc_type = detect_document_type(text, filename)
        scenario = extract_to_scenario_rules(text, filename=filename)
        samples = build_scenario_samples(text, scenario, filename=filename)
        all_samples.extend(samples)
        manifest.append(
            {
                "file": parsed_path.name,
                "document_type": doc_type,
                "sample_count": len(samples),
                "sections": [s["section"] for s in samples],
            }
        )
        print(f"  {parsed_path.name}: {doc_type}, {len(samples)} 条")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        for sample in all_samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

    manifest_path = args.output.with_name("lora_scenario_manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"训练样本总数: {len(all_samples)}")
    print(f"训练集: {args.output}")


if __name__ == "__main__":
    main()
