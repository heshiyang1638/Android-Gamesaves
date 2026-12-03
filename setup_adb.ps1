# 下载官方 platform-tools 到 tools\adb\platform-tools\
# 只写入本项目目录，不动系统目录。
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$dest = Join-Path $root 'tools\adb'
$adb  = Join-Path $dest 'platform-tools\adb.exe'

if (Test-Path -LiteralPath $adb) {
    Write-Host "adb 已存在：$adb" -ForegroundColor Green
    & $adb version
    exit 0
}

New-Item -ItemType Directory -Force -Path $dest | Out-Null
$zip = Join-Path $dest 'platform-tools.zip'
$url = 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip'

Write-Host "正在下载 platform-tools（约 8 MB）..."
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing

Write-Host "正在解压..."
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::ExtractToDirectory($zip, $dest, $true)
Remove-Item -LiteralPath $zip -Force

if (Test-Path -LiteralPath $adb) {
    Write-Host "完成：$adb" -ForegroundColor Green
    & $adb version
} else {
    Write-Host "解压完成但没找到 adb.exe，请检查 $dest" -ForegroundColor Yellow
    exit 1
}
