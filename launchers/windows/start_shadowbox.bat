@echo off
setlocal
title Shadowbox (Apprentice AI v2.0) — Local Launcher
cd /d "%~dp0\..\.."

echo [1/3] Checking Python environment...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    .venv\Scripts\pip install -q -e .
)

echo [2/3] Starting local multimodal llama-server (Qwen3.5-4B + mmproj)...
set LORA_ARG=
for %%f in (models\adapters\v1\lora_gguf\*.gguf) do set LORA_ARG=--lora "%%f"

if exist "bin\llama-server.exe" (
    start "Shadowbox-LLM" /min bin\llama-server.exe ^
      -m models\Qwen3.5-4B-Q4_K_M.gguf ^
      --mmproj models\mmproj-F16.gguf ^
      %LORA_ARG% ^
      --host 127.0.0.1 --port 8081 -c 8192 --cache-type-k q8_0 --cache-type-v q8_0 --flash-attn on --cache-reuse 256 --reasoning off --jinja
) else (
    echo NOTE: Place llama-server.exe (from llama.cpp win-cuda or win-vulkan release) in shadowbox\bin\
)

echo [3/3] Launching Mission Control Dashboard at http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
.venv\Scripts\python.exe -m core.main
endlocal
