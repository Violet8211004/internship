#Requires -Version 5.1
<#
.SYNOPSIS
  方式 B：本地构建 rules-first CPU 镜像并打包离线部署包。
#>
param(
    [switch] $SkipBuild,
    [switch] $Zip,
    [string] $OutputName = ""
)

$ErrorActionPreference = "Stop"

$OfflineDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $OfflineDir "..\..\..")
$TemplatesDir = Join-Path $OfflineDir "templates"
$ScriptsDir = Join-Path $OfflineDir "scripts"
$DistRoot = Join-Path $OfflineDir "dist"
$RulesDir = Join-Path $RepoRoot "report_extractor\deploy\rules-first"

$ImageName = "report-extractor:rules"
$ImageFile = "report-extractor-rules.tar"

if (-not $OutputName) {
    $OutputName = "report-extractor-rules-bundle-$(Get-Date -Format 'yyyyMMdd-HHmm')"
}
$BundleDir = Join-Path $DistRoot $OutputName

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "未找到 docker 命令"
}

Write-Host "`n==> 仓库根: $RepoRoot" -ForegroundColor Cyan

if (-not $SkipBuild) {
    Write-Host "==> docker build $ImageName" -ForegroundColor Cyan
    Push-Location $RepoRoot
    try {
        docker build -f report_extractor/deploy/rules-first/Dockerfile -t $ImageName .
        if ($LASTEXITCODE -ne 0) { throw "build failed" }
    } finally { Pop-Location }
}

if (Test-Path $BundleDir) { Remove-Item -Recurse -Force $BundleDir }
New-Item -ItemType Directory -Force -Path $BundleDir, `
    (Join-Path $BundleDir "image"), `
    (Join-Path $BundleDir "data\outputs"), `
    (Join-Path $BundleDir "data\parsed"), `
    (Join-Path $BundleDir "scripts") | Out-Null

Write-Host "==> docker save" -ForegroundColor Cyan
docker save $ImageName -o (Join-Path $BundleDir "image\$ImageFile")

Copy-Item (Join-Path $TemplatesDir "docker-compose.rules.yml") (Join-Path $BundleDir "docker-compose.yml")
Copy-Item (Join-Path $TemplatesDir "env.rules.example") (Join-Path $BundleDir ".env.example")
Copy-Item (Join-Path $ScriptsDir "load_and_run_rules.sh") (Join-Path $BundleDir "scripts\load_and_run.sh")
Copy-Item (Join-Path $RulesDir "scripts\smoke_test.sh") (Join-Path $BundleDir "scripts\")

@"
# rules-first 离线包

``````bash
chmod +x scripts/load_and_run.sh
./scripts/load_and_run.sh
``````
"@ | Set-Content (Join-Path $BundleDir "README_OFFLINE.md") -Encoding UTF8

if ($Zip) {
    Compress-Archive -Path $BundleDir -DestinationPath "$BundleDir.zip" -Force
}

Write-Host "`nOK: $BundleDir" -ForegroundColor Green
