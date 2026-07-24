"""LoRA 模型常驻引擎，避免 API 每次请求重复加载。"""

import json
from pathlib import Path
from threading import Lock
from typing import Any, Optional

from src.extract_with_lora import DEFAULT_MODEL_DIR, load_lora_model
from src.scenario_output import extract_to_scenario


def _read_train_meta(model_dir: Path) -> dict[str, Any]:
    meta_path = model_dir / "train_meta.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


class LoraEngine:
    def __init__(
        self,
        model_dir: Path | None = None,
        base_model: str | None = None,
    ) -> None:
        self.model_dir = model_dir or DEFAULT_MODEL_DIR
        self.base_model = base_model
        self._model: Any = None
        self._tokenizer: Any = None
        self._lock = Lock()
        self._meta = _read_train_meta(self.model_dir)

    @property
    def loaded(self) -> bool:
        return self._model is not None and self._tokenizer is not None

    @property
    def output_format(self) -> str:
        return self._meta.get("format", "scenario_mini")

    @property
    def train_samples(self) -> int | None:
        samples = self._meta.get("num_samples")
        return int(samples) if samples is not None else None

    def load(self) -> None:
        with self._lock:
            if self.loaded:
                return
            self._model, self._tokenizer = load_lora_model(
                self.model_dir,
                base_model=self.base_model,
            )
            self._meta = _read_train_meta(self.model_dir)

    def extract(self, text: str, *, filename: str | None = None) -> dict[str, Any]:
        if not self.loaded:
            self.load()
        with self._lock:
            return extract_to_scenario(
                text,
                mode="lora",
                filename=filename,
                model_dir=self.model_dir,
                base_model=self.base_model,
                lora_model=self._model,
                lora_tokenizer=self._tokenizer,
            )



_lora_engine: Optional[LoraEngine] = None


def get_lora_engine(
    model_dir: Path | None = None,
    base_model: str | None = None,
) -> LoraEngine:
    global _lora_engine
    target_dir = model_dir or DEFAULT_MODEL_DIR
    if (
        _lora_engine is None
        or _lora_engine.model_dir != target_dir
        or _lora_engine.base_model != base_model
    ):
        _lora_engine = LoraEngine(target_dir, base_model=base_model)
    return _lora_engine
