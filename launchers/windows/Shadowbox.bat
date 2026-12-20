@echo off
setlocal enabledelayedexpansion
title Shadowbox Studio V1.0 — Apprentice AI

:: Navigate to repo root (two levels up from launchers\windows\)
cd /d "%~dp0..\.."

echo ============================================================
echo   SHADOWBOX STUDIO V1.0 (Apprentice AI) — Windows Launcher
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.10+ is required. Install from https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating isolated Python virtual environment...
    python -m venv .venv
    .venv\Scripts\python.exe -m pip install --upgrade pip >nul
    echo [2/3] Installing Shadowbox Studio dependencies...
    .venv\Scripts\pip.exe install -r requirements.txt
)

if not exist "models\Qwen3.5-4B-Q4_K_M.gguf" (
    echo [3/3] First-run auto-provisioning: downloading llama.cpp + Qwen3.5-4B + mmproj...
    .venv\Scripts\python.exe shadowbox_cli.py setup
)

echo Launching Shadowbox Studio V1.0 native window...
.venv\Scripts\python.exe shadowbox_cli.py up
if errorlevel 1 pause
