# Shadowbox Studio V1.0 (Codename: Apprentice AI)

**Cross-Platform Local Multimodal Coding Agent & Long-Horizon Multi-Module Studio (Windows · macOS · Linux)**

> *"Pay once for cloud intelligence, keep it locally forever."*

Shadowbox pairs a compact, natively multimodal local model (**`Qwen3.5-4B-Q4_K_M`** + **`mmproj-F16`** vision projector + a **`58.2 MB`** Colab-forged harness LoRA adapter, ~3.26 GB on disk, running cleanly inside a `< 12 GB` consumer RAM envelope) with:
- A **Desktop-Grade Local Studio UI** (`studio/` — opens in a native frameless Chrome/Edge/Brave `--app=` window on Windows & macOS with zero Electron bloat),
- A **Long-Horizon Multi-Module Orchestrator** (`core/orchestrator.py`) capable of building, contract-testing, and surgically self-healing **150–325+ KB multi-module codebases** in O(1) active context,
- **Dual-Stream XSkill Memory** (git-versioned procedural/architectural skills + `<= 45`-word contrastive experiences), and
- **One-Click Google Colab LoRA Forging & GPU Benchmarking** (`colab/`).

---

## V1.0 Quickstart — Windows & macOS (Full Self-Contained Package)

### Windows 10 / 11 (NVIDIA CUDA / Vulkan / CPU)
1. **One-Command Installer + Desktop Shortcut (PowerShell):**
   ```powershell
   .\launchers\windows\install_windows.ps1
   ```
2. **Or Double-Click Directly:** `launchers\windows\Shadowbox.bat`
   - Auto-creates `.venv`, installs dependencies, auto-provisions prebuilt `llama.cpp` (CUDA/Vulkan/CPU) + `Qwen3.5-4B-Q4_K_M` + `mmproj-F16` + forged LoRA, starts the local engine, and opens **Shadowbox Studio V1.0** in a native frameless desktop window.

### macOS (Apple Silicon M1–M4 Metal / Intel)
1. **Double-Click Directly:** `launchers/mac/Shadowbox.command`
2. **Build Native `Shadowbox Studio.app` Bundle:**
   ```bash
   ./launchers/mac/build_macos_app.sh --install
   ```
   - Automatically enables Apple Silicon Metal GPU offload (`-ngl 99`) and opens **Shadowbox Studio V1.0** natively.

### Unified Cross-Platform CLI (`shadowbox_cli.py`)
```bash
python shadowbox_cli.py doctor                      # Hardware, GPU, RAM, models & Node.js readiness
python shadowbox_cli.py setup                       # Auto-provision llama.cpp + Qwen3.5-4B + mmproj + LoRA
python shadowbox_cli.py up                          # Launch local server + native Studio V1.0 window
python shadowbox_cli.py run "Build a Kanban app"    # Single-loop multimodal build with visual verification
python shadowbox_cli.py orchestrate "Build a 3D FPS" --mode local   # Multi-module O(1) long-horizon build
python shadowbox_cli.py dream                       # Contrastive Compile + Security Gate + Memory GC
```

### Optional: Frontier Cloud Teacher API (Gemini Helium / Hydrogen / OpenRouter / Groq)
```bash
export GEMINI_API_KEY="your-google-ai-studio-key"
```
Configured by default in `config.yaml` to **`gemini-helium`** with automatic fallback to **`gemini-4-hydrogen`** over Google's Bearer OpenAI-compatible endpoint (`generativelanguage.googleapis.com/v1beta/openai`).

---

## Architecture Overview (5 Engineering Laws + O(1) Long-Horizon Orchestration)

1. **Never Code Blind (`core/browser_env.py`, `core/tools.py`):** Every UI/game task is opened in headless Chromium (`browser_open`, `browser_inspect_dom`, `browser_interact`, `browser_screenshot`) and gated at `finish_task` on static syntax, interactive verification, non-blank visual rendering, and zero console/page errors.
2. **Hybrid Grounding (`core/visual_buffer.py`):** DOM/a11y tree + source edits paired with a Rolling Visual Buffer (`<= 2` active `1024×576` JPEG frames).
3. **O(1) Long-Horizon Multi-Module Orchestrator (`core/orchestrator.py`):** Decomposes large projects into modular specs (`CONTRACTS.md` + `ARCHITECTURE.json`), feeds only compact upstream API signatures into each module prompt, gates every module on `node --check` + isolated Node.js VM contract tests, checkpoints progress to disk & SQLite, bundles offline HTML, and runs surgical cross-module Playwright self-healing.
4. **Dual-Stream XSkill Memory (`memory/schema.sql`, `core/router.py`, `core/contrastive_compiler.py`):** Domain-agnostic Rule-of-Three compilation + 2-pass LCS parameterization separating git-versioned skills from `<= 45`-word action rules.
5. **Anti-Poisoning & Bounded Growth (`core/security_gate.py`, `core/scrubber.py`, `core/garbage_collector.py`):** AST/regex security scanner, PII/secret scrubber, Laplace decay, automatic Git rollback, and `< 500 MB` disk cap.

---

## Verified Benchmark Suite (All SHA-256 Locked & Visually Inspected)

| Benchmark | Complexity & Scope | Cold Baseline (Local 4B) | Post-Learning / Orchestrated | Key Proof Artifact |
| :--- | :--- | :---: | :---: | :--- |
| **1. Held-Out Task X (*Neon Brick Breaker*)** | HTML5 Canvas game, audio, pause/restart, mobile responsive (`LOCK_SHA256.json 7/7 INTACT`) | `0.775` (`0/2` gate, `410px` mobile overflow) | **`0.900`** (`2/2` gate, `1.000` Trial 1, `0px` overflow, `11.24 GB` peak RAM) | [`BENCHMARK_REPORT.md`](bench/results/BENCHMARK_REPORT.md), `full_uncut_demo.mp4` (`64m 54s`) |
| **2. Unseen Multi-View SaaS Issue & Sprint Tracker** | Multi-tab SPA, live SVG bar chart, CRUD + filter + `localStorage` reload + Dark/Light flip (learned from 2 unrelated websites) | `0.200` (`2/10` Playwright checks) | **`1.000`** (`10/10` PASS in 6 steps, `0` JS errors, `0px` mobile overflow) | [`HARD_WEB_REPORT.md`](bench/results/HARD_WEB_REPORT.md) |
| **3. 160+ KB 3D WebGL Voxel Arena FPS** | Zero-dependency WebGL1 3D engine: 4 arenas, 16 weapons/5 tabs, 8 skins, swept-AABB physics, headshot raycast, AI bots, viewmodel, Web Audio, 2D radar HUD | `0.100` (`1/10` FAIL, `4.2 KB` broken WebGL) | **`1.000`** (`10/10` PASS, **`325.1 KB`** across 16 verified modules, `331.8 KB` offline bundle; distilled `25` experiences + `16` SFT rows with **`0` copied templates**; 28-module `>=151 KB` local 4B spec + 8-min Colab GPU runner ready) | [`HARD_3D_SHOOTER_REPORT.md`](bench/results/HARD_3D_SHOOTER_REPORT.md), `full_3d_shooter_160kb_demo.mp4` (`100m`) |

---

## Repository Layout

```text
shadowbox/
├── shadowbox_cli.py             # V1.0 cross-platform CLI (doctor, setup, up, run, orchestrate, dream)
├── config.yaml                  # Qwen3.5-4B + LoRA + Gemini Helium/Hydrogen teacher + memory config
├── studio/                      # V1.0 Obsidian Desktop Studio UI (Build, Memory, Teacher, Models, Health)
├── dashboard/                   # Classic 1280x720 SSE Mission Control (/mission-control)
├── launchers/                   # Windows (.bat + PowerShell installer) & macOS (.command + .app builder)
├── core/                        # bootstrap, studio_api, orchestrator, executor, llama_backend, teacher,
│                                # browser_env, sandbox_env, tools, router, contrastive_compiler, gc, main
├── observer/                    # IDE PostToolUse hook + git workspace watcher
├── memory/                      # SQLite WAL + FTS5 ledger, git-versioned skills/, Colab SFT exports/
├── colab/                       # train_on_colab.ipynb (LoRA Forge) + Shadowbox_160KB_3D_GPU_Runner.ipynb
├── bench/                       # SHA-256 locked suite, Web App Oracle, 3D FPS WebGL Oracle, 16/28-mod specs
└── tests/                       # Full pytest suite (phase 1-4, dynamic compiler, orchestrator, bootstrap, studio UI)
```
