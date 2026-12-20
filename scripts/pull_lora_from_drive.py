#!/usr/bin/env python3
"""Pulls Colab-forged LoRA GGUF adapters from Google Drive back into local shadowbox/models/adapters/."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

ROOT_DRIVE_FOLDER_ID = "17zjcsUrUu3POx1eNBQQU4tWwMcM2-did"  # Apprentice-Working-Prototype


def _ls(parent_id: str) -> list[dict]:
    out = subprocess.run(
        ["gdrive", "readonly", "ls", parent_id, "--json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return json.loads(out) if out else []


def _find_child(parent_id: str, name: str) -> str | None:
    for item in _ls(parent_id):
        if item["name"] == name:
            return str(item["id"])
    return None


def pull_stage(stage: str = "v1_harness") -> list[Path]:
    repo = Path(__file__).resolve().parent.parent
    cur = ROOT_DRIVE_FOLDER_ID
    for segment in ("shadowbox", "models", "adapters", stage, "lora_gguf"):
        nxt = _find_child(cur, segment)
        if not nxt:
            raise FileNotFoundError(
                f"Drive path segment {segment!r} not found yet under Apprentice-Working-Prototype/shadowbox/models/adapters/{stage}/lora_gguf. "
                "Confirm the Colab notebook finished Cell 5."
            )
        cur = nxt

    dest_dir = repo / "models" / "adapters" / stage / "lora_gguf"
    dest_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[Path] = []
    for item in _ls(cur):
        if item["name"].endswith(".gguf") or item["name"].endswith(".json"):
            out_path = dest_dir / item["name"]
            subprocess.run(
                ["gdrive", "readonly", "download", item["id"], "--out", str(out_path)],
                check=True,
            )
            downloaded.append(out_path)
            print(f"Pulled {item['name']} ({out_path.stat().st_size / (1024*1024):.1f} MB) -> {out_path}")
    return downloaded


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--stage", default="v1_harness", choices=["v1_harness", "v2_learned"])
    args = p.parse_args()
    files = pull_stage(args.stage)
    if not any(f.suffix == ".gguf" for f in files):
        raise RuntimeError("No .gguf adapter files found in Drive lora_gguf folder!")


if __name__ == "__main__":
    main()
