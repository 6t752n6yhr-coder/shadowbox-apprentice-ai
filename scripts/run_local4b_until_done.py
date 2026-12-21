#!/usr/bin/env python3
"""Continuous resumable supervisor for local Qwen3.5-4B + LoRA 28-module 3D FPS build.

Runs `scripts/07_150kb_3d_shooter_orchestrated.py --phase local` continuously until all
28 modules pass, dist bundle is built, and the 10-check Playwright WebGL Oracle passes.
Zero manual edits or templates copied — strictly local Qwen3.5-4B + forged LoRA.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WS_DIR = REPO_ROOT / "workspaces" / "fps3d_local4b_160kb"
STATE_FILE = WS_DIR / ".orchestrator_state.json"
REPORT_FILE = REPO_ROOT / "bench" / "results" / "fps3d_local4b_160kb.json"
PY_BIN = sys.executable
RUNNER = REPO_ROOT / "scripts" / "07_150kb_3d_shooter_orchestrated.py"


def main() -> int:
    pass_num = 0
    prev_completed = -1
    stall_count = 0

    while pass_num < 30:
        pass_num += 1
        print(f"\n=== [SUPERVISOR] Pass {pass_num} starting at {time.strftime('%Y-%m-%d %H:%M:%S')} ===", flush=True)
        proc = subprocess.run(
            [PY_BIN, str(RUNNER), "--phase", "local", "--with-lora"],
            cwd=str(REPO_ROOT),
            check=False,
        )
        print(f"=== [SUPERVISOR] Pass {pass_num} exited rc={proc.returncode} ===", flush=True)

        if REPORT_FILE.exists():
            try:
                rep = json.loads(REPORT_FILE.read_text(encoding="utf-8"))
                completed = int(rep.get("completed_modules", 0))
                total = int(rep.get("total_modules", 28))
                nbytes = int(rep.get("total_bytes", 0))
                score = rep.get("integration_score")
                passed_all = bool(rep.get("passed_all_modules"))
                int_ok = bool(rep.get("integration_passed"))
                print(
                    f"=== [SUPERVISOR] Status: {completed}/{total} modules, {nbytes/1024:.1f} KB, "
                    f"passed_all={passed_all}, oracle={score}, integration_passed={int_ok} ===",
                    flush=True,
                )
                if passed_all and int_ok:
                    print("=== [SUPERVISOR] ALL DONE — 28/28 MODULES + WEBGL ORACLE PASSED! ===", flush=True)
                    return 0
                if completed == prev_completed:
                    stall_count += 1
                else:
                    stall_count = 0
                    prev_completed = completed

                # If the exact same first failing module stalled 2 passes in a row, clear only that file so next pass writes a fresh clean draft
                if stall_count >= 2:
                    for m in rep.get("modules", []):
                        if not m.get("passed"):
                            fp = WS_DIR / str(m.get("path", ""))
                            if fp.exists() and fp.is_file():
                                print(f"=== [SUPERVISOR] Clearing stalled draft {m.get('path')} for fresh regeneration ===", flush=True)
                                fp.unlink(missing_ok=True)
                            break
                    stall_count = 0
            except Exception as exc:
                print(f"=== [SUPERVISOR] Report read warn: {exc} ===", flush=True)

        time.sleep(2)

    print("=== [SUPERVISOR] Reached max passes (30) ===", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
