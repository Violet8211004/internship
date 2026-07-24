# 报告信息抽取 — GPU 环境部署说明

本文档说明如何在 **NVIDIA GPU** 服务器/工作站上部署本项目，完成 LoRA 微调与推理。当前项目路径示例：`f:\internship5.23\report_extractor`。

---

## 1. 硬件与软件要求

| 项目 | 最低配置 | 推荐配置 |
|------|----------|----------|
| GPU | NVIDIA，显存 ≥ 8 GB | RTX 3060 12GB / RTX 4060 / A10 等 |
| 显存（0.5B + LoRA） | 8 GB | 12 GB+ |
| 显存（1.5B + LoRA） | 12 GB | 16 GB+ |
| 系统 | Windows 10/11 或 Linux | Ubuntu 22.04 |
| Python | 3.10 / 3.11 | 3.11 |
| CUDA | 11.8 或 12.1 | 与 PyTorch 版本匹配 |
| 磁盘 | ≥ 10 GB 空闲 | 20 GB+（含模型缓存） |

> 基座模型默认 `Qwen/Qwen2.5-3B-Instruct`，LoRA 训练/推理建议 GPU 显存 ≥ 16GB。若显存不足可改用 `--model Qwen/Qwen2.5-1.5B-Instruct` 或 `0.5B`。

---

## 2. 驱动与 CUDA 检查

### 2.1 安装 NVIDIA 驱动

从 [NVIDIA 驱动下载页](https://www.nvidia.com/Download/index.aspx) 安装与显卡匹配的最新驱动。

### 2.2 验证 GPU 可见

```powershell
nvidia-smi
```

应能看到 GPU 型号、驱动版本、CUDA Version（驱动支持的 CUDA 版本）。

### 2.3 创建 Python 虚拟环境（推荐）

```powershell
cd f:\internship5.23\report_extractor
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
```

Linux：

```bash
cd /path/to/report_extractor
python3.11 -m venv .venv
source .venv/bin/activate
pip install -U pip
```

---

## 3. 安装 PyTorch（GPU 版）

**不要**直接 `pip install torch` 装成 CPU 版。请按 [PyTorch 官网](https://pytorch.org/get-started/locally/) 选择 CUDA 版本。

### CUDA 12.1 示例（Windows / Linux）

```powershell
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
```

### CUDA 11.8 示例

```powershell
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### 验证 CUDA 可用

```powershell
python -c "import torch; print('CUDA:', torch.cuda.is_available()); print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'N/A')"
```

输出应为 `CUDA: True` 及具体 GPU 名称。

---

## 4. 安装项目依赖

```powershell
cd f:\internship5.23\report_extractor
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

国内下载 HuggingFace 模型建议设置镜像：

```powershell
# PowerShell（当前会话）
$env:HF_ENDPOINT = "https://hf-mirror.com"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
```

```bash
# Linux bash
export HF_ENDPOINT=https://hf-mirror.com
export HF_HUB_DISABLE_SYMLINKS_WARNING=1
```

可写入用户环境变量，避免每次手动设置。

---

## 5. 数据与目录结构

确保以下路径存在（训练前可自动生成）：

```
report_extractor/
├── data/
│   ├── labels/
│   │   ├── lora_train.jsonl      # 微调训练集（40 条）
│   │   └── lora_manifest.json    # 数据清单
│   ├── parsed/                   # 解析后的 txt
│   └── outputs/                  # 抽取结果 JSON
├── models/
│   └── lora_report_extractor/    # LoRA 输出目录
└── scripts/
    ├── build_lora_dataset.py
    ├── train_lora.py
    ├── inference_lora.py
    └── demo_lora_section.py
```

原始报告位于上级目录：`f:\internship5.23\1\`（5 份 `电力抢修报告_*.docx`）。

---

## 6. GPU 上完整操作流程

### 步骤 1：生成 / 更新训练集

```powershell
cd f:\internship5.23\report_extractor
python scripts/build_lora_dataset.py --input-dir "f:\internship5.23\1"
```

预期输出：`40` 条样本 → `data/labels/lora_train.jsonl`。

### 步骤 2：全量 LoRA 微调（GPU）

**推荐参数（8~12GB 显存，0.5B 模型）：**

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
python scripts/train_lora.py `
  --epochs 3 `
  --batch-size 2 `
  --max-length 1024 `
  --max-samples 0 `
  --output-dir models/lora_report_extractor_gpu
```

| 参数 | 说明 |
|------|------|
| `--epochs 3` | 全量 40 样本建议 2~3 epoch |
| `--max-samples 0` | 0 表示使用全部样本 |
| `--max-length 1024` | 单条序列最大 token，显存不足可改为 768 |
| `--batch-size 2` | 显存 OOM 时改为 1 |

训练脚本会自动检测 GPU：有 CUDA 时启用 **fp16** 与 **device_map="auto"**。

预期产物：

```
models/lora_report_extractor_gpu/
├── adapter_model.safetensors
├── adapter_config.json
├── train_meta.json          # device 应为 cuda
└── checkpoint-*/
```

### 步骤 3：单章节推理验证（较快）

```powershell
python scripts/demo_lora_section.py `
  "f:\internship5.23\1\电力抢修报告_02_四川省电力公司_汶川8.0级特大地震.docx" `
  --section report_meta `
  --model-dir models/lora_report_extractor_gpu `
  -o data/outputs/lora_section_gpu_demo.json
```

可选章节：`report_meta`、`disaster_overview`、`disaster_development_process`、`grid_impact` 等。

### 步骤 4：全报告 8 章节 LoRA 抽取（GPU）

```powershell
python scripts/inference_lora.py `
  --parsed "data/parsed/电力抢修报告_02_四川省电力公司_汶川8.0级特大地震_parsed.txt" `
  --model-dir models/lora_report_extractor_gpu `
  -o data/outputs/电力抢修报告_02_lora_gpu_output.json
```

GPU 上 8 章节通常在数分钟内完成（CPU 可能需要数十分钟）。

### 步骤 5：与规则 Baseline 对比

```powershell
python scripts/compare_models.py `
  "f:\internship5.23\1\电力抢修报告_02_四川省电力公司_汶川8.0级特大地震.docx" `
  --model-dir models/lora_report_extractor_gpu `
  -o data/outputs/lora_compare_gpu.json
```

---

## 7. 显存不足时的调参建议

| 现象 | 处理方式 |
|------|----------|
| `CUDA out of memory` | `--batch-size 1`，`--max-length 512` |
| 仍 OOM | 保持 0.5B 模型，勿换更大基座 |
| 想用更大模型 | 换 `Qwen/Qwen2.5-1.5B-Instruct`，显存 ≥ 12GB，`batch-size 1` |
| 训练慢 | 增大 `batch-size`（在显存允许范围内） |

---

## 8. 使用更大基座模型（可选）

显存 ≥ 16GB 时可尝试：

```powershell
python scripts/train_lora.py `
  --model Qwen/Qwen2.5-1.5B-Instruct `
  --epochs 3 `
  --batch-size 1 `
  --max-length 1024 `
  --output-dir models/lora_report_extractor_1.5b
```

推理时 `--model-dir` 指向对应目录即可；`train_meta.json` 中会记录 `base_model`。

---

## 9. 生产部署建议

1. **训练与推理分离**：训练在 GPU 服务器完成，仅拷贝 `adapter_model.safetensors` + `adapter_config.json` + tokenizer 文件到推理机。
2. **基座模型缓存**：首次运行会从 HuggingFace 下载约 1GB（0.5B），建议在内网预下载到 `~/.cache/huggingface/` 或设置 `HF_HOME`。
3. **抽取流水线**：日常报告抽取仍可用规则模式（无需 GPU）：
   ```powershell
   python run.py "报告.docx" --mode rules
   ```
   LoRA 用于提升复杂报告、新模板的 JSON 稳定性。
4. **标注迭代**：人工修正 `data/outputs/*_output.json` 后重新运行 `build_lora_dataset.py` 与 `train_lora.py`，形成闭环。

---

## 10. 常见问题

### Q1：`CUDA: False` 但 `nvidia-smi` 正常

- PyTorch 装成了 CPU 版 → 按第 3 节重装带 `cu118` / `cu121` 的 torch。
- 驱动版本过旧 → 升级 NVIDIA 驱动。

### Q2：HuggingFace 下载超时

```powershell
$env:HF_ENDPOINT = "https://hf-mirror.com"
```

或提前用 `huggingface-cli download Qwen/Qwen2.5-0.5B-Instruct` 下载到本地，训练时用本地路径 `--model D:\models\Qwen2.5-0.5B-Instruct`。

### Q3：LoRA 输出 JSON 格式不对

- 样本量偏少时属正常；增加报告数量、全量 40 样本训练 3 epoch。
- 检查 `data/labels/lora_train.jsonl` 中 assistant 字段是否为合法 JSON。
- 推理时使用 `temperature=0`（脚本已默认）。

### Q4：Windows 下 symlink 警告

设置 `$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"` 即可，不影响功能。

---

## 11. 一键命令汇总（GPU 全量复现）

```powershell
cd f:\internship5.23\report_extractor
.\.venv\Scripts\Activate.ps1
$env:HF_ENDPOINT = "https://hf-mirror.com"

python -c "import torch; assert torch.cuda.is_available(), 'CUDA 不可用'"

python scripts/build_lora_dataset.py --input-dir "f:\internship5.23\1"

python scripts/train_lora.py --epochs 3 --batch-size 2 --max-length 1024 --output-dir models/lora_report_extractor_gpu

python scripts/inference_lora.py `
  --parsed "data/parsed/电力抢修报告_02_四川省电力公司_汶川8.0级特大地震_parsed.txt" `
  --model-dir models/lora_report_extractor_gpu `
  -o data/outputs/电力抢修报告_02_lora_gpu_output.json
```

完成后查看：

- 训练元信息：`models/lora_report_extractor_gpu/train_meta.json`（`device` 应为 `cuda`）
- 推理结果：`data/outputs/电力抢修报告_02_lora_gpu_output.json`

---

## 12. 向 Leader 汇报时可用的结论

> 项目已支持 GPU 部署：在 CUDA 环境下对 Qwen2.5-0.5B 进行 LoRA 微调，40 条约 10 分钟级完成训练；推理 8 章节结构化抽取可在分钟级完成。CPU 环境仅适合小规模验证，生产建议 8GB+ 显存 GPU 全量训练 3 epoch。
