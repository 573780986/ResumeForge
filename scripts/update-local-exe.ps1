# SPDX-License-Identifier: Apache-2.0
# 一键把仓库里最新的前端与后端源码同步到本机「exe 安装版」，不用重新打包/重装。
# 覆盖范围：frontend/dist、backend/app、backend/migrations（exe payload 下都是纯文件，可直接替换）。
# 用户数据在 %APPDATA%\ResumeForge\data，不在这里，不会被碰。
# 用法：双击 update-local.cmd，或 powershell -ExecutionPolicy Bypass -File scripts/update-local-exe.ps1
param(
    [string]$ExeRoot  = "D:\AppData\ResumeForge",
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
function Info($m) { Write-Host "[更新] $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "[完成] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "[注意] $m" -ForegroundColor Yellow }
function Fail($m) { Write-Host "[失败] $m" -ForegroundColor Red; exit 1 }

$Payload      = Join-Path $ExeRoot "resources\payload"
$ExeFrontend  = Join-Path $Payload "frontend\dist"
$ExeBackend   = Join-Path $Payload "backend"
$ExeMigrations= Join-Path $ExeBackend "migrations"
$RepoFrontend = Join-Path $RepoRoot "frontend"
$RepoBackend  = Join-Path $RepoRoot "backend"

if (-not (Test-Path $Payload))       { Fail "找不到 exe payload：$Payload（-ExeRoot 指对了吗？）" }
if (-not (Test-Path $ExeFrontend))   { Fail "找不到 exe 前端 dist：$ExeFrontend" }
if (-not (Test-Path $ExeBackend))    { Fail "找不到 exe 后端：$ExeBackend" }
if (-not (Test-Path $RepoFrontend))  { Fail "找不到仓库 frontend：$RepoFrontend" }
if (-not (Test-Path $RepoBackend))   { Fail "找不到仓库 backend：$RepoBackend" }

$running = @(Get-Process -Name "ResumeForge" -ErrorAction SilentlyContinue)
if ($running.Count -gt 0) {
    Warn "检测到 ResumeForge 正在运行（PID: $($running.Id -join ', ')）。"
    Warn "请先从托盘/窗口完全退出它，再重新运行本脚本。"
    Fail "应用在运行中，已中止（避免更新到一半文件被占用）。"
}

if (-not $SkipBuild) {
    Info "构建前端（corepack pnpm run build）..."
    Push-Location $RepoFrontend
    try {
        & corepack pnpm run build
        if ($LASTEXITCODE -ne 0) { throw "前端构建失败（exit $LASTEXITCODE）" }
    } finally { Pop-Location }
    Ok "前端构建完成"
} else {
    Warn "已跳过前端构建（-SkipBuild）；将直接同步现有 frontend/dist"
}
if (-not (Test-Path (Join-Path $RepoFrontend "dist\index.html"))) {
    Fail "frontend/dist 不存在或不完整，无法同步"
}

$stamp  = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = Join-Path $ExeRoot "manual-backups\update-$stamp"
New-Item -ItemType Directory -Force -Path $backup | Out-Null
Info "备份当前 exe 文件到：$backup"
robocopy $ExeFrontend (Join-Path $backup "frontend-dist") /MIR /NFL /NDL /NJH /NJS /NP | Out-Null
robocopy (Join-Path $ExeBackend "app") (Join-Path $backup "backend-app") /MIR /NFL /NDL /NJH /NJS /NP /XD __pycache__ | Out-Null
Get-ChildItem (Join-Path $ExeRoot "manual-backups") -Directory -ErrorAction SilentlyContinue |
    Sort-Object Name -Descending | Select-Object -Skip 5 |
    ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }

function Sync($src, $dst, $label) {
    if (-not (Test-Path $dst)) { New-Item -ItemType Directory -Force -Path $dst | Out-Null }
    Info "同步 $label ..."
    robocopy $src $dst /MIR /NFL /NDL /NJH /NJS /NP /XD __pycache__ /XF *.pyc | Out-Null
    $code = $LASTEXITCODE
    if ($code -ge 8) { Fail "$label 同步失败（robocopy exit $code）" }
    Ok "$label 同步完成"
}

Sync (Join-Path $RepoFrontend "dist") $ExeFrontend "前端 dist"
Sync (Join-Path $RepoBackend "app")   (Join-Path $ExeBackend "app") "后端 app"
Sync (Join-Path $RepoBackend "migrations") $ExeMigrations "后端 migrations"

Write-Host ""
Ok "全部更新完成。"
Info "现在重新打开 ResumeForge.exe 即可（数据库会在启动时自动升级到最新迁移版本）。"
Info "如需回滚：把 $backup 里的内容拷回对应位置即可。"
