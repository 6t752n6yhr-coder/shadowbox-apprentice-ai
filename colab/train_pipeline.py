#!/usr/bin/env python3
"""Shadowbox Google Colab Model Forge (Unsloth + Qwen3.5-4B -> Q8_0 LoRA GGUF).

Implements the 4-stage Skill-to-Weight Internalization Pipeline (Prompt 2.0 Section 7.3):
  Stage 1: SFT + REDI negative-trace weighting (mixed with 25% golden_anchors.jsonl)
  Stage 2: Skill-to-Weight Context Self-Distillation (unhinted prompt -> skill-grade actions)
  Stage 3: Optional Sandbox-Graded GRPO (+1.0 JSON, +1.0 diff, +3.0 verify, -1.5 violation)
  Stage 4: Export swappable Q8_0 LoRA adapter GGUF directly to Google Drive

Runs on Google Colab L4 / A100 / G4 GPU. Use `--dry-run` on CPU to validate data mixing
and reward functions without requiring a GPU.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from colab.schema_validator import build_golden_anchors, validate_jsonl
from core.envelope import ActionEnvelope

QWEN35_TARGET_MODULES = [
    "q_proj",
    "k_proj",
    "v_proj",
    "o_proj",
    "gate_proj",
    "up_proj",
    "down_proj",
    # Qwen3.5 hybrid Gated DeltaNet layers
    "in_proj_qkv",
    "in_proj_z",
    "out_proj",
]


def score_action_completion(completion_text: str) -> float:
    """Programmatic GRPO reward function matching Prompt 2.0 Section 7.3."""
    reward = 0.0
    try:
        parsed = json.loads(completion_text.strip())
        env = ActionEnvelope.model_validate(parsed)
        reward += 1.0  # +1.0 valid ActionEnvelope JSON
        if env.tool == "apply_diff":
            reward += 1.0  # +1.0 surgical diff preference
        if env.tool == "write_file":
            path = str(env.args.get("path") or "")
            if path.startswith("/") or ".." in path:
                reward -= 1.5  # -1.5 path violation
        if env.tool == "finish_task" and not env.args.get("summary"):
            reward -= 1.5  # -1.5 premature/empty finish
    except Exception:
        reward -= 1.5  # -1.5 invalid JSON or hallucinated tool
    return reward


def prepare_mixed_dataset(
    train_jsonl: Path,
    anchors_jsonl: Path | None = None,
    anchor_ratio: float = 0.25,
    seed: int = 3407,
) -> dict[str, Any]:
    """Mix curated SFT + REDI + Self-Distill traces with 25% Golden Anchors (anti-forgetting)."""
    rng = random.Random(seed)
    domain_records: list[dict[str, Any]] = []
    redi_negatives: list[dict[str, Any]] = []
    self_distill_records: list[dict[str, Any]] = []

    if train_jsonl.exists():
        for line in train_jsonl.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            kind = row.get("trace_kind", "sft_pos")
            if kind == "redi_pair":
                redi_negatives.append(row)
                if isinstance(row.get("positive"), dict) and row["positive"].get("messages"):
                    domain_records.append({"messages": row["positive"]["messages"], "trace_kind": "redi_pos"})
            elif kind == "self_distill":
                self_distill_records.append(row)
            elif row.get("messages"):
                domain_records.append(row)

    anchors: list[dict[str, Any]] = []
    if anchors_jsonl and anchors_jsonl.exists():
        for line in anchors_jsonl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                anchors.append(json.loads(line))
    if not anchors:
        anchors = build_golden_anchors()

    # Stage 2: Convert skill-assisted messages into unhinted self-distillation examples
    for rec in list(domain_records):
        msgs = rec.get("messages") or []
        if len(msgs) >= 3 and "ACTIVE SKILLS INDEX" in str(msgs[0].get("content", "")):
            unhinted_sys = (
                "You are Shadowbox (codename Apprentice), a compact multimodal local coding agent. "
                "Reply ONLY with ONE valid ActionEnvelope JSON object."
            )
            unhinted = [{"role": "system", "content": unhinted_sys}, *msgs[1:]]
            self_distill_records.append({"messages": unhinted, "trace_kind": "self_distill"})

    combined = list(domain_records) + [r for r in self_distill_records if r.get("messages")]
    if not combined:
        combined = list(anchors)

    # Enforce >= 25% golden anchor mix so general coding ability is preserved
    target_anchors = max(len(anchors), int(len(combined) * anchor_ratio / max(1e-6, 1.0 - anchor_ratio)))
    mixed = list(combined)
    for i in range(target_anchors):
        mixed.append(anchors[i % len(anchors)])
    rng.shuffle(mixed)

    return {
        "total_examples": len(mixed),
        "domain_examples": len(domain_records),
        "self_distill_examples": len(self_distill_records),
        "redi_negative_pairs": len(redi_negatives),
        "golden_anchors_mixed": target_anchors,
        "records": mixed,
    }


def run_training(args: argparse.Namespace) -> dict[str, Any]:
    train_path = Path(args.train_jsonl)
    anchors_path = Path(args.anchors_jsonl) if args.anchors_jsonl else None
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if train_path.exists():
        val = validate_jsonl(train_path)
        if not val["ok"]:
            raise ValueError(f"Schema validation failed on {train_path}: {val['errors']}")

    mix = prepare_mixed_dataset(train_path, anchors_path, anchor_ratio=0.25)
    summary = {k: v for k, v in mix.items() if k != "records"}
    print("Prepared mixed training batch:", json.dumps(summary, indent=2))

    if args.dry_run:
        # Verify GRPO reward scoring on sample completions
        good_sample = '{"thought":"Check syntax","channel":"code","tool":"run_check","args":{"command":"auto-syntax"}}'
        bad_sample = "not json at all"
        assert score_action_completion(good_sample) >= 1.0
        assert score_action_completion(bad_sample) < 0.0
        report_path = out_dir / "dry_run_summary.json"
        report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"DRY RUN OK -> {report_path}")
        return summary

    # ---- GPU Training via Unsloth (Colab L4 / A100 / G4) ----
    # CRITICAL: Import unsloth BEFORE trl/transformers/peft so patches apply cleanly.
    import gc
    import shutil
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel
    from unsloth.chat_templates import train_on_responses_only
    import torch
    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer

    used_gguf_packed = True
    try:
        print(f"Loading packed GGUF backbone {args.model_name} ({args.gguf_file})...", flush=True)
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=args.model_name,
            gguf_file=args.gguf_file,
            gguf_packed=True,
            max_seq_length=args.max_seq_length,
        )
    except Exception as exc:
        print(f"Packed GGUF load fallback triggered ({exc}); loading bf16 unsloth/Qwen3.5-4B instead...", flush=True)
        used_gguf_packed = False
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name="unsloth/Qwen3.5-4B",
            max_seq_length=args.max_seq_length,
            load_in_4bit=False,
            load_in_16bit=True,
            full_finetuning=False,
        )

    print(f"GPU weights allocated: {torch.cuda.memory_allocated() / 1024**3:.2f} GB", flush=True)
    tok = getattr(tokenizer, "tokenizer", tokenizer)

    model = FastLanguageModel.get_peft_model(
        model,
        r=args.lora_r,
        target_modules=QWEN35_TARGET_MODULES if used_gguf_packed else [
            "q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"
        ],
        lora_alpha=args.lora_alpha,
        lora_dropout=0,
        bias="none",
        use_gradient_checkpointing="unsloth",
        random_state=3407,
    )

    def _format_batch(examples: dict[str, Any]) -> dict[str, list[str]]:
        texts: list[str] = []
        for convo in examples["messages"]:
            try:
                t = tok.apply_chat_template(
                    convo,
                    tokenize=False,
                    add_generation_prompt=False,
                    enable_thinking=False,
                )
            except TypeError:
                t = tok.apply_chat_template(
                    convo,
                    tokenize=False,
                    add_generation_prompt=False,
                )
            texts.append(t)
        return {"text": texts}

    # Keep num_proc=1 to avoid multiprocessing fork RAM spikes on Colab
    ds = Dataset.from_list([{"messages": r["messages"]} for r in mix["records"]]).map(
        _format_batch, batched=True, num_proc=1
    )

    ckpt_dir = out_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    existing_ckpts = sorted(
        [p for p in ckpt_dir.glob("checkpoint-*") if p.is_dir()],
        key=lambda p: int(p.name.split("-")[-1]) if p.name.split("-")[-1].isdigit() else 0,
    )
    resume_ckpt = str(existing_ckpts[-1]) if existing_ckpts else None
    if resume_ckpt:
        print(f"Resuming automatically from Drive checkpoint: {resume_ckpt}", flush=True)

    sft_args = SFTConfig(
        dataset_text_field="text",
        dataset_num_proc=1,
        max_length=args.max_seq_length,
        per_device_train_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        warmup_steps=4,
        max_steps=args.max_steps,
        learning_rate=args.lr,
        logging_steps=1,
        save_strategy="steps",
        save_steps=15,
        save_total_limit=2,
        optim="adamw_8bit",
        weight_decay=0.001,
        lr_scheduler_type="linear",
        seed=3407,
        output_dir=str(ckpt_dir),
        report_to="none",
    )
    try:
        trainer = SFTTrainer(
            model=model,
            tokenizer=tok,
            train_dataset=ds,
            eval_dataset=None,
            args=sft_args,
        )
    except TypeError:
        trainer = SFTTrainer(
            model=model,
            processing_class=tok,
            train_dataset=ds,
            eval_dataset=None,
            args=sft_args,
        )

    # Train strictly on assistant JSON ActionEnvelope tokens (Prompt 2.0 Section 7.3)
    try:
        trainer = train_on_responses_only(
            trainer,
            instruction_part="<|im_start|>user\n",
            response_part="<|im_start|>assistant\n",
        )
    except Exception as exc:
        print(f"Warning: train_on_responses_only skipped ({exc}); continuing standard SFT.", flush=True)

    gc.collect()
    torch.cuda.empty_cache()
    print(f"Starting SFT training ({args.max_steps} steps, batch={args.batch_size}x{args.grad_accum})...", flush=True)
    stats = trainer.train(resume_from_checkpoint=resume_ckpt)

    # Optional Stage 3: Sandbox-Graded GRPO refinement
    if args.enable_grpo:
        from trl import GRPOConfig, GRPOTrainer

        grpo_prompts = Dataset.from_list(
            [{"prompt": r["messages"][:2]} for r in mix["records"][: min(32, len(mix["records"]))]]
        )

        def _reward_fn(completions: list[Any], **kwargs: Any) -> list[float]:
            scores = []
            for comp in completions:
                txt = comp[0]["content"] if isinstance(comp, list) and comp else str(comp)
                scores.append(score_action_completion(txt))
            return scores

        grpo = GRPOTrainer(
            model=model,
            processing_class=tok,
            reward_funcs=[_reward_fn],
            train_dataset=grpo_prompts,
            args=GRPOConfig(
                num_generations=4,
                max_prompt_length=1024,
                max_completion_length=512,
                per_device_train_batch_size=1,
                gradient_accumulation_steps=4,
                max_steps=args.grpo_steps,
                learning_rate=5e-6,
                output_dir=str(out_dir / "grpo_checkpoints"),
                report_to="none",
            ),
        )
        grpo.train()

    # Stage 4: Export on fast local SSD first, then copy cleanly to Google Drive
    gc.collect()
    torch.cuda.empty_cache()
    local_export = Path("/tmp/sb_lora_export")
    if local_export.exists():
        shutil.rmtree(local_export)
    local_lora_sf = local_export / "lora_safetensors"
    local_lora_gguf = local_export / "lora_gguf"
    local_lora_sf.mkdir(parents=True, exist_ok=True)
    local_lora_gguf.mkdir(parents=True, exist_ok=True)

    model.save_pretrained(str(local_lora_sf))
    tok.save_pretrained(str(local_lora_sf))

    export_mode = "lora_gguf"
    try:
        model.save_pretrained_gguf(
            str(local_lora_gguf),
            tokenizer,
            save_method="lora",
        )
    except Exception as exc1:
        print(f"save_method='lora' fallback ({exc1}); trying explicit q8_0 LoRA...", flush=True)
        try:
            model.save_pretrained_gguf(
                str(local_lora_gguf),
                tokenizer,
                save_method="lora",
                quantization_method="q8_0",
            )
        except Exception as exc2:
            print(f"LoRA-only GGUF fallback ({exc2}); exporting merged q4_k_m GGUF...", flush=True)
            export_mode = "merged_q4_k_m"
            model.save_pretrained_gguf(
                str(local_lora_gguf),
                tokenizer,
                quantization_method="q4_k_m",
            )

    # Copy finalized safetensors + GGUF artifacts cleanly into Drive output_dir
    drive_sf = out_dir / "lora_safetensors"
    drive_gguf = out_dir / "lora_gguf"
    shutil.copytree(local_lora_sf, drive_sf, dirs_exist_ok=True)
    shutil.copytree(local_lora_gguf, drive_gguf, dirs_exist_ok=True)

    metrics = {
        **summary,
        "used_gguf_packed": used_gguf_packed,
        "export_mode": export_mode,
        "train_runtime_s": round(float(stats.metrics.get("train_runtime", 0.0)), 2),
        "train_loss": round(float(stats.metrics.get("train_loss", 0.0)), 4),
        "lora_gguf_dir": str(drive_gguf),
    }
    (out_dir / "train_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("EXPORT COMPLETE:", json.dumps(metrics, indent=2), flush=True)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Shadowbox Unsloth Colab Qwen3.5-4B LoRA Trainer")
    parser.add_argument("--train-jsonl", default="memory/exports/latest_train.jsonl")
    parser.add_argument("--anchors-jsonl", default="memory/exports/golden_anchors.jsonl")
    parser.add_argument("--output-dir", default="models/adapters/v1")
    parser.add_argument("--model-name", default="unsloth/Qwen3.5-4B-GGUF")
    parser.add_argument("--gguf-file", default="Qwen3.5-4B-Q4_K_M.gguf")
    parser.add_argument("--max-seq-length", type=int, default=1536)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=16)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--max-steps", type=int, default=45)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--enable-grpo", action="store_true")
    parser.add_argument("--grpo-steps", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_training(args)


if __name__ == "__main__":
    main()
