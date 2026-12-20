# Shadowbox (Codename: Apprentice AI v2.0)

**Multimodal Symbiotic Local Coding Agent — Working Proof-of-Concept Prototype**

> *"Pay once for cloud intelligence, keep it locally forever."*

Shadowbox pairs a compact, natively multimodal local model (**`Qwen3.5-4B-Q4_K_M`** + **`mmproj-F16`** vision projector + a **`58.2 MB`** Colab-forged harness LoRA adapter, ~3.26 GB on disk, `5.04 GB` idle RAM / `11.24 GB` peak under full headless Chromium + recording) with a strict symbiotic harness that **sees what it builds**, **shadows stronger frontier agents**, **compiles reusable procedural skills + word-capped tactical experiences**, and exports sanitized batches to **Google Colab** to forge tiny swappable LoRA adapters (`.gguf`).

---

## Architecture Overview (5 Engineering Laws)

1. **Never Code Blind (`core/browser_env.py`, `core/tools.py`):** Every UI/game task is opened in an isolated headless Chromium workspace (`browser_open`, `browser_inspect_dom`, `browser_interact`, `browser_screenshot`) and blocked at the `finish_task` Quality Gate until static syntax passes, `console.error == 0`, `pageerror == 0`, and non-blank visual rendering is confirmed.
2. **Hybrid Grounding (`core/visual_buffer.py`):** Exact DOM/a11y tree + source files for low-latency code edits (`apply_diff`), paired with a **Rolling Visual Buffer** (strictly `<= 2` active `1024×576` JPEG frames; older screenshots evicted to compact text summary tuples).
3. **Dual-Stream XSkill Memory (`memory/schema.sql`, `core/router.py`):** SQLite WAL + FTS5 separating git-versioned procedural **`skills/`** (top-5 progressive disclosure) from word-capped **`experiences`** (`<= 45 words`).
4. **Zero Unverified Writes & Anti-Poisoning (`core/security_gate.py`, `core/scrubber.py`):** AST/regex/`node --check` security scanner blocks malicious `eval()`, `os.system()`, `shell=True`, and external CDN/fetch calls before skill promotion; atomic `apply_diff` syntax rollback prevents broken writes; privacy scrubber strips API keys, emails, IPs, and local paths before cloud escalation or dataset export.
5. **Bounded Growth — Distill & Shred (`core/garbage_collector.py`):** Laplace-smoothed `net_value_score` decay, automatic Git rollback of regressing skills, raw queue/screenshot shredding, and a `< 500 MB` disk ceiling.

---

## Repository Layout

```text
shadowbox/
├── config.yaml                  # Backbone, forged LoRA path, memory caps, visual buffer, recorder
├── interfaces/                  # Abstract ABCs (InferenceBackend, BrowserController, SandboxBackend)
├── core/                        # envelope, llama_backend, visual_buffer, browser_env, sandbox_env,
│                                # tools, router, executor, scrubber, teacher, security_gate,
│                                # contrastive_compiler, garbage_collector, idle_worker, recorder, main
├── observer/                    # Fail-open IDE hook (Claude Code / Codex / Antigravity) + git watcher
├── memory/                      # schema.sql (9 tables + FTS5), db.py, git-versioned skills/, exports/
├── colab/                       # train_on_colab.ipynb + train_pipeline.py + schema_validator.py
│                                # + generate_harness_dataset.py (300 zero-leakage harness sessions)
├── bench/                       # SHA-256 locked Task X + Shadow A/B/C + Retain 1/2 + oracle_grader.py
├── scripts/                     # 01_cold_bench -> 04b_retention_bench + run_showcase.py + sync_to_drive.py
├── dashboard/                   # 1280x720 dark-mode SSE Mission Control UI
└── launchers/                   # One-click Windows (.bat) & macOS (.command) consumer launchers
```

---

## Quickstart (Local Consumer Hardware — Windows / macOS / Linux)

### 1. Download `Qwen3.5-4B` Base Weights + Vision Projector (~3.2 GB total)
Place both files in `shadowbox/models/`:
- [`Qwen3.5-4B-Q4_K_M.gguf`](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf) (2.55 GB)
- [`mmproj-F16.gguf`](https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/mmproj-F16.gguf) (642 MB)

### 2. Forge or Update a Swappable LoRA Adapter on Google Colab (L4 / A100 GPU)
Colab is used **only to create/update the model's LoRA weights** — never to host the app:
1. Open `colab/train_on_colab.ipynb` in Google Colab.
2. Select **Runtime → Change runtime type → L4 or A100 GPU**.
3. Pick `STAGE = "v1_harness"` (initial harness bootstrap) or `"v2_learned"` (incorporating Shadow A/B/C distilled traces) and click **Runtime → Run all**. The notebook mounts Google Drive, validates 100% ActionEnvelope JSON schema compliance, mixes 25% Golden Anchors, runs Unsloth packed-GGUF LoRA training on `Qwen3.5-4B` with 15-step auto-resume checkpoints, and exports a ~58 MB `.gguf` LoRA adapter to `shadowbox/models/adapters/<STAGE>/lora_gguf/`.
4. Drop `Qwen3.5-4B-GGUF-lora-f16.gguf` into `shadowbox/models/adapters/v1_harness/lora_gguf/` (already wired in `config.yaml`).

### 3. Optional: Configure Frontier Cloud Teacher API (Google AI Studio / OpenRouter / Groq)
```bash
export GEMINI_API_KEY="your-google-ai-studio-key"
# Or set teacher.provider to openrouter/groq in config.yaml
```

### 4. Launch Locally in One Command
- **Windows:** Double-click `launchers/windows/start_shadowbox.bat`
- **macOS (Apple Silicon Metal):** Double-click `launchers/mac/start_shadowbox.command`
- **Linux / CLI:**
  ```bash
  python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
  .venv/bin/pytest -v
  .venv/bin/python scripts/run_showcase.py --trials 2 --reset-db
  ```

---

## Verified Proof-of-Concept Results (Held-Out Task X: *Neon Brick Breaker*)

All runs executed locally with our Colab-forged `58.2 MB` harness LoRA (`Qwen3.5-4B-GGUF-lora-f16.gguf`, 400 Qwen3.5 hybrid Gated DeltaNet + Attention tensors, trained on NVIDIA L4 to `loss=0.0007654`) under a **SHA-256 locked benchmark suite (`7/7 INTACT`)** where Task X was never exposed during LoRA bootstrap or Shadow Capture:

| Metric | Act 1: Cold Baseline (0 skills, 0 exp) | Act 4: Learned Rematch (Dual-Stream XSkill) | Delta |
| :--- | :---: | :---: | :---: |
| **Harness Quality Gate Pass** | `0/2` | `2/2` | `+2` (`0% → 100%`) |
| **Multimodal Vision Frames Used** | `0` | `2` | `+2` |
| **Playwright Oracle Avg Score** | `0.775` | `0.900` | `+0.125` |
| **Perfect `1.000` Oracle Trials** | `0/2` | `1/2` | `+1` |
| **`pause_and_restart` / `local_storage` / `responsive_mobile`** | `0/2` (`410px` mobile overflow) | `2/2` (`0px` overflow) | `0% → 100%` |
| **Peak App+Model+Browser RAM** | `5.66 GB` | `11.24 GB` | `< 12.00 GB envelope` |
| **Memory Disk Footprint (Post-Shred)** | `0.00 MB` | `0.218 MB` | `< 500 MB cap` |

- **Trial 1 Learned:** `1.000 / 1.000` PASS (9/9 Oracle checks green, 0 console/page errors, live vision verification).
- **Trial 2 Learned:** `0.800` (8/9 checks green, vibrant brick grid + paddle + bouncing ball; 1 minor runtime error: `Cannot read properties of undefined (reading 'beep')`).
- **Retention Checks (Act 4b — honest baseline):** `retain_1_python_cli` passed syntax + 3/3 pytest (`0.600`, missed strict JSON stdout quoting); `retain_2_web_form` passed static, dark mode, and 0 errors (`0.550`, missed localStorage draft/submission). Neither suffered skill contamination from `canvas-arcade-engine`.
- **Recorded Proof Artifacts:** Full breakdown in `bench/results/BENCHMARK_REPORT.md`, continuous 64m 54s `1280×720` Mission Control recording in `bench/results/demo_raw/full_uncut_demo.mp4` (`23.55 MB`), 7 Playwright `.webm` highlight clips in `bench/results/demo_clips/`, and before/after visual proof screenshots in `bench/results/*_proof.png`.
