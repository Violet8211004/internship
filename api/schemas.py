"""API 请求/响应 Pydantic 模型。"""

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

ExtractMode = Literal["rules", "llm", "lora"]
BatchMode = Literal["rules", "lora"]
BatchStyle = Literal["separate", "merged"]


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "report-extractor"
    version: str = "1.4.0"
    lora_preloaded: bool = False
    lora_model_dir: Optional[str] = Field(
        default=None,
        description="当前配置的 LoRA 模型目录（scenario 格式）",
    )
    lora_output_format: str = Field(
        default="scenario_mini",
        description="LoRA 输出结构，固定为 scenario_mini",
    )


class ModeInfo(BaseModel):
    name: ExtractMode
    description: str
    requires_gpu: bool = False
    requires_api_key: bool = False


class ModesResponse(BaseModel):
    modes: list[ModeInfo]


class ExtractMeta(BaseModel):
    filename: str
    source_files: list[str] = Field(default_factory=list, description="参与合并的源文件名列表")
    mode: ExtractMode
    output_format: str = Field(default="scenario_mini", description="输出结构：scenario_mini.json")
    document_type: str = Field(
        description="repair_report / work_log / daily_report / briefing_compilation / damage_excel / mixed"
    )
    scenario_id: Optional[str] = None
    disaster_name: Optional[str] = None
    squad_count: int = Field(default=0, description="entities.squads 条目数")
    grid_line_count: int = Field(default=0, description="entities.grid_line 条目数")
    lora_model_dir: Optional[str] = Field(
        default=None,
        description="mode=lora 时使用的 LoRA 适配器目录",
    )
    lora_enhanced: bool = Field(
        default=False,
        description="mode=lora 时是否已用 rules 基线补全空字段",
    )
    parsed_path: Optional[str] = None
    output_path: Optional[str] = None


class ExtractResponse(BaseModel):
    success: bool = True
    data: dict[str, Any] = Field(
        description="符合 scenario_mini.json 的结构化场景数据（含 scenario_basic_description、entities 等）"
    )
    warnings: list[str] = Field(default_factory=list, description="Schema 校验告警，不阻断返回")
    meta: ExtractMeta


class ErrorResponse(BaseModel):
    success: bool = False
    error: str
    detail: Optional[str] = None


class BatchExtractItemResult(BaseModel):
    filename: str
    success: bool
    data: Optional[dict[str, Any]] = Field(
        default=None,
        description="抽取成功时的 scenario_mini.json 结构",
    )
    warnings: list[str] = Field(default_factory=list)
    meta: Optional[ExtractMeta] = None
    error: Optional[str] = Field(default=None, description="抽取失败时的错误信息")


class BatchExtractResponse(BaseModel):
    success: bool = True
    mode: BatchMode
    batch_style: BatchStyle = Field(description="separate=逐文件返回，merged=合并为一个 JSON")
    output_format: str = "scenario_mini"
    total: int
    succeeded: int
    failed: int
    results: list[BatchExtractItemResult] = Field(
        description="逐文件抽取结果，每项 data 为 scenario_mini 结构"
    )
    merged_data: Optional[dict[str, Any]] = Field(
        default=None,
        description="batch_style=merged 时的合并 JSON；separate 模式下为 null",
    )
    output_path: Optional[str] = Field(
        default=None,
        description="batch_style=merged 且 save_output=true 时的合并文件路径",
    )
    output_paths: list[str] = Field(
        default_factory=list,
        description="batch_style=separate 且 save_output=true 时各文件 JSON 路径（与 results 顺序对应）",
    )
