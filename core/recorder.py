"""Crash-proof Xvfb + Chromium kiosk + ffmpeg 10-minute segmented MP4 recorder."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any


class MissionControlRecorder:
    """Films the 1280x720 Mission Control dashboard on Xvfb into resilient MP4 segments."""

    def __init__(
        self,
        dashboard_url: str = "http://127.0.0.1:8000",
        output_dir: str | Path = "bench/results/demo_raw",
        display: str = ":99",
        width: int = 1280,
        height: int = 720,
        framerate: int = 15,
        crf: int = 26,
        segment_seconds: int = 600,
        chrome_bin: str = "/usr/bin/google-chrome",
    ):
        self.dashboard_url = dashboard_url
        self.output_dir = Path(output_dir).resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.display = display
        self.width = width
        self.height = height
        self.framerate = framerate
        self.crf = crf
        self.segment_seconds = segment_seconds
        self.chrome_bin = chrome_bin

        self._xvfb: subprocess.Popen[bytes] | None = None
        self._chrome: subprocess.Popen[bytes] | None = None
        self._ffmpeg: subprocess.Popen[bytes] | None = None

    def start(self) -> dict[str, Any]:
        env = os.environ.copy()
        env["DISPLAY"] = self.display

        # Clean any stale lock for display if needed
        self._xvfb = subprocess.Popen(
            ["Xvfb", self.display, "-screen", "0", f"{self.width}x{self.height}x24", "-ac"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(1.0)

        chrome_profile = self.output_dir / ".chrome_kiosk_profile"
        chrome_profile.mkdir(parents=True, exist_ok=True)
        self._chrome = subprocess.Popen(
            [
                self.chrome_bin,
                "--kiosk",
                "--no-sandbox",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--disable-dev-shm-usage",
                "--no-first-run",
                "--no-default-browser-check",
                "--autoplay-policy=no-user-gesture-required",
                f"--window-size={self.width},{self.height}",
                "--window-position=0,0",
                f"--user-data-dir={chrome_profile}",
                self.dashboard_url,
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(2.5)

        seg_pattern = str(self.output_dir / "raw_part_%03d.mp4")
        self._ffmpeg = subprocess.Popen(
            [
                "ffmpeg",
                "-y",
                "-video_size",
                f"{self.width}x{self.height}",
                "-framerate",
                str(self.framerate),
                "-f",
                "x11grab",
                "-i",
                self.display,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                str(self.crf),
                "-pix_fmt",
                "yuv420p",
                "-f",
                "segment",
                "-segment_time",
                str(self.segment_seconds),
                "-reset_timestamps",
                "1",
                seg_pattern,
            ],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return {
            "recording": True,
            "display": self.display,
            "output_dir": str(self.output_dir),
            "url": self.dashboard_url,
        }

    def stop(self) -> list[Path]:
        """Gracefully finalize the active MP4 segment (SIGINT/q) before closing Chrome & Xvfb."""
        if self._ffmpeg is not None and self._ffmpeg.poll() is None:
            try:
                if self._ffmpeg.stdin:
                    self._ffmpeg.stdin.write(b"q\n")
                    self._ffmpeg.stdin.flush()
                self._ffmpeg.wait(timeout=10)
            except Exception:
                self._ffmpeg.send_signal(signal.SIGINT)
                try:
                    self._ffmpeg.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    self._ffmpeg.kill()
        self._ffmpeg = None

        for proc in (self._chrome, self._xvfb):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        self._chrome = None
        self._xvfb = None
        return sorted(self.output_dir.glob("raw_part_*.mp4"))

    def stitch_segments(self, out_name: str = "full_uncut_demo.mp4") -> Path | None:
        segments = sorted(self.output_dir.glob("raw_part_*.mp4"))
        valid = [s for s in segments if s.stat().st_size > 1024]
        if not valid:
            return None
        out_path = self.output_dir / out_name
        concat_list = self.output_dir / "concat_list.txt"
        concat_list.write_text(
            "\n".join(f"file '{s.resolve()}'" for s in valid) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                str(out_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return out_path
