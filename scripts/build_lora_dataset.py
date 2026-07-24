"""批量构建 LoRA 微调数据集。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.finetune_data import build_samples
from src.main import run


def collect_repair_reports(input_dir: Path) -> list[Path]:
    files = sorted(input_dir.glob("*.docx"))
    repair = [f for f in files if f.name.startswith("电力抢修报告")]
    return repair if repair else files[:5]


def main() -> None:
    parser = argparse.ArgumentParser(description="批量生成 LoRA 微调 JSONL")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=ROOT.parent / "1",
        help="原始报告目录",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "data" / "labels" / "lora_train.jsonl",
    )
    args = parser.parse_args()

    reports = collect_repair_reports(args.input_dir)
    if not reports:
        raise SystemExit(f"未在 {args.input_dir} 找到报告文件")

    all_samples = []
    manifest = []
    for report in reports:
        result = run(report, mode="rules")
        parsed_path = ROOT / "data" / "parsed" / f"{report.stem}_parsed.txt"
        parsed_text = parsed_path.read_text(encoding="utf-8")
        samples = build_samples(parsed_text, result)
        all_samples.extend(samples)
        manifest.append(
            {
                "report": report.name,
                "parsed": str(parsed_path),
                "label": str(ROOT / "data" / "outputs" / f"{report.stem}_output.json"),
                "sample_count": len(samples),
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        for sample in all_samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

    manifest_path = args.output.with_name("lora_manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"报告数: {len(reports)}")
    print(f"微调样本数: {len(all_samples)}")
    print(f"训练集: {args.output}")
    print(f"清单: {manifest_path}")


if __name__ == "__main__":
    main()
