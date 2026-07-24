"""LoRA 微调模型本地推理抽取。"""

import importlib
import json
import os
from pathlib import Path
from typing import Any, Optional

from .split_sections import extract_header, split_sections
from .validate_json import load_json_safely

# 必须在 import transformers / huggingface_hub 之前设置，否则仍会直连 huggingface.co
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_DIR = ROOT / "models" / "lora_scenario_extractor"
LEGACY_MODEL_DIR = ROOT / "models" / "lora_report_extractor"
DEFAULT_BASE_MODEL = "Qwen/Qwen2.5-3B-Instruct"
SYSTEM_PROMPT = (ROOT / "prompts" / "system.txt").read_text(encoding="utf-8")

SECTION_TASKS = [
    ("header", "report_meta"),
    ("disaster_overview", "disaster_overview"),
    ("disaster_development_process", "disaster_development_process"),
    ("grid_impact", "grid_impact"),
    ("disaster_disposal_overview", "disaster_disposal_overview"),
    ("disaster_disposal_details", "disaster_disposal_details"),
    ("shortcomings_and_suggestions", "shortcomings_and_suggestions"),
    ("meteorological_warning_info", "meteorological_warning_info"),
]


def resolve_base_model(base_model: Optional[str], model_dir: Path) -> tuple[str, bool]:
    """解析基座模型路径。返回 (模型 ID 或本地目录, 是否为本地目录)。"""
    candidate = base_model
    if not candidate:
        meta_path = model_dir / "train_meta.json"
        if meta_path.exists():
            candidate = json.loads(meta_path.read_text(encoding="utf-8")).get("base_model")
    candidate = candidate or DEFAULT_BASE_MODEL

    local = Path(candidate)
    if local.is_dir():
        resolved = str(local.resolve())
        if not (local / "config.json").exists():
            raise FileNotFoundError(
                f"本地基座模型目录不完整（缺少 config.json）: {resolved}\n"
                f"请先下载: huggingface-cli download {DEFAULT_BASE_MODEL} --local-dir <目录>"
            )
        return resolved, True
    return candidate, False


def _require_lora_deps() -> tuple[Any, Any, Any, Any]:
    """延迟加载 LoRA 推理依赖，避免 rules/llm 模式启动时加载 torch。"""
    try:
        torch = importlib.import_module("torch")
        peft = importlib.import_module("peft")
        transformers = importlib.import_module("transformers")
    except ImportError as exc:
        raise ImportError(
            "LoRA 推理需要 torch、transformers、peft，请运行: pip install -r requirements.txt"
        ) from exc
    return (
        torch,
        peft.PeftModel,
        transformers.AutoModelForCausalLM,
        transformers.AutoTokenizer,
    )


def load_lora_model(
    model_dir: Path | None = None,
    base_model: Optional[str] = None,
) -> tuple[Any, Any]:
    """加载 LoRA 模型与 tokenizer，供 CLI 单次推理或 API 常驻复用。"""
    model_dir = model_dir or DEFAULT_MODEL_DIR
    if not model_dir.exists():
        raise FileNotFoundError(
            f"LoRA 模型目录不存在: {model_dir}，请先运行 scripts/train_lora.py 训练"
        )

    torch, PeftModel, AutoModelForCausalLM, AutoTokenizer = _require_lora_deps()
    base_model, is_local = resolve_base_model(base_model, model_dir)

    tokenizer = AutoTokenizer.from_pretrained(model_dir, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_cuda = torch.cuda.is_available()
    use_4bit = False
    load_kwargs: dict[str, Any] = {
        "trust_remote_code": True,
    }
    if use_cuda:
        mem_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
        if mem_gb < 10:
            use_4bit = True
    if use_4bit:
        from transformers import BitsAndBytesConfig

        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        load_kwargs["device_map"] = "auto"
    else:
        load_kwargs["dtype"] = torch.float16 if use_cuda else torch.float32
        if use_cuda:
            load_kwargs["device_map"] = "auto"
    if is_local:
        load_kwargs["local_files_only"] = True

    base = AutoModelForCausalLM.from_pretrained(base_model, **load_kwargs)
    model = PeftModel.from_pretrained(base, model_dir)
    model.eval()
    return model, tokenizer


def extract_with_lora(
    text: str,
    model_dir: Path | None = None,
    base_model: Optional[str] = None,
    *,
    model: Any = None,
    tokenizer: Any = None,
) -> dict[str, Any]:
    """分章节调用 LoRA 模型抽取并合并结果。"""
    model_dir = model_dir or DEFAULT_MODEL_DIR
    if model is None or tokenizer is None:
        model, tokenizer = load_lora_model(model_dir, base_model)

    torch, _, _, _ = _require_lora_deps()
    use_cuda = torch.cuda.is_available()
    sections = split_sections(text)
    header = extract_header(text)
    result: dict[str, Any] = {}

    for task_key, output_key in SECTION_TASKS:
        chunk = header if task_key == "header" else sections.get(task_key, "")
        if not chunk.strip():
            continue

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"请从以下报告文本中抽取结构化信息：\n\n{chunk}"},
        ]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt")
        if use_cuda:
            inputs = {k: v.to(model.device) for k, v in inputs.items()}

        with torch.no_grad():
            output_ids = model.generate(
                **inputs,
                max_new_tokens=1024,
                do_sample=False,
                pad_token_id=tokenizer.eos_token_id,
            )
        generated = tokenizer.decode(
            output_ids[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True
        )
        parsed = load_json_safely(generated)
        if not parsed:
            continue
        result[output_key] = parsed.get(output_key, parsed)

    return result
