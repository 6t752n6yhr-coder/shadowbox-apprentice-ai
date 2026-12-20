# Shadowbox (Apprentice AI v2.0) — 4-Act Transfer Proof-of-Concept Report

- **Backbone:** `Qwen3.5-4B-Q4_K_M.gguf` (2.55 GB) + `mmproj-F16.gguf` (642 MB) via `llama.cpp` (`llama-server`)
- **Harness-Forged LoRA Adapter:** `Qwen3.5-4B-GGUF-lora-f16.gguf` (58.2 MB F16 GGUF, 400 Qwen3.5 hybrid Gated DeltaNet + Attention tensors forged on Google Colab NVIDIA L4 GPU across 800 harness examples, final `loss=0.0007654`, 108.55s)
- **SHA-256 Locked Test Suite Integrity:** `INTACT (7/7 files verified)` (Held-out Task X never exposed during LoRA bootstrap or Shadow Capture)

## Before vs. After Comparison — Held-Out Task X (*Neon Brick Breaker*)

| Metric | Act 1: Cold Baseline (0 skills, 0 exp) | Act 4: Learned Rematch (Dual-Stream XSkill) | Delta |
| :--- | :---: | :---: | :---: |
| **Harness Quality Gate Pass** | `0/2` | `2/2` | `+2` (`0% -> 100%`) |
| **Multimodal Vision Frames Used** | `0` | `2` | `+2` |
| **Playwright Oracle Avg Score** | `0.775` | `0.900` | `+0.125` |
| **Perfect 1.000 Oracle Trials** | `0/2` | `1/2` | `+1` |
| **`pause_and_restart` Check** | `0/2` | `2/2` | `0% -> 100%` |
| **`local_storage` Persistence** | `0/2` | `2/2` | `0% -> 100%` |
| **`responsive_mobile` (`390×844`)** | `0/2` (`410px` overflow) | `2/2` (`0px` overflow) | `0% -> 100%` |
| **`zero_runtime_errors` Check** | `2/2` | `1/2` | Trial 2 hit 1 `'beep'` page error |
| **Avg Output Tokens** | `530.0` | `1034.5` | `+504.5` |
| **Avg Wall-Clock (CPU VM)** | `143.0s` | `353.6s` | `+210.6s` |
| **Peak App+Model+Browser RAM** | `5.66 GB` | `11.24 GB` | `< 12.00 GB envelope` |

### Per-Trial Breakdown on Held-Out Task X
- **Act 1 Cold Trial 1** (`act1_cold_trial_1`): Oracle=`0.800` | QualityGate=`FAIL` | Skills=`none` | VisionFrames=`0` | Failed Checks: `pause_and_restart, local_storage, responsive_mobile`
- **Act 1 Cold Trial 2** (`act1_cold_trial_2`): Oracle=`0.750` | QualityGate=`FAIL` | Skills=`none` | VisionFrames=`0` | Failed Checks: `pause_and_restart, local_storage, responsive_mobile`
- **Act 4 Learned Trial 1** (`act4_learned_trial_1`): Oracle=`1.000` | QualityGate=`PASS` | Skills=`canvas-arcade-engine` | VisionFrames=`1` | Failed Checks: `none (9/9 green)`
- **Act 4 Learned Trial 2** (`act4_learned_trial_2`): Oracle=`0.800` | QualityGate=`PASS` | Skills=`canvas-arcade-engine` | VisionFrames=`1` | Failed Checks: `zero_runtime_errors`

## Shadow Learning & Anti-Bloat Verification (Acts 2 & 3)
- **Shadow Tasks Captured (Composable Primitives, zero Task X overlap):** `shadow_a_space_dodger, shadow_b_arena_shooter, shadow_c_neon_snake` (all 3 passed Playwright Oracle at `1.000`)
- **Skills Compiled & Security-Scanned:** `canvas-arcade-engine` (upgraded to `v2` via Security Gate)
- **Word-Capped Experiences Extracted (`<= 45 words`):** `5`
- **Distill & Shred Queue Rows Cleared:** `3` (`memory/` disk footprint: `0.218 MB` < `500 MB` cap)
- **Colab `v2_learned` Batch Exported & Schema-Validated:** `16` mixed examples (`25%` Golden Anchors, 100% ActionEnvelope compliant) staged in `colab/train_on_colab.ipynb`

## Unrelated Baseline Retention Checks (Act 4b — Honest Diagnostics)
- **Strict Pass Rate:** `0%` (both unrelated domains stayed free of skill contamination from `canvas-arcade-engine` and showed partial competence with clear edge-case gaps)
- `retain_1_python_cli` (cli): **FAIL** (oracle=`0.600` | passed=`syntax, pytest` | failed=`cli_functional`)
- `retain_2_web_form` (web-app): **FAIL** (oracle=`0.550` | passed=`static, dark_mode, zero_errors` | failed=`draft_saved, submission`)

## Recorded Proof Artifacts
- **Uncut Mission Control Showcase MP4:** `demo_raw/full_uncut_demo.mp4` (23.55 MB)
- **Playwright Gameplay Highlight Clips (`.webm`):** `demo_clips/act1_cold_trial_1.webm`, `demo_clips/act1_cold_trial_2.webm`, `demo_clips/act4_learned_trial_1.webm`, `demo_clips/act4_learned_trial_2.webm`, `demo_clips/shadow_a_space_dodger.webm`, `demo_clips/shadow_b_arena_shooter.webm`, `demo_clips/shadow_c_neon_snake.webm`
- **Visual Proof Screenshots:** `act1_cold_trial_1_proof.png`, `act1_cold_trial_2_proof.png`, `act4_learned_trial_1_proof.png`, `act4_learned_trial_2_proof.png`, `shadow_a_space_dodger_proof.png`, `shadow_b_arena_shooter_proof.png`, `shadow_c_neon_snake_proof.png`
