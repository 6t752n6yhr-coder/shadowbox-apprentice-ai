"""Rolling Visual Buffer (Law #5: O(1) active visual RAM + Distill & Shred).

Enforces:
- At most `max_active_images` (default 2) live images retained in prompt context.
- Incoming images downscaled cleanly to <= 1024x576 JPEG quality 80.
- Evicted frames are immediately replaced by a compact text summary tuple.
- Temporary screenshot files are shredded on task completion (optionally keeping 1 proof frame).
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image


@dataclass
class VisualFrame:
    frame_id: int
    viewport: tuple[int, int]
    console_errors: int
    key_dom_changes: str
    jpeg_bytes: bytes
    data_uri: str
    file_path: Path | None = None

    def to_summary_line(self) -> str:
        w, h = self.viewport
        changes = self.key_dom_changes.replace("\n", " ").strip()[:160]
        return (
            f'[Frame #{self.frame_id} summary: viewport {w}x{h}, '
            f'console_errors={self.console_errors}, key_dom_changes="{changes}"]'
        )


class RollingVisualBuffer:
    """Maintains an O(1) bounded window of live rendered frames for multimodal prompting."""

    def __init__(
        self,
        max_active_images: int = 2,
        max_width: int = 1024,
        max_height: int = 576,
        jpeg_quality: int = 80,
        scratch_dir: str | Path | None = None,
    ):
        self.max_active_images = max(1, max_active_images)
        self.max_width = max_width
        self.max_height = max_height
        self.jpeg_quality = jpeg_quality
        self.scratch_dir = Path(scratch_dir) if scratch_dir else None
        if self.scratch_dir:
            self.scratch_dir.mkdir(parents=True, exist_ok=True)
        self.active_frames: list[VisualFrame] = []
        self.evicted_summaries: list[str] = []
        self._counter = 0

    def _compress_to_jpeg(self, raw_image_bytes: bytes) -> tuple[bytes, tuple[int, int]]:
        with Image.open(io.BytesIO(raw_image_bytes)) as img:
            orig_size = img.size
            rgb = img.convert("RGB")
            rgb.thumbnail((self.max_width, self.max_height), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=self.jpeg_quality, optimize=True)
            return buf.getvalue(), orig_size

    def push_frame(
        self,
        raw_image_bytes: bytes,
        viewport: tuple[int, int] | None = None,
        console_errors: int = 0,
        key_dom_changes: str = "",
    ) -> VisualFrame:
        self._counter += 1
        jpeg_bytes, orig_size = self._compress_to_jpeg(raw_image_bytes)
        vp = viewport or orig_size
        b64 = base64.b64encode(jpeg_bytes).decode("ascii")
        data_uri = f"data:image/jpeg;base64,{b64}"

        file_path: Path | None = None
        if self.scratch_dir is not None:
            file_path = self.scratch_dir / f"frame_{self._counter:03d}.jpg"
            file_path.write_bytes(jpeg_bytes)

        frame = VisualFrame(
            frame_id=self._counter,
            viewport=vp,
            console_errors=console_errors,
            key_dom_changes=key_dom_changes or "initial render",
            jpeg_bytes=jpeg_bytes,
            data_uri=data_uri,
            file_path=file_path,
        )
        self.active_frames.append(frame)

        # Evict oldest frame(s) beyond active cap and compress into text summary tuples
        while len(self.active_frames) > self.max_active_images:
            evicted = self.active_frames.pop(0)
            self.evicted_summaries.append(evicted.to_summary_line())

        return frame

    @property
    def total_frames_seen(self) -> int:
        return self._counter

    def build_multimodal_content(self, text_prompt: str) -> list[dict[str, Any]]:
        """Build OpenAI-compatible multimodal content array with <= 2 active images."""
        parts: list[dict[str, Any]] = []
        if self.evicted_summaries:
            history_block = "Previous visual frames (compressed):\n" + "\n".join(
                self.evicted_summaries[-8:]
            )
            parts.append({"type": "text", "text": history_block})
        parts.append({"type": "text", "text": text_prompt})
        for idx, frame in enumerate(self.active_frames):
            label = "previous_state" if (len(self.active_frames) == 2 and idx == 0) else "current_state"
            parts.append({"type": "text", "text": f"[Image: {label} — {frame.to_summary_line()}]"})
            parts.append({"type": "image_url", "image_url": {"url": frame.data_uri}})
        return parts

    def get_latest_frame_path(self) -> Path | None:
        if not self.active_frames:
            return None
        return self.active_frames[-1].file_path

    def shred_temp_frames(self, keep_proof_path: Path | None = None) -> int:
        """Distill & Shred: delete temporary frame files on disk after task completion."""
        if not self.scratch_dir or not self.scratch_dir.exists():
            return 0
        proof_resolved = keep_proof_path.resolve() if keep_proof_path else None
        if proof_resolved and self.active_frames:
            proof_resolved.parent.mkdir(parents=True, exist_ok=True)
            proof_resolved.write_bytes(self.active_frames[-1].jpeg_bytes)

        removed = 0
        for fp in list(self.scratch_dir.glob("frame_*.jpg")):
            if proof_resolved and fp.resolve() == proof_resolved:
                continue
            try:
                fp.unlink()
                removed += 1
            except OSError:
                pass
        return removed
