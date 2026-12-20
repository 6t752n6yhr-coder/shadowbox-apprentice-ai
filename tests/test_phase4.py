"""Phase 4 Gate Tests: Colab Schema Validator, Golden Anchors, GRPO Rewards, Dry-Run Pipeline, Notebook JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from colab.schema_validator import validate_jsonl, write_golden_anchors
from colab.train_pipeline import run_training, score_action_completion


def test_colab_notebook_valid_json() -> None:
    nb_path = Path("colab/train_on_colab.ipynb")
    nb = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    assert len(nb["cells"]) >= 5
    joined = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
    assert "Qwen3.5-4B" in joined
    assert "train_pipeline.py" in joined


def test_schema_validator_and_dry_run_training_pipeline(tmp_path: Path) -> None:
    anchors = tmp_path / "golden_anchors.jsonl"
    write_golden_anchors(anchors)
    res = validate_jsonl(anchors)
    assert res["ok"] is True
    assert res["valid_assistant_turns"] >= 15

    # Reward scoring assertions
    assert score_action_completion('{"thought":"Edit","channel":"code","tool":"apply_diff","args":{"path":"a.js","search":"x","replace":"y"}}') == 2.0
    assert score_action_completion('{"thought":"Bad path","channel":"code","tool":"write_file","args":{"path":"/etc/passwd","content":"x"}}') < 0.0
    assert score_action_completion("not valid json") < 0.0

    # Dry-run pipeline mixing 25% Golden Anchors
    ns = argparse.Namespace(
        train_jsonl=str(anchors),
        anchors_jsonl=str(anchors),
        output_dir=str(tmp_path / "out"),
        model_name="unsloth/Qwen3.5-4B-GGUF",
        gguf_file="Qwen3.5-4B-Q4_K_M.gguf",
        max_seq_length=4096,
        lora_r=16,
        lora_alpha=32,
        batch_size=2,
        grad_accum=4,
        max_steps=10,
        lr=2e-4,
        enable_grpo=False,
        grpo_steps=5,
        dry_run=True,
    )
    summary = run_training(ns)
    assert summary["total_examples"] >= 6
    assert summary["golden_anchors_mixed"] >= 4
    assert (tmp_path / "out" / "dry_run_summary.json").exists()
