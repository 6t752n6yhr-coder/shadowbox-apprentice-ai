"""Phase 2 Gate Tests: SHA-256 Lock, Oracle Grader (Pass/Fail + WebM clip), Mission Control & Xvfb+ffmpeg recording."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import httpx
import uvicorn

from bench.oracle_grader import grade_workspace, verify_lock_manifest, write_lock_manifest
from core.main import create_app
from core.recorder import MissionControlRecorder


def test_sha256_lock_integrity() -> None:
    write_lock_manifest()
    res = verify_lock_manifest()
    assert res["intact"] is True
    assert res["files_verified"] >= 7  # 6 locked tasks + oracle_grader.py


def test_oracle_grader_distinguishes_broken_vs_polished_game(tmp_path: Path) -> None:
    # 1. Broken/static page should FAIL
    broken_ws = tmp_path / "broken_game"
    broken_ws.mkdir()
    (broken_ws / "index.html").write_text(
        "<!DOCTYPE html><html><body style='background:#fff'><script>throw new Error('boom');</script></body></html>",
        encoding="utf-8",
    )
    bad = grade_workspace(broken_ws, "task_x_brick_breaker", domain="html5-game")
    assert bad.passed is False
    assert bad.score < 0.5

    # 2. Polished dark-mode animated HTML5 game should PASS and emit a .webm highlight clip
    good_ws = tmp_path / "good_game"
    good_ws.mkdir()
    (good_ws / "index.html").write_text(
        """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Test Arcade</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{background:#050814;color:#e2e8f0;font-family:monospace;display:flex;flex-direction:column;align-items:center;padding:8px}
  .hud{display:flex;gap:14px;margin-bottom:8px}
  .wrap{position:relative;width:100%;max-width:640px}
  canvas{display:block;width:100%;height:auto;background:#020617;border:1px solid #334155}
  .ov{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;background:rgba(2,6,23,.85)}
  .hidden{display:none}
</style></head><body>
  <div class="hud">
    <span>SCORE <strong id="score">0</strong></span>
    <span>LIVES <strong id="lives">3</strong></span>
    <span>BEST <strong id="high-score">0</strong></span>
    <span id="status">MENU</span>
  </div>
  <div class="wrap">
    <canvas id="game-canvas" width="640" height="400"></canvas>
    <div id="start-ov" class="ov"><button id="start-btn">Start Game</button></div>
    <div id="pause-ov" class="ov hidden"><h2>Paused</h2></div>
    <div id="over-ov" class="ov hidden"><h2>Game Over</h2><button id="restart-btn">Restart</button></div>
  </div>
<script>
  const c = document.getElementById('game-canvas'), ctx = c.getContext('2d');
  let x = 280, bx = 320, by = 200, vx = 180, vy = -180, mode = 'menu', score = 0, raf = null, last = 0;
  const keys = {};
  localStorage.setItem('sb_test_high', '10');
  function loop(now){
    const dt = Math.min((now - last)/1000, 0.05); last = now;
    if(mode === 'playing'){
      if(keys.ArrowLeft) x = Math.max(0, x - 320*dt);
      if(keys.ArrowRight) x = Math.min(540, x + 320*dt);
      bx += vx*dt; by += vy*dt;
      if(bx < 10 || bx > 630) vx *= -1;
      if(by < 10 || by > 390) vy *= -1;
      score += 1; document.getElementById('score').textContent = String(score);
    }
    ctx.fillStyle = '#020617'; ctx.fillRect(0,0,640,400);
    ctx.fillStyle = '#38bdf8'; ctx.fillRect(x, 360, 100, 14);
    ctx.fillStyle = '#facc15'; ctx.beginPath(); ctx.arc(bx, by, 9, 0, Math.PI*2); ctx.fill();
    if(mode === 'playing') raf = requestAnimationFrame(loop);
  }
  function start(){
    if(raf) cancelAnimationFrame(raf);
    mode = 'playing'; score = 0; x = 280;
    document.getElementById('start-ov').classList.add('hidden');
    document.getElementById('over-ov').classList.add('hidden');
    document.getElementById('pause-ov').classList.add('hidden');
    document.getElementById('status').textContent = 'PLAYING';
    last = performance.now(); raf = requestAnimationFrame(loop);
  }
  window.addEventListener('keydown', e => {
    keys[e.key] = true;
    if(e.key === 'Escape'){
      if(mode === 'playing'){ mode = 'paused'; document.getElementById('pause-ov').classList.remove('hidden'); document.getElementById('status').textContent = 'PAUSED'; }
      else if(mode === 'paused'){ mode = 'playing'; document.getElementById('pause-ov').classList.add('hidden'); last = performance.now(); raf = requestAnimationFrame(loop); }
    }
  });
  window.addEventListener('keyup', e => { keys[e.key] = false; });
  document.getElementById('start-btn').addEventListener('click', start);
  document.getElementById('restart-btn').addEventListener('click', start);
  window.__SHADOWBOX_GAME__ = { forceGameOver(){ mode='gameover'; if(raf) cancelAnimationFrame(raf); document.getElementById('over-ov').classList.remove('hidden'); } };
</script></body></html>""",
        encoding="utf-8",
    )
    clip_dir = tmp_path / "clips"
    proof = tmp_path / "proof.png"
    good = grade_workspace(
        good_ws,
        "task_x_brick_breaker",
        domain="html5-game",
        clip_dir=clip_dir,
        clip_name="test_good_game",
        proof_screenshot_path=proof,
    )
    assert good.passed is True, f"Expected pass, got checks={good.checks}"
    assert good.score >= 0.9
    assert good.clip_path and Path(good.clip_path).exists()
    assert proof.exists()


def test_mission_control_sse_and_xvfb_ffmpeg_recording(tmp_path: Path) -> None:
    app = create_app()
    port = 8765
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    time.sleep(1.2)

    rec = MissionControlRecorder(
        dashboard_url=f"http://127.0.0.1:{port}",
        output_dir=tmp_path / "raw_video",
        display=":98",
        framerate=10,
        segment_seconds=10,
    )
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/api/status", timeout=5.0)
        assert r.status_code == 200
        assert r.json()["lock"]["intact"] is True

        rec.start()
        # Push live SSE events while filming
        for idx in range(3):
            httpx.post(
                f"http://127.0.0.1:{port}/api/events/push",
                json={"type": "step_action", "act": "ACT 1: COLD", "channel": "browser_vision", "tool": "browser_screenshot", "message": f"Mock frame #{idx + 1} verified"},
                timeout=5.0,
            )
            time.sleep(1.2)

        segs = rec.stop()
        assert len(segs) >= 1
        assert segs[0].stat().st_size > 5000
        stitched = rec.stitch_segments("mock_full.mp4")
        assert stitched is not None and stitched.exists() and stitched.stat().st_size > 5000
    finally:
        rec.stop()
        server.should_exit = True
        t.join(timeout=5)
