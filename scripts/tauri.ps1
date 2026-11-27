param(
  [ValidateSet("dev", "build")]
  [string]$Command = "dev"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:CARGO_TARGET_DIR = Join-Path $env:TEMP "alistar-rhythm-target"
$cargoBin = if ($env:CARGO_HOME) { Join-Path $env:CARGO_HOME "bin" } else { Join-Path $env:USERPROFILE ".cargo\bin" }
$env:PATH = "$cargoBin;$env:PATH"

$winlibsRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
$winlibs = Get-ChildItem $winlibsRoot -Directory -Filter "BrechtSanders.WinLibs.POSIX.UCRT_*" -ErrorAction SilentlyContinue |
  Select-Object -First 1
if ($winlibs) {
  $env:PATH = (Join-Path $winlibs.FullName "mingw64\bin") + ";" + $env:PATH
}

if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
  Write-Host "Rust / cargo not found. Install:" -ForegroundColor Red
  Write-Host "  winget install --id Rustlang.Rustup -e"
  Write-Host "Then reopen the terminal."
  exit 1
}

$toolchain = ""
try {
  $toolchain = (& rustup show active-toolchain 2>$null) -join " "
} catch {
  $toolchain = ""
}
if ($toolchain -match "gnu" -and -not (Get-Command dlltool -ErrorAction SilentlyContinue)) {
  Write-Host "GNU toolchain is active, but dlltool.exe was not found." -ForegroundColor Red
  Write-Host "Install MinGW/WinLibs:"
  Write-Host "  winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e"
  Write-Host "Then reopen the terminal."
  exit 1
}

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
