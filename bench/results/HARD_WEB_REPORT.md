# Hard Long-Horizon Interactive Website Transfer Report (`hard_web_saas_tracker`)

- **Held-Out Target:** Multi-View Interactive **SaaS Issue & Sprint Tracker** (`bench/hard_web_tasks/task_y_saas_tracker.md`) — 3 switchable views (`Board` / `Analytics` / `Settings`), modal CRUD, live search & filters, status cycling, live SVG bar chart, Dark/Light theme toggle, full browser-reload `localStorage` persistence, keyboard shortcuts (`/` and `Esc`), `390×844` mobile responsiveness, and zero JS runtime errors.
- **Model:** `Qwen3.5-4B-Q4_K_M.gguf` + `mmproj-F16.gguf` + Colab-forged `58.2 MB` LoRA (`Qwen3.5-4B-GGUF-lora-f16.gguf`).
- **Teaching Method (100% Domain-Agnostic, Zero Hardcoded Website Templates):**
  1. Shadowed **2 completely unrelated websites** (`shadow_web_a_finance_studio` *PulseLedger* and `shadow_web_b_crm_pipeline` *DealFlow Sales CRM*), both verified at `1.000` by the 10-check Playwright Website Oracle.
  2. Ran our upgraded domain-agnostic **2-Pass Rule-of-Three + LCS Literal-Parameterizing Compiler** (`core/contrastive_compiler.py`), which automatically extracted shared libraries (`ui-kit.css`, `app-core.js`, `index.html`), stripped every Finance/CRM literal into `<TASK_VALUE>` placeholders, passed the Law #4 Security Gate, distilled 4 word-capped contrastive rules, and shredded the raw `observer_queue` rows (`2.55 MB` total memory disk `< 500 MB` cap).

## Before vs. After Comparison (10-Check Playwright Website Oracle)

| Metric / Oracle Check | Cold Baseline (`0` web skills) | Learned Rematch (`web-app-kit`) | Delta |
| :--- | :---: | :---: | :---: |
| **Overall Pass** | `FAIL` | **`PASS`** | **`FAIL → PASS`** |
| **10-Check Playwright Oracle Score** | **`0.200` (`2/10`)** | **`1.000` (`10/10`)** | **`+0.800` (`+8 checks`)** |
| **Harness Quality Gate + Vision** | `FAIL` (`0` frames, timed out at 600s) | **`PASS` (`1` live `mmproj` frame, `6` steps, `414.8s`)** | **`0% → 100%`** |
| `static_syntax` | PASS | PASS | — |
| `multi_view_nav` (3 views) | FAIL (`0` panels) | **PASS (`3` distinct panels)** | Fixed |
| `crud_create_and_render` (Modal CRUD) | FAIL (`0` items) | **PASS (`4 → 5` items)** | Fixed |
| `search_and_filter` (`"OAuth"`) | FAIL | **PASS (`5 → 1 → 5`)** | Fixed |
| `status_transition` (`Todo → In Progress`) | FAIL | **PASS** | Fixed |
| `analytics_chart` (Live SVG bars) | FAIL (`0` shapes) | **PASS (`3` SVG bars)** | Fixed |
| `theme_toggle` (Dark ↔ Light) | FAIL | **PASS (`lum 21.83 → 245.92`)** | Fixed |
| `persistence_reload` (`page.reload()`) | FAIL (`[]`) | **PASS (`item_survived_reload: true`)** | Fixed |
| `responsive_mobile` (`390×844`) | PASS (`0px`) | **PASS (`0px` overflow)** | — |
| `zero_runtime_errors` | FAIL (`TypeError`) | **PASS (`0` console / `0` page errors)** | Fixed |

## Real Bugs Found & Fixed During This Stress Test
1. **Domain-Agnostic Compiler (`core/contrastive_compiler.py`):** Replaced the POC's `html5-game`-only hardcoded template with a true Rule-of-Three shared-library extractor (`>= 0.98` similarity) + 2-pass LCS literal-parameterizing blueprint synthesizer (zero source-app leakage, verified by `tests/test_dynamic_compiler.py`).
2. **Executor History Compaction Bug (`core/executor.py`):** Compaction previously stripped `args.content` from `write_file` turns into `{"path": ..., "bytes": ...}`, causing the 4B model to mimic missing-`content` calls on later debug steps. Fixed to preserve the `content` key.
3. **Syntax Error Truncation (`core/sandbox_env.py`, `core/tools.py`):** Added caret-window (`±70 chars`) `node --check` parsing + inline write-time JS/Python syntax checking + multi-line code formatting rule.
4. **Upgraded Skill Auto-Demotion Bug (`memory/db.py`):** Fixed `upsert_skill` to reset `usage_count`/`success_count`/`failure_count` when compiling a new skill version so patched versions aren't immediately demoted by retired version failures.
5. **Memory Overhead Note:** Peak combined Python + `llama-server` + headless Chromium RAM briefly reached `12.36 GB` (`12,660.8 MB`) during the vision/Oracle spike (just over the `12 GB` target; idle `llama-server --lora + mmproj` is `5.04 GB`) — something to tighten in V1.0 (e.g., unloading Playwright cleanly before inference bursts or capping KV context to `6144` when RAM > `10 GB`).

## Proof Artifacts
- **Cold Baseline:** `hard_web_cold_desktop.png`, `demo_clips/hard_web_cold.webm`
- **Learned Rematch (10/10 PASS):** `hard_web_learned_desktop.png`, `hard_web_learned_mobile.png`, `demo_clips/hard_web_learned.webm`
- **Shadow Websites (10/10 PASS each):** `demo_clips/shadow_web_a_finance_studio.webm`, `demo_clips/shadow_web_b_crm_pipeline.webm`
