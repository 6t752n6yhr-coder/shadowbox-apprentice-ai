#!/usr/bin/env python3
"""Persistent Mission Control + Xvfb/ffmpeg Recorder daemon with clean HTTP stop & stitch."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Any

import uvicorn

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from bench.oracle_grader import write_lock_manifest
from core.config import load_config, resolve_path
from core.main import create_app
from core.recorder import MissionControlRecorder


def main() -> None:
    cfg = load_config()
    write_lock_manifest()
    app = create_app()
    port = int(cfg["app"].get("port", 8000))

    recorder = MissionControlRecorder(
        dashboard_url=f"http://127.0.0.1:{port}",
        output_dir=resolve_path(cfg, cfg["recorder"]["output_dir"]),
        display=cfg["recorder"].get("display", ":97"),
        framerate=int(cfg["recorder"].get("framerate", 15)),
        crf=int(cfg["recorder"].get("crf", 26)),
        segment_seconds=int(cfg["recorder"].get("segment_seconds", 600)),
    )
    state_box: dict[str, Any] = {"stitched": None, "stopped": False}

    @app.post("/api/recorder/finalize")
    def finalize_recording() -> dict[str, Any]:
        if not state_box["stopped"]:
            segs = recorder.stop()
            stitched = recorder.stitch_segments("full_uncut_demo.mp4")
            state_box["stopped"] = True
            state_box["stitched"] = str(stitched) if stitched else None
            return {
                "ok": True,
                "segments": [str(s) for s in segs],
                "stitched": state_box["stitched"],
            }
        return {"ok": True, "already_stopped": True, "stitched": state_box["stitched"]}

    def _boot_rec() -> None:
        time.sleep(2.0)
        info = recorder.start()
        print("RECORDER STARTED:", info, flush=True)

    threading.Thread(target=_boot_rec, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
