"""LoRA 微调训练脚本。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.extract_with_lora import DEFAULT_BASE_MODEL


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def format_example(tokenizer, messages: list[dict]) -> dict:
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    return {"text": text}


def main() -> None:
    parser = argparse.ArgumentParser(description="LoRA 微调信息抽取模型")
    parser.add_argument(
        "--train-file",
        type=Path,
        default=ROOT / "data" / "labels" / "lora_scenario_train.jsonl",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_BASE_MODEL,
        help="基座模型（默认 Qwen2.5-3B-Instruct，建议 GPU 显存 ≥ 16GB）",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "models" / "lora_scenario_extractor",
    )
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--max-length", type=int, default=768)
    parser.add_argument("--max-samples", type=int, default=0, help="限制训练样本数，0 表示全部")
    parser.add_argument(
        "--tokenizer-dir",
        type=Path,
        default=None,
        help="复用已有 LoRA 目录中的 tokenizer（离线训练）",
    )
    parser.add_argument(
        "--local-files-only",
        action="store_true",
        help="仅从本地缓存/目录加载基座模型",
    )
    parser.add_argument(
        "--use-4bit",
        action="store_true",
        help="4bit QLoRA 加载基座（6~8GB 显存建议开启）",
    )
    args = parser.parse_args()

    import os

    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, TrainingArguments, Trainer, DataCollatorForLanguageModeling, BitsAndBytesConfig

    rows = load_jsonl(args.train_file)
    if args.max_samples > 0:
        rows = rows[: args.max_samples]
    if not rows:
        raise SystemExit(f"训练文件为空: {args.train_file}")

    print(f"加载基座模型: {args.model}")
    tokenizer_source = args.tokenizer_dir
    if tokenizer_source is None:
        legacy = ROOT / "models" / "lora_report_extractor_gpu"
        if legacy.exists():
            tokenizer_source = legacy
    tokenizer_source = tokenizer_source or args.model
    tokenizer = AutoTokenizer.from_pretrained(
        str(tokenizer_source),
        trust_remote_code=True,
        local_files_only=bool(args.tokenizer_dir or args.local_files_only),
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_fp16 = torch.cuda.is_available()
    use_4bit = args.use_4bit
    if use_fp16 and not use_4bit:
        mem_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        if mem_gb < 10:
            print(f"检测到 GPU 显存约 {mem_gb:.1f}GB，自动启用 4bit QLoRA")
            use_4bit = True

    load_kwargs: dict = {
        "trust_remote_code": True,
        "local_files_only": args.local_files_only,
    }
    if use_4bit:
        from peft import prepare_model_for_kbit_training

        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        load_kwargs["device_map"] = "auto"
    else:
        load_kwargs["dtype"] = torch.float16 if use_fp16 else torch.float32
        if use_fp16:
            load_kwargs["device_map"] = "auto"

    model = AutoModelForCausalLM.from_pretrained(args.model, **load_kwargs)
    if use_4bit:
        model = prepare_model_for_kbit_training(model)
        model.config.use_cache = False

    lora_config = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    dataset = Dataset.from_list([format_example(tokenizer, row["messages"]) for row in rows])

    def tokenize_fn(batch):
        return tokenizer(
            batch["text"],
            truncation=True,
            max_length=args.max_length,
            padding="max_length",
        )

    tokenized = dataset.map(tokenize_fn, batched=True, remove_columns=["text"])

    args.output_dir.mkdir(parents=True, exist_ok=True)
    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=2,
        learning_rate=args.lr,
        logging_steps=5,
        save_strategy="epoch",
        fp16=use_fp16,
        report_to=[],
        remove_unused_columns=False,
        dataloader_pin_memory=False,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized,
        data_collator=DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False),
    )

    print("开始 LoRA 微调...")
    trainer.train()
    model.save_pretrained(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)

    meta = {
        "base_model": args.model,
        "train_file": str(args.train_file),
        "num_samples": len(rows),
        "epochs": args.epochs,
        "device": "cuda" if use_fp16 else "cpu",
        "format": "scenario_mini",
        "tokenizer_source": str(tokenizer_source),
        "use_4bit": use_4bit,
    }
    (args.output_dir / "train_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"LoRA 模型已保存: {args.output_dir}")


if __name__ == "__main__":
    main()
