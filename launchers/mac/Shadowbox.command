#!/bin/bash
# Shadowbox Studio V1.0 — Double-Clickable macOS Launcher (Apple Silicon Metal + Intel)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO_ROOT"

echo "============================================================"
echo "  SHADOWBOX STUDIO V1.0 (Apprentice AI) — macOS Launcher"
echo "============================================================"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[ERROR] Python 3.10+ is required. Install via Homebrew: brew install python"
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/3] Creating isolated Python virtual environment..."
  "$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  echo "[2/3] Installing Shadowbox Studio dependencies..."
  .venv/bin/pip install -r requirements.txt
fi

if [ ! -f "models/Qwen3.5-4B-Q4_K_M.gguf" ]; then
  echo "[3/3] First-run auto-provisioning: downloading Apple Silicon Metal llama.cpp + Qwen3.5-4B + mmproj..."
  .venv/bin/python shadowbox_cli.py setup
fi

echo "Launching Shadowbox Studio V1.0 native app window..."
exec .venv/bin/python shadowbox_cli.py up
