"""单章节 LoRA 推理（CPU 友好，用于快速验证）。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.extract_with_lora import resolve_base_model
from src.extract_rules import extract_all
from src.finetune_data import build_samples
from src.main import parse_document
from src.split_sections import extract_header


def extract_section_with_lora(text: str, section: str, model_dir: Path) -> dict:
    import os
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from src.validate_json import load_json_safely

    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    system_prompt = (ROOT / "prompts" / "system.txt").read_text(encoding="utf-8")
    base_model, is_local = resolve_base_model(None, model_dir)

    chunk = extract_header(text) if section == "report_meta" else __import__(
        "src.split_sections", fromlist=["split_sections"]
    ).split_sections(text).get(section, "")
    if not chunk.strip():
        return {}

    tokenizer = AutoTokenizer.from_pretrained(model_dir, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_cuda = torch.cuda.is_available()
    load_kwargs = {
        "trust_remote_code": True,
        "dtype": torch.float16 if use_cuda else torch.float32,
    }
    if use_cuda:
        load_kwargs["device_map"] = "auto"
    if is_local:
        load_kwargs["local_files_only"] = True
    base = AutoModelForCausalLM.from_pretrained(base_model, **load_kwargs)
    model = PeftModel.from_pretrained(base, model_dir)
    model.eval()

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"请从以下报告文本中抽取结构化信息：\n\n{chunk}"},
    ]
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(prompt, return_tensors="pt")
    if use_cuda:
        inputs = {k: v.to(model.device) for k, v in inputs.items()}

    with torch.no_grad():
        output_ids = model.generate(
            **inputs,
            max_new_tokens=512,
            do_sample=False,
            pad_token_id=tokenizer.eos_token_id,
        )
    generated = tokenizer.decode(output_ids[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True)
    parsed = load_json_safely(generated) or {}
    return parsed.get(section, parsed)


def main() -> None:
    parser = argparse.ArgumentParser(description="单章节 LoRA 推理验证")
    parser.add_argument("file", type=Path, help="报告 docx/pdf")
    parser.add_argument("--section", default="report_meta")
    parser.add_argument("--model-dir", type=Path, default=ROOT / "models" / "lora_report_extractor")
    parser.add_argument("-o", type=Path, default=ROOT / "data" / "outputs" / "lora_section_demo.json")
    args = parser.parse_args()

    text = parse_document(args.file)
    rules = extract_all(text)
    lora_part = extract_section_with_lora(text, args.section, args.model_dir)

    result = {
        "report": args.file.name,
        "section": args.section,
        "rules": {args.section: rules.get(args.section)},
        "lora": lora_part if isinstance(lora_part, dict) and args.section in lora_part else {args.section: lora_part},
    }
    args.o.parent.mkdir(parents=True, exist_ok=True)
    args.o.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
