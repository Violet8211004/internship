"""微调训练数据准备脚本。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.finetune_data import build_samples


def main() -> None:
    parser = argparse.ArgumentParser(description="生成微调 JSONL 数据")
    parser.add_argument("--parsed", type=Path, required=True, help="解析后的 txt")
    parser.add_argument("--label", type=Path, required=True, help="人工标注 JSON")
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "data" / "labels" / "finetune.jsonl")
    args = parser.parse_args()

    parsed_text = args.parsed.read_text(encoding="utf-8")
    label_json = json.loads(args.label.read_text(encoding="utf-8"))
    samples = build_samples(parsed_text, label_json)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        for sample in samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

    print(f"已生成 {len(samples)} 条微调样本 -> {args.output}")


if __name__ == "__main__":
    main()
