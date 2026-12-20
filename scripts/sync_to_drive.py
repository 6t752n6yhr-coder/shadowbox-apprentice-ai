#!/usr/bin/env python3
"""Syncs Shadowbox code, Colab notebook, benchmark reports, and recorded showcase videos to Google Drive."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT_DRIVE_FOLDER_ID = "17zjcsUrUu3POx1eNBQQU4tWwMcM2-did"  # Apprentice-Working-Prototype
MODEL_FOLDER_ID = "1EgHsLkvBl7p-G4j5bymc0yNt3UhUZu5R"
PRODUCT_FOLDER_ID = "1Vv7zGCv7th6gtUjquWca2lcHzEMjK0Em"

SKIP_PARTS = {
    ".git",
    ".ruff_cache",
    "__pycache__",
    ".pytest_cache",
    ".venv",
    ".chrome_kiosk_profile",
    ".visual_scratch",
    "workspaces",
}
SKIP_SUFFIXES = {".pyc", ".pyo", ".gguf", ".log"}


def _run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


def _ls_map(parent_id: str) -> dict[str, dict]:
    raw = _run(["gdrive", "readonly", "ls", parent_id, "--json"])
    items = json.loads(raw) if raw else []
    return {it["name"]: it for it in items}


def _extract_id(stdout: str, parent_id: str, name: str) -> str:
    if stdout:
        try:
            data = json.loads(stdout)
            if isinstance(data, dict) and data.get("id"):
                return str(data["id"])
        except json.JSONDecodeError:
            pass
    refreshed = _ls_map(parent_id)
    if name in refreshed:
        return str(refreshed[name]["id"])
    raise RuntimeError(f"Could not determine Drive file ID for {name!r} in {parent_id}")


def ensure_folder(parent_id: str, name: str, cache: dict[tuple[str, str], str]) -> str:
    key = (parent_id, name)
    if key in cache:
        return cache[key]
    existing = _ls_map(parent_id)
    if name in existing and existing[name]["mimeType"] == "application/vnd.google-apps.folder":
        fid = existing[name]["id"]
    else:
        out = _run(["gdrive", "mutate", "mkdir", name, "--parent", parent_id])
        fid = _extract_id(out, parent_id, name)
    cache[key] = fid
    return fid


def upload_or_update(local_file: Path, parent_id: str, existing_map: dict[str, dict]) -> str:
    name = local_file.name
    extra: list[str] = []
    if local_file.suffix == ".ipynb":
        extra = ["--mime-type", "application/vnd.google.colaboratory"]

    if name in existing_map:
        fid = existing_map[name]["id"]
        _run(["gdrive", "mutate", "update", fid, str(local_file), *extra])
        return fid
    out = _run(["gdrive", "mutate", "upload", str(local_file), "--parent", parent_id, *extra])
    fid = _extract_id(out, parent_id, name)
    existing_map[name] = {"id": fid, "name": name}
    return fid


def sync_tree(local_root: Path, remote_parent_id: str, folder_cache: dict[tuple[str, str], str]) -> dict[str, str]:
    uploaded: dict[str, str] = {}
    dir_listings: dict[str, dict[str, dict]] = {}

    def _get_listing(pid: str) -> dict[str, dict]:
        if pid not in dir_listings:
            dir_listings[pid] = _ls_map(pid)
        return dir_listings[pid]

    for p in sorted(local_root.rglob("*")):
        rel = p.relative_to(local_root)
        if any(part in SKIP_PARTS for part in rel.parts):
            continue
        if p.is_dir():
            continue
        if p.suffix.lower() in SKIP_SUFFIXES:
            continue
        # Skip raw partial segments once full_uncut_demo.mp4 exists
        if p.name.startswith("raw_part_") and (p.parent / "full_uncut_demo.mp4").exists():
            continue
        if p.name in {"concat_list.txt", "ledger.db", "ledger.db-wal", "ledger.db-shm"}:
            continue

        cur_parent = remote_parent_id
        for part in rel.parts[:-1]:
            cur_parent = ensure_folder(cur_parent, part, folder_cache)
        fid = upload_or_update(p, cur_parent, _get_listing(cur_parent))
        uploaded[str(rel)] = fid
        print(f"Synced: {rel} -> {fid}")
    return uploaded


def main() -> None:
    repo = Path(__file__).resolve().parent.parent
    folder_cache: dict[tuple[str, str], str] = {}

    # 1. Sync full shadowbox/ repository tree (code, colab, locked bench, results, video)
    sb_folder_id = ensure_folder(ROOT_DRIVE_FOLDER_ID, "shadowbox", folder_cache)
    uploaded = sync_tree(repo, sb_folder_id, folder_cache)

    # 2. Mirror Colab notebook & training data into Model/ for quick access
    model_listing = _ls_map(MODEL_FOLDER_ID)
    for rel in (
        "colab/train_on_colab.ipynb",
        "colab/train_pipeline.py",
        "colab/schema_validator.py",
        "colab/generate_harness_dataset.py",
        "memory/exports/harness_bootstrap_train.jsonl",
        "memory/exports/latest_train.jsonl",
        "memory/exports/golden_anchors.jsonl",
    ):
        fp = repo / rel
        if fp.exists():
            fid = upload_or_update(fp, MODEL_FOLDER_ID, model_listing)
            uploaded[f"Model/{fp.name}"] = fid
            print(f"Mirrored to Model/: {fp.name} -> {fid}")

    # 3. Mirror showcase deliverables & launchers into Prototype-Product/ + top-level README.md
    prod_listing = _ls_map(PRODUCT_FOLDER_ID)
    for rel in (
        "README.md",
        "launchers/windows/start_shadowbox.bat",
        "launchers/mac/start_shadowbox.command",
        "bench/results/BENCHMARK_REPORT.md",
        "bench/results/HARD_WEB_REPORT.md",
        "bench/results/showcase_summary.json",
        "bench/results/demo_raw/full_uncut_demo.mp4",
        "bench/results/act1_cold_trial_1_proof.png",
        "bench/results/act4_learned_trial_1_proof.png",
        "bench/results/act4_learned_trial_2_proof.png",
        "bench/results/hard_web_cold_desktop.png",
        "bench/results/hard_web_learned_desktop.png",
        "bench/results/hard_web_learned_mobile.png",
    ):
        fp = repo / rel
        if fp.exists():
            fid = upload_or_update(fp, PRODUCT_FOLDER_ID, prod_listing)
            uploaded[f"Prototype-Product/{fp.name}"] = fid
            print(f"Mirrored to Prototype-Product/: {fp.name} -> {fid}")

    # Mirror Playwright highlight clips into Prototype-Product/demo_clips/
    clips_dir = repo / "bench/results/demo_clips"
    if clips_dir.exists():
        clips_remote = ensure_folder(PRODUCT_FOLDER_ID, "demo_clips", folder_cache)
        clips_listing = _ls_map(clips_remote)
        for clip in sorted(clips_dir.glob("*.webm")):
            fid = upload_or_update(clip, clips_remote, clips_listing)
            uploaded[f"Prototype-Product/demo_clips/{clip.name}"] = fid
            print(f"Mirrored clip: {clip.name} -> {fid}")

    # Upload final README.md at Apprentice-Working-Prototype root
    root_listing = _ls_map(ROOT_DRIVE_FOLDER_ID)
    readme_id = upload_or_update(repo / "README.md", ROOT_DRIVE_FOLDER_ID, root_listing)
    uploaded["README.md"] = readme_id

    out_map = repo / "bench/results/drive_sync_manifest.json"
    out_map.parent.mkdir(parents=True, exist_ok=True)
    out_map.write_text(json.dumps(uploaded, indent=2), encoding="utf-8")
    print(f"\nDrive sync complete: {len(uploaded)} files synced -> {out_map}")


if __name__ == "__main__":
    main()
