# 打包 Windows 绿色版：exe + 内置 adb，输出 zip 到 dist\release\
# 用法：powershell -ExecutionPolicy Bypass -File build_exe.ps1
param(
    [string]$Python = 'D:\Programs\miniconda3\envs\py312\python.exe',
    [string]$Version = 'v0.1.0'
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

if (-not (Test-Path -LiteralPath $Python)) { $Python = 'python' }

Write-Host "== 1/4 PyInstaller 打包 ==" -ForegroundColor Cyan
& $Python -m PyInstaller --noconfirm --clean --windowed --name AndroidGamesaves `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtCharts `
    --exclude-module PySide6.QtDataVisualization `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQml `
    --exclude-module tkinter `
    main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败" }

Write-Host "== 2/4 补 conda 的 sqlite3.dll ==" -ForegroundColor Cyan
# conda 版 Python 的 _sqlite3.pyd 依赖 Library\bin\sqlite3.dll，
# PyInstaller 只收 pyd 不收这个 dll，不打进去 exe 会 ImportError 直接退出。
$envRoot = Split-Path -Parent $Python
$sqlite = Join-Path $envRoot 'Library\bin\sqlite3.dll'
if (Test-Path -LiteralPath $sqlite) {
    Copy-Item -LiteralPath $sqlite -Destination 'dist\AndroidGamesaves\_internal\sqlite3.dll' -Force
    Write-Host "已补入 sqlite3.dll"
}
else {
    Write-Host "未找到 sqlite3.dll，若 exe 启动即退出请检查此项" -ForegroundColor Yellow
}

Write-Host "== 3/4 组装绿色包 ==" -ForegroundColor Cyan
$name = "Android-Gamesaves-$Version-win64"
$rel = Join-Path $root "dist\release\$name"
if (Test-Path -LiteralPath $rel) { Remove-Item -LiteralPath $rel -Recurse -Force }
New-Item -ItemType Directory -Force -Path $rel | Out-Null

Copy-Item -Path 'dist\AndroidGamesaves\*' -Destination $rel -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root 'README.md') -Destination $rel -Force

$adbDir = Join-Path $root 'tools\adb\platform-tools'
if (Test-Path -LiteralPath $adbDir) {
    New-Item -ItemType Directory -Force -Path (Join-Path $rel 'tools\adb') | Out-Null
    Copy-Item -Path $adbDir -Destination (Join-Path $rel 'tools\adb') -Recurse -Force
    Write-Host "已内置 adb"
}
else {
    Write-Host "未找到 tools/adb，先运行 setup_adb.ps1（打包出的包将不含 adb）" -ForegroundColor Yellow
}

Write-Host "== 4/4 压缩 ==" -ForegroundColor Cyan
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = Join-Path $root "dist\release\$name.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $rel, $zip, [System.IO.Compression.CompressionLevel]::Optimal, $true)

$mb = [math]::Round((Get-Item -LiteralPath $zip).Length / 1MB, 1)
Write-Host "完成：$zip（$mb MB）" -ForegroundColor Green
