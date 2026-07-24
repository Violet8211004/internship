#Requires -Version 5.1
<#
.SYNOPSIS
  方式 B：本地构建 GPU 完整版镜像，打包为可拷到服务器的离线部署包。

.DESCRIPTION
  1. docker build 生成 report-extractor:lora-gpu
  2. docker save 导出 tar
  3. 组装 models / compose / 脚本 到 dist/ 目录
  4. 可选压缩为 zip

.EXAMPLE
  cd f:\internship5.23\report_extractor\deploy\offline
  .\pack-lora-gpu.ps1

.EXAMPLE
  .\pack-lora-gpu.ps1 -SkipBuild    # 镜像已构建，只重新打包
  .\pack-lora-gpu.ps1 -Zip          # 额外生成 zip
#>
param(
    [switch] $SkipBuild,
    [switch] $Zip,
    [string] $OutputName = ""
)

$ErrorActionPreference = "Stop"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

$OfflineDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $OfflineDir "..\..\..")
$DeployDir = Join-Path $RepoRoot "report_extractor\deploy"
$LoraGpuDir = Join-Path $DeployDir "lora-gpu"
$TemplatesDir = Join-Path $OfflineDir "templates"
$ScriptsDir = Join-Path $OfflineDir "scripts"
$DistRoot = Join-Path $OfflineDir "dist"

$ImageName = "report-extractor:lora-gpu"
$ImageFile = "report-extractor-lora-gpu.tar"

if (-not $OutputName) {
    $OutputName = "report-extractor-lora-gpu-bundle-$(Get-Date -Format 'yyyyMMdd-HHmm')"
}
$BundleDir = Join-Path $DistRoot $OutputName

# --- 检查 Docker ---
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "未找到 docker 命令，请先安装 Docker Desktop 并确保已启动。"
}

Write-Step "仓库根目录: $RepoRoot"

# --- 构建镜像 ---
if (-not $SkipBuild) {
    Write-Step "构建镜像 $ImageName（首次可能 10–30 分钟，需下载 CUDA 基础镜像）"
    Push-Location $RepoRoot
    try {
        docker build `
            -f report_extractor/deploy/lora-gpu/Dockerfile `
            -t $ImageName `
            .
        if ($LASTEXITCODE -ne 0) { throw "docker build 失败" }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Step "跳过构建 (-SkipBuild)"
    docker image inspect $ImageName 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "本地不存在镜像 $ImageName，请先去掉 -SkipBuild 构建一次"
    }
}

# --- 准备离线包目录 ---
Write-Step "组装离线包: $BundleDir"
if (Test-Path $BundleDir) { Remove-Item -Recurse -Force $BundleDir }
New-Item -ItemType Directory -Force -Path $BundleDir, `
    (Join-Path $BundleDir "image"), `
    (Join-Path $BundleDir "models\lora_scenario_extractor"), `
    (Join-Path $BundleDir "models\base_model"), `
    (Join-Path $BundleDir "data\outputs"), `
    (Join-Path $BundleDir "data\parsed"), `
    (Join-Path $BundleDir "scripts") | Out-Null

# --- 导出镜像 ---
Write-Step "导出镜像到 image\$ImageFile（体积较大，请耐心等待）"
$TarPath = Join-Path $BundleDir "image\$ImageFile"
docker save $ImageName -o $TarPath
if ($LASTEXITCODE -ne 0) { throw "docker save 失败" }

$TarSizeMB = [math]::Round((Get-Item $TarPath).Length / 1MB, 1)
Write-Host "    镜像大小: ${TarSizeMB} MB"

# --- 复制配置与脚本 ---
Copy-Item (Join-Path $TemplatesDir "docker-compose.lora-gpu.yml") (Join-Path $BundleDir "docker-compose.yml")
Copy-Item (Join-Path $TemplatesDir "env.lora-gpu.example") (Join-Path $BundleDir ".env.example")

Copy-Item (Join-Path $ScriptsDir "load_and_run.sh") (Join-Path $BundleDir "scripts\")
Copy-Item (Join-Path $ScriptsDir "prepare_lora_adapter.sh") (Join-Path $BundleDir "scripts\")
Copy-Item (Join-Path $LoraGpuDir "scripts\check_gpu.sh") (Join-Path $BundleDir "scripts\")
Copy-Item (Join-Path $LoraGpuDir "scripts\smoke_test.sh") (Join-Path $BundleDir "scripts\")

# --- 复制 LoRA 权重 ---
$LoraSrc = Join-Path $RepoRoot "report_extractor\models\lora_scenario_extractor"
if (Test-Path $LoraSrc) {
    Write-Step "复制 LoRA 适配器"
    Copy-Item -Path "$LoraSrc\*" -Destination (Join-Path $BundleDir "models\lora_scenario_extractor") -Recurse -Force
}
else {
    Write-Warning "未找到 LoRA 目录: $LoraSrc — 请手动放入 models/lora_scenario_extractor/"
}

# 尝试从 checkpoint 补全 adapter_model
$LoraDest = Join-Path $BundleDir "models\lora_scenario_extractor"
$HasAdapter = (Test-Path (Join-Path $LoraDest "adapter_model.safetensors")) -or `
                (Test-Path (Join-Path $LoraDest "adapter_model.bin"))
if (-not $HasAdapter) {
    $Checkpoints = Get-ChildItem -Path $LoraDest -Directory -Filter "checkpoint-*" -ErrorAction SilentlyContinue |
        ForEach-Object {
            if ($_.Name -match 'checkpoint-(\d+)$') {
                [PSCustomObject]@{ Dir = $_; Num = [int]$Matches[1] }
            }
        } | Sort-Object Num -Descending
    if ($Checkpoints) {
        $Latest = $Checkpoints[0].Dir.FullName
        Write-Host "    从 $Latest 复制 adapter 到根目录"
        foreach ($f in @("adapter_model.safetensors", "adapter_model.bin", "adapter_config.json")) {
            $src = Join-Path $Latest $f
            if (Test-Path $src) { Copy-Item $src $LoraDest -Force }
        }
    }
    else {
        Write-Warning "LoRA 目录缺少 adapter_model.safetensors，服务器上需手动准备或运行 prepare_lora_adapter.sh"
    }
}

# --- 可选：复制本地基座模型 ---
$BaseSrc = Join-Path $RepoRoot "report_extractor\models\base_model"
if (Test-Path $BaseSrc) {
    $BaseFiles = Get-ChildItem $BaseSrc -File -ErrorAction SilentlyContinue
    if ($BaseFiles.Count -gt 0) {
        Write-Step "复制本地基座模型 models/base_model"
        Copy-Item -Path "$BaseSrc\*" -Destination (Join-Path $BundleDir "models\base_model") -Recurse -Force
        # 包内已有基座，默认启用本地路径
        $EnvExample = Join-Path $BundleDir ".env.example"
        $envLines = Get-Content $EnvExample
        $envLines = $envLines | ForEach-Object {
            if ($_ -match '^REPORT_EXTRACTOR_LORA_BASE_MODEL=') {
                'REPORT_EXTRACTOR_LORA_BASE_MODEL=/app/models/base_model'
            } else { $_ }
        }
        Set-Content -Path $EnvExample -Value $envLines -Encoding UTF8
    }
}

# --- README ---
$Readme = @"
# 报告抽取服务 — GPU LoRA 离线部署包（方式 B）

本目录由 ``pack-lora-gpu.ps1`` 生成，**服务器无需源码、无需 build**。

## 服务器要求

- Linux + Docker 24+
- NVIDIA 驱动 + **NVIDIA Container Toolkit**
- GPU 显存 ≥ 8 GB

## 一键启动

``````bash
cd /path/to/$OutputName
chmod +x scripts/*.sh
./scripts/load_and_run.sh
``````

或分步：

``````bash
docker load -i image/$ImageFile
cp .env.example .env
# 若 models/base_model 已有文件，编辑 .env 取消 REPORT_EXTRACTOR_LORA_BASE_MODEL 注释
docker compose up -d
./scripts/smoke_test.sh http://127.0.0.1:8000
``````

## 目录说明

| 路径 | 说明 |
|------|------|
| image/$ImageFile | Docker 镜像（``docker load`` 导入） |
| docker-compose.yml | 启动配置（无 build） |
| models/lora_scenario_extractor/ | LoRA 权重（挂载进容器） |
| models/base_model/ | 可选本地基座（有则免联网下载） |
| data/outputs, data/parsed | 抽取结果持久化 |

## 接口

- 健康检查: ``GET /health``（``lora_preloaded: true`` 表示加载完成）
- 抽取: ``POST /api/v1/extract``，``mode=lora`` 或 ``mode=rules``
- 文档: ``/docs``

打包时间: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
镜像: $ImageName (${TarSizeMB} MB)
"@
Set-Content -Path (Join-Path $BundleDir "README_OFFLINE.md") -Value $Readme -Encoding UTF8

# --- 可选 zip ---
if ($Zip) {
    Write-Step "压缩为 zip"
    $ZipPath = "$BundleDir.zip"
    if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
    Compress-Archive -Path $BundleDir -DestinationPath $ZipPath
    $ZipSizeMB = [math]::Round((Get-Item $ZipPath).Length / 1MB, 1)
    Write-Host "    $ZipPath (${ZipSizeMB} MB)"
}

Write-Step "完成"
Write-Host @"

离线包已生成:
  $BundleDir

发给服务器的内容:
  整个文件夹 ``$OutputName``（或 zip）

服务器上执行:
  ./scripts/load_and_run.sh

"@ -ForegroundColor Green
