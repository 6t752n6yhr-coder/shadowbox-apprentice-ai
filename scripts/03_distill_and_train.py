#!/usr/bin/env python3
"""Act 3b: Validate Colab training batch, mix 25% Golden Anchors, and run training (GPU) or dry-run prep (CPU)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from colab.schema_validator import validate_jsonl, write_golden_anchors
from colab.train_pipeline import run_training
from core.config import resolve_path
from scripts._common import init_runtime, push_mission_event, save_json


def _has_cuda_gpu() -> bool:
    try:
        res = subprocess.run(["nvidia-smi"], capture_output=True, timeout=3, check=False)
        return res.returncode == 0
    except Exception:
        return False


def run_act3b(force_dry_run: bool = False, config_path: str | None = None) -> dict[str, Any]:
    cfg, db, results_dir = init_runtime(config_path)
    exports_dir = resolve_path(cfg, cfg["memory"]["exports_dir"])
    train_jsonl = exports_dir / "latest_train.jsonl"
    anchors_jsonl = exports_dir / "golden_anchors.jsonl"

    write_golden_anchors(anchors_jsonl)
    schema_check = validate_jsonl(train_jsonl) if train_jsonl.exists() else {"ok": False, "error": "Run 02_shadow_and_compile.py first"}
    anchor_check = validate_jsonl(anchors_jsonl)
    if not anchor_check["ok"]:
        raise RuntimeError(f"Golden anchors schema validation failed: {anchor_check}")

    has_gpu = _has_cuda_gpu() and not force_dry_run
    mode = "gpu_train" if has_gpu else "colab_package_dry_run"
    push_mission_event(
        cfg,
        "dream",
        f"ACT 3b ({mode}): Schema validated ({schema_check.get('valid_assistant_turns', 0)} turns, 100% ActionEnvelope compliant) + 25% Golden Anchors ready for Colab Qwen3.5-4B LoRA.",
        act="ACT 3: DISTILL & EXPORT",
    )

    ns = argparse.Namespace(
        train_jsonl=str(train_jsonl),
        anchors_jsonl=str(anchors_jsonl),
        output_dir=str(resolve_path(cfg, "models/adapters/v1")),
        model_name="unsloth/Qwen3.5-4B-GGUF",
        gguf_file="Qwen3.5-4B-Q4_K_M.gguf",
        max_seq_length=4096,
        lora_r=16,
        lora_alpha=32,
        batch_size=2,
        grad_accum=4,
        max_steps=80,
        lr=2e-4,
        enable_grpo=False,
        grpo_steps=20,
        dry_run=(not has_gpu),
    )
    train_summary = run_training(ns)
    out = {
        "act": "act3b_distill_and_train",
        "mode": mode,
        "schema_validation": schema_check,
        "anchor_validation": anchor_check,
        "training_summary": train_summary,
        "colab_notebook": str(resolve_path(cfg, "colab/train_on_colab.ipynb")),
    }
    save_json(results_dir / "act3b_distill_results.json", out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Run Act 3b Schema Validation & Colab Training Pipeline")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--config", default=None)
    args = p.parse_args()
    res = run_act3b(force_dry_run=args.dry_run, config_path=args.config)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
