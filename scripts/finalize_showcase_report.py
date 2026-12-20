#!/usr/bin/env python3
"""Finalizes the live Mission Control MP4 recording and generates BENCHMARK_REPORT.md + showcase_summary.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from core.config import load_config, resolve_path
from scripts.run_showcase import write_markdown_report


def main() -> None:
    cfg = load_config()
    results_dir = resolve_path(cfg, cfg["app"]["artifacts_dir"])
    port = int(cfg["app"].get("port", 8000))

    stitched_path: Path | None = None
    try:
        r = httpx.post(f"http://127.0.0.1:{port}/api/recorder/finalize", timeout=30.0)
        if r.status_code == 200:
            data = r.json()
            print("RECORDER FINALIZED:", json.dumps(data))
            if data.get("stitched"):
                stitched_path = Path(data["stitched"])
    except Exception as exc:
        print(f"Recorder finalize note: {exc}")

    act1 = json.loads((results_dir / "act1_cold_results.json").read_text(encoding="utf-8"))
    act2 = json.loads((results_dir / "act2_shadow_compile_results.json").read_text(encoding="utf-8"))
    act3b = json.loads((results_dir / "act3b_distill_results.json").read_text(encoding="utf-8"))
    act4 = json.loads((results_dir / "act4_learned_results.json").read_text(encoding="utf-8"))

    report_path = write_markdown_report(results_dir, act1, act2, act3b, act4, stitched_path)
    summary = {
        "backbone": Path(cfg["model"]["gguf_path"]).name,
        "lora_adapter": Path(cfg["model"]["lora_path"]).name if cfg["model"].get("lora_path") else "none",
        "lock_intact": act4.get("lock_intact_post"),
        "act1_cold": f"{act1['trials_passed']}/{act1['trials_total']} (avg oracle={act1['avg_oracle_score']:.3f})",
        "act4_learned": f"{act4['trials_passed']}/{act4['trials_total']} (avg oracle={act4['avg_oracle_score']:.3f})",
        "retention_pass_rate": act4.get("retention_pass_rate"),
        "peak_ram_gb": round(max(act1["peak_ram_mb"], act4["peak_ram_mb"]) / 1024, 2),
        "report": str(report_path),
        "video": str(stitched_path) if stitched_path else None,
    }
    (results_dir / "showcase_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("\n=== FINAL SHOWCASE SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
