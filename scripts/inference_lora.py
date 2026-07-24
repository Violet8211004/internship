"""LoRA 微调模型推理脚本。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.scenario_output import extract_to_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description="使用 LoRA 模型抽取报告")
    parser.add_argument("--parsed", type=Path, required=True, help="解析后的 txt")
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models" / "lora_scenario_extractor")
    parser.add_argument(
        "--base-model",
        type=str,
        default=None,
        help="基座模型 HuggingFace ID 或本地目录",
    )
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()

    text = args.parsed.read_text(encoding="utf-8")
    result = extract_to_scenario(
        text,
        mode="lora",
        filename=args.parsed.stem,
        model_dir=args.model_dir,
        base_model=args.base_model,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"LoRA 抽取结果: {args.output}")


if __name__ == "__main__":
    main()
