#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."

echo "[1/3] Preparing Python environment..."
if [ ! -x ".venv/bin/python" ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -e .
fi

echo "[2/3] Starting local multimodal llama-server (Metal GPU on Apple Silicon)..."
LORA_ARGS=()
LATEST_LORA=$(find models/adapters -name '*.gguf' 2>/dev/null | head -n 1 || true)
if [ -n "$LATEST_LORA" ]; then
  LORA_ARGS=(--lora "$LATEST_LORA")
fi

LLAMA_BIN="${LLAMA_SERVER_BIN:-$(command -v llama-server || echo ./bin/llama-server)}"
if [ -x "$LLAMA_BIN" ]; then
  "$LLAMA_BIN" \
    -m models/Qwen3.5-4B-Q4_K_M.gguf \
    --mmproj models/mmproj-F16.gguf \
    "${LORA_ARGS[@]}" \
    --host 127.0.0.1 --port 8081 -c 8192 --cache-type-k q8_0 --cache-type-v q8_0 --flash-attn on --cache-reuse 256 --reasoning off --jinja \
    > models/llama_server.log 2>&1 &
  LLAMA_PID=$!
  trap 'kill $LLAMA_PID 2>/dev/null || true' EXIT
  sleep 2
else
  echo "NOTE: Install llama.cpp (brew install llama.cpp) or place llama-server in shadowbox/bin/."
fi

echo "[3/3] Opening Shadowbox Mission Control at http://127.0.0.1:8000 ..."
open http://127.0.0.1:8000 2>/dev/null || true
.venv/bin/python -m core.main
