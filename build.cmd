@echo off
chcp 65001 >nul
setlocal
title Alistar's Rhythm - build
cd /d "%~dp0"

echo ==========================================
echo   Alistar's Rhythm - Windows build
echo ==========================================
echo.

where npm >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js / npm not found.
  echo Install Node.js 20+ and try again.
  pause
  exit /b 1
)

if not exist "node_modules" (
  echo [1/2] Installing npm dependencies...
  call npm install
  if errorlevel 1 goto failed
)

tasklist /FI "IMAGENAME eq Alistar Rhythm.exe" 2>nul | find /I "Alistar Rhythm.exe" >nul
if not errorlevel 1 (
  echo.
  echo [ERROR] Alistar Rhythm is running.
  echo Close the game window before rebuilding, then run build.cmd again.
  pause
  exit /b 1
)

echo [2/2] Building Tauri release...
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
pause
exit /b 1
