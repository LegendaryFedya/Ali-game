@echo off
chcp 65001 >nul
setlocal
title Alistar's Rhythm - build
cd /d "%~dp0"
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
for /d %%D in ("%LOCALAPPDATA%\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_*") do (
  if exist "%%~fD\mingw64\bin\dlltool.exe" set "PATH=%%~fD\mingw64\bin;%PATH%"
)

echo ==========================================
echo   Alistar's Rhythm - Windows build
echo ==========================================
echo.

where npm >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js / npm not found.
  echo Install Node.js 20+ with:
  echo   winget install --id OpenJS.NodeJS.LTS -e
  echo Then close this window and run build.cmd again.
  pause
  exit /b 1
)

where cargo >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Rust / cargo not found.
  echo Install Rust with:
  echo   winget install --id Rustlang.Rustup -e
  echo Then close this window and run build.cmd again.
  pause
  exit /b 1
)

rustup show active-toolchain > "%TEMP%\alistar-toolchain.txt" 2>nul
find /I "gnu" "%TEMP%\alistar-toolchain.txt" >nul 2>nul
if not errorlevel 1 (
  where dlltool >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] GNU toolchain is active, but dlltool.exe was not found.
    echo Install MinGW/WinLibs:
    echo   winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e
    echo Then close this window and run build.cmd again.
    pause
    exit /b 1
  )
)

if not exist "node_modules" (
  echo [1/3] Installing npm dependencies...
  call npm install
  if errorlevel 1 goto failed
)

echo [2/3] Checking Rust project...
cargo metadata --format-version 1 --manifest-path "src-tauri\Cargo.toml" --no-deps >nul 2>nul
if errorlevel 1 (
  echo [ERROR] cargo metadata failed.
  echo Run this to see the details:
  echo   cargo metadata --format-version 1 --manifest-path "src-tauri\Cargo.toml" --no-deps
  echo Also check: rustup show
  pause
  exit /b 1
)

tasklist /FI "IMAGENAME eq Alistar Rhythm.exe" 2>nul | find /I "Alistar Rhythm.exe" >nul
if not errorlevel 1 (
  echo.
  echo [ERROR] Alistar Rhythm is running.
  echo Close the game window before rebuilding, then run build.cmd again.
  pause
  exit /b 1
)

echo [3/3] Building Tauri release...
call npm run app:build
if errorlevel 1 goto failed

echo.
echo Done. Release files are in:
echo   %~dp0release
echo.
start "" explorer "%~dp0release"
pause
exit /b 0

:failed
echo.
echo [ERROR] Build failed. See the messages above.
echo.
echo If the log says "link.exe not found", that is the MSVC linker.
echo Option A - install Visual C++ Build Tools:
echo   winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
echo.
echo Option B - use the GNU toolchain (smaller, this project was built with it):
echo   winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e
echo   rustup override set stable-x86_64-pc-windows-gnu
echo.
echo If the log says "dlltool.exe not found", install MinGW/WinLibs:
echo   winget install --id BrechtSanders.WinLibs.POSIX.UCRT -e
echo.
echo After installing, close this window and run build.cmd again.
echo.
pause
exit /b 1
