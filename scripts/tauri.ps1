param(
  [ValidateSet("dev", "build")]
  [string]$Command = "dev"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:CARGO_TARGET_DIR = Join-Path $env:TEMP "alistar-rhythm-target"

Set-Location $root
npx tauri $Command
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}

if ($Command -eq "build") {
  $target = Join-Path $env:CARGO_TARGET_DIR "release"
  $dest = Join-Path $root "release"
  New-Item -ItemType Directory -Force -Path $dest | Out-Null

  $portable = Join-Path $target "alistar-rhythm.exe"
  if (Test-Path $portable) {
    Copy-Item $portable (Join-Path $dest "Alistar Rhythm.exe") -Force
  }

  $installer = Get-ChildItem (Join-Path $target "bundle\nsis\*.exe") -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
  if ($installer) {
    Copy-Item $installer.FullName (Join-Path $dest "Alistar Rhythm Setup.exe") -Force
  }

  $loader = Join-Path $target "WebView2Loader.dll"
  if (Test-Path $loader) {
    Copy-Item $loader $dest -Force
  }

  Write-Host ""
  Write-Host "Release files: $dest" -ForegroundColor Green
}
