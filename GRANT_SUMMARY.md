# Shadowbox (Apprentice AI) — AI Grant Executive Summary & Technical Proof

> **"Pay once for cloud intelligence, keep it locally forever."**
> A consumer-hardware (`< 12 GB` RAM), natively multimodal local coding agent (`Qwen3.5-4B-Q4_K_M` + `mmproj-F16` + Colab-forged `58.2 MB` LoRA) that learns reusable architectural contracts, skills, and word-capped action experiences from stronger frontier models — and builds, verifies, and visually self-heals complex multi-module software locally on Windows & macOS.

---

## 1. The Problem & Scientific Hypothesis
Frontier coding models produce impressive results at high recurring API cost and privacy exposure, while compact 4B local models fail catastrophically on long-horizon coding tasks (e.g., **`0.100` / `4.2 KB` broken WebGL** on a 3D FPS, **`0.200`** on a multi-view SaaS web app) due to context exhaustion, blind code edits without runtime visual feedback, and lack of architectural decomposition.

**Shadowbox's Hypothesis:** By pairing a small post-trained multimodal 4B backbone with (a) **hybrid DOM + Rolling Visual Buffer (`mmproj`) grounding**, (b) **Dual-Stream XSkill Memory** (git-versioned skills + `<= 45`-word contrastive action experiences distilled via Rule-of-Three & 2-pass LCS), and (c) an **O(1)-context Long-Horizon Multi-Module Orchestrator** with per-module Node.js contract tests and surgical cross-module self-healing, a consumer laptop can retain frontier architectural mastery permanently offline.

---

## 2. Verified Empirical Results (SHA-256 Locked, Zero Hand-Edits)

All benchmark targets are SHA-256 locked (`bench/LOCK_SHA256.json` — `7/7 INTACT`) and verified by deterministic headless Playwright functional + visual oracles:

| Benchmark | Task Scope | Cold Baseline (`Qwen3.5-4B` + LoRA) | Post-Learning / Orchestrated | Evidence |
| :--- | :--- | :---: | :---: | :--- |
| **1. Held-Out Task X (*Neon Brick Breaker*)** | Offline HTML5 Canvas game, Web Audio, pause/restart, `localStorage`, mobile layout | `0.775` (`0/2` Gate, `410px` mobile overflow) | **`0.900`** (`2/2` Gate, `1.000` Trial 1, `0px` mobile overflow, `11.24 GB` peak RAM) | `bench/results/BENCHMARK_REPORT.md`, `full_uncut_demo.mp4` (`64m 54s`) |
| **2. Unseen Multi-View SaaS Issue Tracker** | Multi-view SPA, live SVG bar chart, CRUD + filters + reload persistence + Dark/Light toggle (learned purely from 2 unrelated websites) | `0.200` (`2/10` checks) | **`1.000`** (`10/10` PASS in 6 steps, `0` JS errors, `0px` overflow) | `bench/results/HARD_WEB_REPORT.md` |
| **3. 160+ KB 3D WebGL Voxel Arena FPS** | Zero-dependency WebGL 1.0 FPS (4 multi-level arenas, 16 weapons / 5 Armory tabs, 8 skins, swept-AABB physics, headshot raycast, AI bots, 3D viewmodel, Web Audio, 2D radar HUD) | `0.100` (`1/10` FAIL, `4.2 KB` broken WebGL) | **Live Gemini Reference:** **`1.000`** (`325.1 KB`, 16 modules, `331.8 KB` offline bundle, 5 autonomous surgical heals) → **Distilled:** `25` experiences + `16` SFT rows (`0` copied templates) → **Local 4B 28-module `>=151 KB` build** | `bench/results/HARD_3D_SHOOTER_REPORT.md`, `full_3d_shooter_160kb_demo.mp4` |

---

## 3. V1.0 Cross-Platform Product Architecture (Windows & macOS Ready)
- **Zero-Bloat Native Desktop App (`studio/` + `core/studio_api.py` + `core/bootstrap.py`):** Double-clickable Windows (`launchers/windows/Shadowbox.bat`, `install_windows.ps1`) and macOS (`launchers/mac/Shadowbox.command`, `build_macos_app.sh` → `Shadowbox Studio.app`) launchers that auto-detect Apple Silicon Metal / NVIDIA CUDA / Vulkan / CPU, auto-provision `llama.cpp` + `Qwen3.5-4B` + `mmproj` + forged LoRA, and open a native frameless desktop window.
- **Anti-Poisoning & Bounded Growth:** AST/regex security scanner blocks malicious skills prior to promotion; PII/secret scrubber redacts cloud escalations & SFT exports; Laplace-smoothed decay + automatic Git skill rollback + `< 500 MB` disk cap prevent memory bloat.
- **Colab LoRA Forge (`colab/train_on_colab.ipynb`):** Trains a `58.2 MB` QLoRA (`r=16`, 400 Qwen3.5 hybrid DeltaNet + Attention tensors) to `loss=0.0007654` on an L4 GPU and exports directly to `.gguf`.

---

## 4. Grant Funding Roadmap (Why Compute Grants Unlock 10× Scale)
1. **Multi-Domain LoRA v2/v3 Forging (`A100/H100` compute):** Scale SFT/REDI distillation from 300 harness sessions + 16 multi-module 3D trajectories to 10,000+ cross-language (TypeScript, Python, Rust, WebGL) verified trajectories.
2. **Native GPU/Metal Runtime Benchmarking:** Benchmark full 150–300 KB multi-module local builds across Apple Silicon (`M3/M4`), NVIDIA (`RTX 4060/4070`), and Snapdragon X consumer laptops.
3. **Open-Source Community Skill Registry:** Cryptographically signed, security-gated architectural skill packs shareable across developers with zero vendor lock-in.

**Public Repository:** https://github.com/6t752n6yhr-coder/shadowbox-apprentice-ai
