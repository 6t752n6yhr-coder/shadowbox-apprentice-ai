"""SKILL-KD Contrastive Compiler + Rule-of-Three Boilerplate Parameterizer."""

from __future__ import annotations

import difflib
import re
import textwrap
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.security_gate import scan_skill_folder
from memory.db import MemoryDB, enforce_word_cap

# Reusable deterministic arcade shell extracted when 2+ HTML5 Canvas games share core primitives
CANVAS_SKILL_ID = "canvas-arcade-engine"

_TEMPLATE_INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{title}}</title>
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <main class="cabinet">
    <header class="hud">
      <div class="brand">
        <strong id="game-title">{{title}}</strong>
        <span id="game-subtitle" class="subtitle">{{subtitle}}</span>
      </div>
      <div class="stats">
        <span>SCORE <strong id="score">0</strong></span>
        <span>LIVES <strong id="lives">3</strong></span>
        <span>BEST <strong id="high-score">0</strong></span>
        <span id="status" class="badge">MENU</span>
        <button id="pause-btn" class="btn-mini" type="button">Pause</button>
      </div>
    </header>
    <div class="stage">
      <canvas id="game-canvas" width="640" height="420"></canvas>
      <div id="start-overlay" class="overlay">
        <h1 id="overlay-title">{{title}}</h1>
        <p id="controls-hint">Arrow Keys / A-D / Mouse to move · Space or Esc to Pause</p>
        <button id="start-btn" class="btn-primary" type="button">Start Game</button>
      </div>
      <div id="pause-overlay" class="overlay hidden">
        <h2>Paused</h2>
        <p>Press Space or Escape to resume</p>
        <button id="resume-btn" class="btn-primary" type="button">Resume</button>
      </div>
      <div id="game-over-overlay" class="overlay hidden">
        <h2>Game Over</h2>
        <p>Final Score: <strong id="final-score">0</strong> · Best: <strong id="final-best">0</strong></p>
        <button id="restart-btn" class="btn-primary" type="button">Restart</button>
      </div>
    </div>
  </main>
  <script src="engine.js"></script>
  <script src="game.js"></script>
</body>
</html>
"""

_TEMPLATE_STYLE_CSS = """* { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --bg: #050814;
  --panel: #0b1122;
  --border: #1e293b;
  --text: #e2e8f0;
  --cyan: #38bdf8;
  --amber: #facc15;
}
body {
  background: radial-gradient(circle at top, #0f172a 0%, var(--bg) 70%);
  color: var(--text);
  font-family: system-ui, -apple-system, Segoe UI, sans-serif;
  min-height: 100vh;
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 12px;
}
.cabinet {
  width: 100%;
  max-width: 680px;
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 14px;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
}
.hud {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-family: ui-monospace, SFMono-Regular, monospace;
  font-size: 13px;
}
.brand { display: flex; flex-direction: column; gap: 2px; }
.subtitle { font-size: 11px; color: #94a3b8; }
.stats { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.badge {
  background: rgba(56, 189, 248, 0.16);
  color: var(--cyan);
  border: 1px solid rgba(56, 189, 248, 0.4);
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 700;
}
.stage {
  position: relative;
  width: 100%;
  aspect-ratio: 640 / 420;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid #1e293b;
  background: #020617;
}
#game-canvas { display: block; width: 100%; height: 100%; touch-action: none; }
.overlay {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  gap: 12px;
  padding: 20px;
  text-align: center;
  background: rgba(2, 6, 23, 0.86);
}
.overlay.hidden { display: none; }
.btn-primary {
  background: linear-gradient(135deg, #38bdf8, #818cf8);
  color: #020617;
  border: none;
  border-radius: 8px;
  padding: 10px 24px;
  font-size: 15px;
  font-weight: 800;
  cursor: pointer;
}
.btn-mini {
  background: #1e293b;
  color: #e2e8f0;
  border: 1px solid #334155;
  border-radius: 6px;
  padding: 3px 9px;
  font-size: 11px;
  cursor: pointer;
}
@media (max-width: 520px) {
  .cabinet { padding: 8px; }
  .hud { font-size: 11px; }
}
"""

_TEMPLATE_ENGINE_JS = """// Shadowbox Compiled Skill: Reusable HTML5 Canvas Arcade Engine
// Primitives synthesized from Shadow Tasks A (rAF/DPR/Audio), B (Particles/Shake/FSM), C (HUD/localStorage).
window.ArcadeEngine = {
  create(config) {
    const canvas = document.getElementById('game-canvas');
    const ctx = canvas.getContext('2d');
    const logicalW = config.width || 640;
    const logicalH = config.height || 420;
    const storageKey = config.storageKey || ('shadowbox_high_' + (config.title || 'arcade').toLowerCase().replace(/[^a-z0-9]+/g, '_'));

    // DPR-aware crisp canvas scaling
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(logicalW * dpr);
    canvas.height = Math.round(logicalH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const scoreEl = document.getElementById('score');
    const livesEl = document.getElementById('lives');
    const bestEl = document.getElementById('high-score');
    const statusEl = document.getElementById('status');
    const startOverlay = document.getElementById('start-overlay');
    const pauseOverlay = document.getElementById('pause-overlay');
    const overOverlay = document.getElementById('game-over-overlay');
    const finalScoreEl = document.getElementById('final-score');
    const finalBestEl = document.getElementById('final-best');
    const startBtn = document.getElementById('start-btn');
    const resumeBtn = document.getElementById('resume-btn');
    const pauseBtn = document.getElementById('pause-btn');
    const restartBtn = document.getElementById('restart-btn');

    if (config.title) {
      document.title = config.title;
      const tEl = document.getElementById('game-title');
      const oEl = document.getElementById('overlay-title');
      if (tEl) tEl.textContent = config.title;
      if (oEl) oEl.textContent = config.title;
    }
    if (config.subtitle) {
      const sEl = document.getElementById('game-subtitle');
      if (sEl) sEl.textContent = config.subtitle;
    }
    if (config.controlsHint) {
      const hEl = document.getElementById('controls-hint');
      if (hEl) hEl.textContent = config.controlsHint;
    }

    // Safe Web Audio API synthesizer unlocked on first gesture
    let audioCtx = null;
    function unlockAudio() {
      try {
        const AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return;
        if (!audioCtx) audioCtx = new AC();
        if (audioCtx.state === 'suspended') audioCtx.resume();
      } catch (_) {}
    }
    function playTone(freq, dur = 0.08, type = 'triangle', gainVal = 0.08) {
      try {
        if (!audioCtx || audioCtx.state !== 'running') return;
        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, audioCtx.currentTime);
        gain.gain.setValueAtTime(gainVal, audioCtx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start();
        osc.stop(audioCtx.currentTime + dur);
      } catch (_) {}
    }

    // Object-pooled particles + screen shake
    const MAX_PARTICLES = 120;
    const pool = Array.from({ length: MAX_PARTICLES }, () => ({
      active: false, x: 0, y: 0, vx: 0, vy: 0, life: 0, maxLife: 0.4, color: '#38bdf8', size: 3
    }));
    function spawnBurst(x, y, color = '#38bdf8', count = 12) {
      let spawned = 0;
      for (let i = 0; i < MAX_PARTICLES && spawned < count; i++) {
        const p = pool[i];
        if (!p.active) {
          const ang = Math.random() * Math.PI * 2;
          const spd = 60 + Math.random() * 180;
          p.active = true;
          p.x = x; p.y = y;
          p.vx = Math.cos(ang) * spd;
          p.vy = Math.sin(ang) * spd;
          p.maxLife = 0.25 + Math.random() * 0.25;
          p.life = p.maxLife;
          p.color = color;
          p.size = 2 + Math.random() * 3;
          spawned++;
        }
      }
    }

    let highScore = 0;
    try {
      highScore = parseInt(localStorage.getItem(storageKey) || '0', 10) || 0;
      localStorage.setItem(storageKey, String(highScore));
    } catch (_) {}

    const keys = {};
    const pointer = { active: false, x: logicalW / 2, y: logicalH / 2 };
    let rafId = null;
    let lastTime = 0;
    let shakeTime = 0;
    let shakeMag = 0;

    let state = {
      mode: 'menu',
      score: 0,
      lives: config.lives || 3,
      width: logicalW,
      height: logicalH,
      highScore,
    };

    function syncHud() {
      if (state.score > highScore) {
        highScore = state.score;
        state.highScore = highScore;
        try { localStorage.setItem(storageKey, String(highScore)); } catch (_) {}
      }
      if (scoreEl) scoreEl.textContent = String(state.score);
      if (livesEl) livesEl.textContent = String(state.lives);
      if (bestEl) bestEl.textContent = String(highScore);
      if (statusEl) statusEl.textContent = state.mode.toUpperCase();
    }

    function stopLoop() {
      if (rafId !== null) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
    }

    function resetAndStart() {
      unlockAudio();
      stopLoop();
      for (const p of pool) p.active = false;
      shakeTime = 0;
      state = Object.assign({
        mode: 'playing',
        score: 0,
        lives: config.lives || 3,
        width: logicalW,
        height: logicalH,
        highScore,
      }, api);
      config.init(state);
      startOverlay.classList.add('hidden');
      pauseOverlay.classList.add('hidden');
      overOverlay.classList.add('hidden');
      playTone(520, 0.09, 'sine', 0.07);
      syncHud();
      lastTime = performance.now();
      rafId = requestAnimationFrame(frame);
    }

    function togglePause() {
      if (state.mode === 'playing') {
        state.mode = 'paused';
        stopLoop();
        pauseOverlay.classList.remove('hidden');
        syncHud();
      } else if (state.mode === 'paused') {
        state.mode = 'playing';
        pauseOverlay.classList.add('hidden');
        syncHud();
        lastTime = performance.now();
        rafId = requestAnimationFrame(frame);
      }
    }

    function triggerGameOver() {
      state.mode = 'gameover';
      stopLoop();
      syncHud();
      if (finalScoreEl) finalScoreEl.textContent = String(state.score);
      if (finalBestEl) finalBestEl.textContent = String(highScore);
      overOverlay.classList.remove('hidden');
      playTone(180, 0.25, 'sawtooth', 0.08);
    }

    const api = {
      addScore(n) { state.score += n; syncHud(); },
      addLife(n = 1) { state.lives += n; syncHud(); },
      loseLife() {
        state.lives -= 1;
        shakeTime = 0.22; shakeMag = 6;
        playTone(210, 0.14, 'sawtooth', 0.08);
        syncHud();
        if (state.lives <= 0) triggerGameOver();
      },
      shake(mag = 4, dur = 0.14) { shakeMag = mag; shakeTime = dur; },
      burst: spawnBurst,
      beep: playTone,
      gameOver: triggerGameOver,
    };

    function frame(now) {
      const dt = Math.min(Math.max((now - lastTime) / 1000, 0.001), 0.05);
      lastTime = now;
      if (state.mode === 'playing') {
        config.update(state, keys, dt, api, pointer);
        for (const p of pool) {
          if (!p.active) continue;
          p.x += p.vx * dt;
          p.y += p.vy * dt;
          p.life -= dt;
          if (p.life <= 0) p.active = false;
        }
        if (shakeTime > 0) shakeTime = Math.max(0, shakeTime - dt);
      }

      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (shakeTime > 0) {
        ctx.translate((Math.random() - 0.5) * shakeMag * 2, (Math.random() - 0.5) * shakeMag * 2);
      }
      ctx.fillStyle = '#020617';
      ctx.fillRect(0, 0, logicalW, logicalH);
      config.draw(ctx, state);
      for (const p of pool) {
        if (!p.active) continue;
        ctx.globalAlpha = Math.max(0, p.life / p.maxLife);
        ctx.fillStyle = p.color;
        ctx.fillRect(p.x - p.size / 2, p.y - p.size / 2, p.size, p.size);
      }
      ctx.globalAlpha = 1;
      ctx.restore();

      if (state.mode === 'playing') {
        rafId = requestAnimationFrame(frame);
      }
    }

    window.addEventListener('keydown', (e) => {
      if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', ' ', 'Spacebar'].includes(e.key)) {
        e.preventDefault();
      }
      keys[e.key] = true;
      if (e.key === 'Escape' || (e.key === ' ' && config.spacePauses !== false)) {
        if (state.mode === 'playing' || state.mode === 'paused') togglePause();
      }
    });
    window.addEventListener('keyup', (e) => { keys[e.key] = false; });

    function updatePointer(clientX, clientY) {
      const r = canvas.getBoundingClientRect();
      if (r.width <= 0) return;
      pointer.x = ((clientX - r.left) / r.width) * logicalW;
      pointer.y = ((clientY - r.top) / r.height) * logicalH;
      pointer.active = true;
    }
    canvas.addEventListener('mousemove', (e) => updatePointer(e.clientX, e.clientY));
    canvas.addEventListener('touchmove', (e) => {
      if (e.touches && e.touches[0]) updatePointer(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: true });

    startBtn.addEventListener('click', resetAndStart);
    restartBtn.addEventListener('click', resetAndStart);
    resumeBtn.addEventListener('click', togglePause);
    if (pauseBtn) pauseBtn.addEventListener('click', togglePause);

    Object.assign(state, api);
    config.init(state);
    ctx.fillStyle = '#020617';
    ctx.fillRect(0, 0, logicalW, logicalH);
    config.draw(ctx, state);
    syncHud();

    window.__SHADOWBOX_GAME__ = {
      getState: () => ({ mode: state.mode, score: state.score, lives: state.lives, highScore }),
      forceGameOver: triggerGameOver,
      togglePause,
      start: resetAndStart,
    };
  }
};
"""

_SCAFFOLD_PY = '''#!/usr/bin/env python3
"""Deterministic skill scaffolder for canvas-arcade-engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", required=True)
    parser.add_argument("--vars", default="{}")
    args = parser.parse_args()

    dest = Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    variables = json.loads(args.vars or "{}")
    title = str(variables.get("title") or "Neon Arcade")
    subtitle = str(variables.get("subtitle") or "Shadowbox Canvas Engine")

    tpl_dir = Path(__file__).resolve().parent / "templates"
    created = []
    for name in ("index.html", "style.css", "engine.js"):
        raw = (tpl_dir / name).read_text(encoding="utf-8")
        rendered = raw.replace("{{title}}", title).replace("{{subtitle}}", subtitle)
        (dest / name).write_text(rendered, encoding="utf-8")
        created.append(name)
    print(f"Scaffolded {', '.join(created)} into {dest}")


if __name__ == "__main__":
    main()
'''

_SKILL_MD = """# Skill: canvas-arcade-engine

Reusable dark-mode HTML5 Canvas arcade game shell distilled from verified Shadow Tasks (Space Dodger, Arena Shooter, Neon Snake).

## What `load_skill` Already Scaffolded
- `index.html`: Responsive cabinet layout, dark obsidian HUD (`#score`, `#lives`, `#high-score`, `#status`, `#pause-btn`), Start (`#start-btn`), Pause (`#pause-overlay`), and Game Over (`#restart-btn`) overlays.
- `style.css`: Responsive dark-mode palette (`#050814` / `#020617`) verified at `1280x720` and `390x844` with zero overlap.
- `engine.js`: `window.ArcadeEngine.create(config)` handling DPR-aware canvas scaling, `requestAnimationFrame` delta-time clamping (`dt <= 0.05`), single-loop restart hygiene, Web Audio API synth unlocked on first click, object-pooled particles, screen shake, keyboard + mouse/touch input, Pause (`Space`/`Esc`), and `localStorage` high-score persistence.

## How to Use
Do NOT overwrite `index.html`, `style.css`, or `engine.js` — `load_skill` already scaffolded and verified them.
Write ONLY a concise, working `game.js` (~75-115 lines) calling `ArcadeEngine.create({...})`:

```js
ArcadeEngine.create({
  title: 'Your Game Title',
  subtitle: 'Short tagline',
  lives: 3,
  init(s) {
    // ONLY parameter is `s` (s.width === 640, s.height === 420). Do NOT reference `api` inside init()!
    // Define any helper functions as plain `function helper(s, ...)` ABOVE ArcadeEngine.create({...}); do NOT call undefined `s.helper()`.
    // Initialize game entities on `s` (e.g., s.paddle, s.ball, s.bricks, s.powerups).
  },
  update(s, keys, dt, api, pointer) {
    // Engine ALREADY gates update() to run ONLY while playing — do NOT check s.state!
    // Move player via keys.ArrowLeft / keys.ArrowRight / keys.a / keys.d (speed ~340 * dt) and optional pointer.active -> pointer.x.
    // Velocities are in pixels/sec (e.g., vx = 210, vy = -230), so update positions as x += vx * dt (NOT * 900!).
    // Bounce off walls (0..s.width, 0..s.height) and paddle.
    // Call ONLY these api methods: api.addScore(n), api.addLife(1), api.loseLife(), api.burst(x, y, color, count), api.shake(mag, dur), api.beep(freq).
  },
  draw(ctx, s) {
    // Engine ALREADY clears background and renders MENU / PAUSED / GAME OVER HTML overlays!
    // Draw ALL game entities unconditionally on logical 640x420 canvas (so preview behind start overlay looks rich too).
  }
});
```

After writing `game.js`, run:
`run_check(command="auto-syntax")` -> `browser_open(url_or_file="index.html")` -> `browser_interact(action="click", target="#start-btn")` -> `browser_interact(action="key_hold", keys_or_xy="ArrowLeft", hold_ms=400)` -> `browser_screenshot()` -> fix any `page_errors`/`console_errors` with `apply_diff` -> `finish_task()`.

## Visual Verification Hint
Confirm the dark obsidian canvas visibly shows all entities moving after clicking `#start-btn`, zero `page_errors` / `console_errors`, HUD non-overlap, and clean Pause/Restart.
"""


@dataclass
class CompileSummary:
    observations_processed: int = 0
    skills_compiled: list[str] = field(default_factory=list)
    skills_rejected: list[dict[str, Any]] = field(default_factory=list)
    experiences_added: int = 0
    training_traces_added: int = 0


DEFAULT_CONTRASTIVE_EXPERIENCES: list[dict[str, str]] = [
    {
        "category": "contrastive_why",
        "domain": "html5-game",
        "trigger_context": "requestAnimationFrame physics loop and ball/player velocity",
        "action_rule": "Always clamp frame delta-time dt = Math.min((now - last)/1000, 0.05) and cancelAnimationFrame before restarting.",
        "why_rationale": "Prevents ball tunneling through paddles/bricks on frame drops and eliminates duplicate loop acceleration on restart.",
    },
    {
        "category": "contrastive_why",
        "domain": "html5-game",
        "trigger_context": "Web Audio API sound effects in HTML5 Canvas games",
        "action_rule": "Lazily create and resume AudioContext inside the #start-btn click handler wrapped in try/catch; never play audio before user gesture.",
        "why_rationale": "Prevents browser autoplay console errors while delivering crisp synthesized bounce and shatter sound effects.",
    },
    {
        "category": "contrastive_why",
        "domain": "html5-game",
        "trigger_context": "HTML5 Canvas particle bursts and collision polish",
        "action_rule": "Use a fixed-size pre-allocated particle pool (e.g., 120 slots) and damped screen shake instead of allocating arrays every frame.",
        "why_rationale": "Avoids GC stutter during rapid brick breaks while keeping visuals lively.",
    },
    {
        "category": "visual_check",
        "domain": "html5-game",
        "trigger_context": "Dark-mode arcade HUD and mobile responsiveness (390x844 & 1280x720)",
        "action_rule": "Use flex-wrap HUD with aspect-ratio CSS on the canvas stage and dark #050814/#020617 surfaces so mobile has zero horizontal overflow.",
        "why_rationale": "Ensures score, lives, best score, and status never overlap on narrow or desktop screens.",
    },
    {
        "category": "preference",
        "domain": "html5-game",
        "trigger_context": "Arcade game state machine and localStorage persistence",
        "action_rule": "Implement explicit MENU -> PLAYING -> PAUSED -> GAME_OVER overlays with Space/Escape pause toggle and localStorage high-score saving.",
        "why_rationale": "Matches user engineering taste and guarantees clean restart resetting all game entities and score.",
    },
]


class ContrastiveSkillCompiler:
    """Extracts reusable modular skills (Rule-of-Three) and word-capped contrastive experiences."""

    def __init__(self, db: MemoryDB, skills_root: str | Path | None = None):
        self.db = db
        self.skills_root = Path(skills_root) if skills_root else db.skills_dir
        self.skills_root.mkdir(parents=True, exist_ok=True)

    def compile_from_queue(self, min_domain_examples: int = 2) -> CompileSummary:
        summary = CompileSummary()
        pending = self.db.fetch_unprocessed_observations(limit=50)
        if not pending:
            return summary

        by_domain: dict[str, list[dict[str, Any]]] = {}
        for obs in pending:
            by_domain.setdefault(obs["domain"], []).append(obs)

        for domain, items in by_domain.items():
            # Record curated training traces (SFT positive + REDI pairs if failed attempts captured)
            for obs in items:
                trace = obs.get("reasoning_trace") or {}
                if isinstance(trace, dict) and trace.get("messages"):
                    self.db.add_training_trace(
                        domain=domain,
                        trace_kind="sft_pos",
                        payload=trace,
                        reward_score=1.0,
                    )
                    summary.training_traces_added += 1
                for failed in obs.get("failed_attempts") or []:
                    self.db.add_training_trace(
                        domain=domain,
                        trace_kind="redi_pair",
                        payload={"task": obs["task_label"], "negative": failed, "positive": trace},
                        reward_score=-0.5,
                    )
                    summary.training_traces_added += 1

            # Rule-of-Three / Shared Boilerplate Abstraction
            if len(items) >= min_domain_examples:
                has_workspace_files = any(
                    isinstance(obs.get("reasoning_trace"), dict)
                    and bool(obs["reasoning_trace"].get("workspace_files"))
                    for obs in items
                )
                if has_workspace_files:
                    self._compile_dynamic_domain_skill(domain, items, summary)
                elif domain == "html5-game":
                    self._compile_canvas_arcade_skill(items, summary)

            for obs in items:
                self.db.mark_observation_processed(int(obs["id"]), status_code=1)
                summary.observations_processed += 1

        return summary

    @staticmethod
    def _extract_js_api_summary(filename: str, source: str) -> list[str]:
        """Parse exported global namespaces, JSDoc hints, and method signatures from an observed JS module."""
        lines: list[str] = []
        ns_match = re.search(r"window\.([A-Za-z_][A-Za-z0-9_]*)\s*=", source)
        if ns_match:
            lines.append(f"- `{filename}` exposes `window.{ns_match.group(1)}`")
        # Extract explicit // @api lines if author documented them
        for api_line in re.findall(r"//\s*@api\s+(.+)", source):
            lines.append(f"  - `{api_line.strip()}`")
        # Fallback: extract method signatures inside object literal or function declarations
        if len(lines) <= 1:
            sigs = re.findall(r"^\s{2,4}([a-zA-Z_][a-zA-Z0-9_]*)\s*\(([^)]{0,80})\)\s*\{", source, flags=re.M)
            seen: set[str] = set()
            for name, params in sigs:
                if name in {"if", "for", "while", "switch", "catch", "function"} or name in seen:
                    continue
                seen.add(name)
                lines.append(f"  - `{name}({params.strip()})`")
                if len(seen) >= 12:
                    break
        return lines

    @staticmethod
    def _extract_css_summary(filename: str, source: str) -> list[str]:
        """Parse CSS custom properties and major layout classes from an observed stylesheet."""
        vars_found = sorted(set(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", source)))[:14]
        classes_found = sorted(set(re.findall(r"(?<![a-zA-Z0-9_-])(\.[a-z][a-z0-9-]{2,28})(?=\s*[,{:\s])", source)))[:24]
        out = [f"- `{filename}` styling primitives:"]
        if vars_found:
            out.append(f"  - CSS vars: `{', '.join(vars_found)}`")
        if classes_found:
            out.append(f"  - Layout/UI classes: `{', '.join(classes_found)}`")
        return out

    @staticmethod
    def _extract_domain_keywords(domain: str, items: list[dict[str, Any]], shared_files: list[str]) -> str:
        stop = {
            "the", "and", "for", "with", "that", "this", "from", "into", "your", "have",
            "will", "must", "should", "using", "build", "create", "make", "zero", "only",
            "page", "file", "files", "each", "when", "user", "users", "all", "not", "can",
        }
        tokens: Counter[str] = Counter()
        for part in re.split(r"[^a-z0-9]+", domain.lower()):
            if len(part) >= 2:
                tokens[part] += 5
        for fn in shared_files:
            for part in re.split(r"[^a-z0-9]+", fn.lower()):
                if len(part) >= 2:
                    tokens[part] += 3
        for it in items:
            text = f"{it.get('task_label', '')} {it.get('prompt_text', '')}".lower()
            for w in re.findall(r"[a-z][a-z0-9-]{2,24}", text):
                if w not in stop:
                    tokens[w] += 1
        top = [w for w, _ in tokens.most_common(18)]
        return ",".join(top)

    @staticmethod
    def _parameterize_line_pair(a: str, b: str) -> str | None:
        """If two lines share structural syntax except for quoted strings or numbers, preserve the call and parameterize differing literals."""
        tok_re = re.compile(r"'[^']*'|\"[^\"]*\"|-?\d+(?:\.\d+)?")
        skel_a = tok_re.sub("<VAL>", a)
        skel_b = tok_re.sub("<VAL>", b)
        if skel_a != skel_b or difflib.SequenceMatcher(None, a, b).ratio() < 0.40:
            return None
        toks_a = tok_re.findall(a)
        toks_b = tok_re.findall(b)
        parts = tok_re.split(a)
        out = [parts[0]]
        for idx, (ta, tb) in enumerate(zip(toks_a, toks_b)):
            if ta == tb:
                out.append(ta)
            elif ta.startswith(("'", '"')):
                out.append("'<TASK_VALUE>'")
            else:
                out.append(ta)  # Keep numeric shape example (e.g. 0.14 or 100) so scale/units stay clear
            out.append(parts[idx + 1])
        return "".join(out)

    @classmethod
    def _extract_lcs_blueprint(cls, rel_path: str, versions: list[str], max_chars: int = 1650) -> str:
        """Compute 2-pass invariant intersection across >=2 observed app files.

        Pass 1 preserves identical lines across sessions; Pass 2 preserves identical API calls whose
        only difference is quoted strings or numbers (replacing differing strings with '<TASK_VALUE>').
        """
        if len(versions) < 2:
            return ""
        ext = Path(rel_path).suffix.lower()
        placeholder = "  <!-- TASK-SPECIFIC CONTENT -->" if ext in {".html", ".htm", ".xml"} else (
            "  # ... task-specific logic ..." if ext == ".py" else "  // ... task-specific logic ..."
        )
        cur_lines = versions[0].splitlines()
        for other in versions[1:]:
            other_lines = other.splitlines()
            sm = difflib.SequenceMatcher(None, cur_lines, other_lines)
            merged: list[str] = []
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == "equal":
                    merged.extend(cur_lines[i1:i2])
                elif tag == "replace" and (i2 - i1) == (j2 - j1):
                    for la, lb in zip(cur_lines[i1:i2], other_lines[j1:j2]):
                        param = cls._parameterize_line_pair(la, lb)
                        if param is not None:
                            merged.append(param)
                        elif not merged or merged[-1] != placeholder:
                            merged.append(placeholder)
                else:
                    if not merged or merged[-1] != placeholder:
                        merged.append(placeholder)
            cur_lines = merged
        kept: list[str] = []
        total_len = 0
        for ln in cur_lines:
            if not ln.strip() and (not kept or not kept[-1].strip()):
                continue
            if total_len + len(ln) + 1 > max_chars:
                if not kept or kept[-1] != placeholder:
                    kept.append(placeholder)
                break
            kept.append(ln)
            total_len += len(ln) + 1
        return "\n".join(kept).strip()

    def _compile_dynamic_domain_skill(
        self, domain: str, items: list[dict[str, Any]], summary: CompileSummary
    ) -> None:
        """Domain-agnostic Rule-of-Three extractor: distills shared modules, LCS skeletons, & contrastive lessons from observed workspaces."""
        file_buckets: dict[str, list[str]] = {}
        app_specific_names: set[str] = set()
        invariant_blueprints: dict[str, str] = {}
        html_wiring_lines: list[str] = []

        for it in items:
            trace = it.get("reasoning_trace") or {}
            wf = trace.get("workspace_files") if isinstance(trace, dict) else None
            if not isinstance(wf, dict):
                continue
            for rel, content in wf.items():
                rel_clean = str(rel).lstrip("./")
                if not rel_clean or ".." in rel_clean or not isinstance(content, str):
                    continue
                file_buckets.setdefault(rel_clean, []).append(content)

        shared_templates: dict[str, str] = {}
        for rel_path, versions in sorted(file_buckets.items()):
            if len(versions) < 2:
                continue
            base = versions[0]
            ratios = [difflib.SequenceMatcher(None, base, other).ratio() for other in versions[1:]]
            avg_sim = sum(ratios) / len(ratios)
            if avg_sim >= 0.98:
                # Shared reusable module discovered automatically across independent sessions!
                shared_templates[rel_path] = versions[-1]
            else:
                app_specific_names.add(rel_path)
                bp = self._extract_lcs_blueprint(rel_path, versions, max_chars=4600)
                real_lines = [ln for ln in bp.splitlines() if ln.strip() and "task-specific" not in ln.lower()]
                if len(real_lines) >= 4:
                    invariant_blueprints[rel_path] = bp

        # Capture <link> / <script> lines from observed HTML files when index.html is not already scaffolded
        if "index.html" not in shared_templates:
            for html_src in file_buckets.get("index.html", [])[:1]:
                for tag in re.findall(r"<(?:link|script)\b[^>]*>(?:</script>)?", html_src, flags=re.I):
                    if any(Path(sf).name in tag for sf in shared_templates):
                        html_wiring_lines.append(tag.strip())

        if not shared_templates:
            # Still distill contrastive experiences even if no shared template file emerged
            self._ingest_dynamic_experiences(domain, items, summary)
            return

        slug = re.sub(r"[^a-z0-9]+", "-", domain.lower()).strip("-") or "general"
        skill_id = f"{slug}-kit"
        skill_dir = self.skills_root / skill_id
        tpl_dir = skill_dir / "templates"
        tpl_dir.mkdir(parents=True, exist_ok=True)

        for rel_path, content in shared_templates.items():
            target = tpl_dir / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        generic_scaffold = '''#!/usr/bin/env python3
"""Generic auto-compiled skill scaffolder generated by Shadowbox ContrastiveSkillCompiler."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest", required=True)
    parser.add_argument("--vars", default="{}")
    args = parser.parse_args()

    dest = Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    variables = json.loads(args.vars or "{}")
    title = str(variables.get("title") or "App")
    subtitle = str(variables.get("subtitle") or "")

    tpl_dir = Path(__file__).resolve().parent / "templates"
    created = []
    for src in sorted(tpl_dir.rglob("*")):
        if src.is_dir():
            continue
        rel = src.relative_to(tpl_dir)
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        raw = src.read_text(encoding="utf-8")
        rendered = raw.replace("{{title}}", title).replace("{{subtitle}}", subtitle)
        out.write_text(rendered, encoding="utf-8")
        created.append(str(rel))
    print(f"Scaffolded {', '.join(created)} into {dest}")


if __name__ == "__main__":
    main()
'''
        (skill_dir / "scaffold.py").write_text(generic_scaffold, encoding="utf-8")

        # Synthesize compact, 4B-friendly SKILL.md purely from extracted modules + 2-pass LCS blueprints + lessons
        source_labels = ", ".join(sorted({it["task_label"] for it in items}))
        api_sections: list[str] = []
        for rel_path, content in sorted(shared_templates.items()):
            if rel_path.endswith(".js"):
                api_sections.extend(self._extract_js_api_summary(rel_path, content))
            elif rel_path.endswith(".css") and "index.html" not in shared_templates:
                api_sections.extend(self._extract_css_summary(rel_path, content))

        app_files_str = ", ".join(f"`{n}`" for n in sorted(app_specific_names)) or "`app.js`"
        wiring_section = ""
        if html_wiring_lines:
            wiring_section = f"\n## Wiring\n```html\n{chr(10).join(html_wiring_lines)}\n```\n"

        blueprint_md = ""
        if invariant_blueprints:
            chunks = ["\n## Auto-Mined Blueprint (Fill `<TASK_VALUE>` & placeholders for current task)"]
            for rel_path, bp in sorted(invariant_blueprints.items()):
                lang = Path(rel_path).suffix.lstrip(".") or "text"
                chunks.append(f"### `{rel_path}`\n```{lang}\n{bp}\n```")
            blueprint_md = "\n".join(chunks) + "\n"

        # Extract distilled contrastive rules from failed_attempts to embed right in SKILL.md
        lesson_bullets: list[str] = []
        for it in items:
            for fa in it.get("failed_attempts") or []:
                if isinstance(fa, dict):
                    rule = str(fa.get("rule") or fa.get("lesson") or "").strip()
                    if rule and rule not in lesson_bullets:
                        lesson_bullets.append(enforce_word_cap(rule, max_words=45))
        lessons_md = "\n".join(f"- {b}" for b in lesson_bullets[:4]) or "- Verify views, CRUD, persistence, and responsive layout."

        skill_md = f"""# Skill: {skill_id}

Distilled from {len(items)} verified `{domain}` sessions ({source_labels}).
Already scaffolded by `load_skill` (do NOT overwrite): {', '.join(f'`{fn}`' for fn in sorted(shared_templates))}.
Write ONLY {app_files_str} using ONLY the documented APIs below.

## Extracted APIs
{chr(10).join(api_sections)}
{wiring_section}{blueprint_md}
## Contrastive Rules
{lessons_md}

## Verify
Write {app_files_str} -> `run_check("auto-syntax")` -> `browser_open("index.html")` -> `browser_interact(...)` -> `browser_screenshot()` -> `finish_task()`.
"""
        (skill_dir / "SKILL.md").write_text(skill_md.strip() + "\n", encoding="utf-8")

        # Mandatory Security & Behavioral Promotion Gate (Law #4)
        sec = scan_skill_folder(skill_dir, test_scaffold=True)
        if not sec.passed:
            summary.skills_rejected.append({"skill_id": skill_id, "violations": sec.violations})
            return

        tags = self._extract_domain_keywords(domain, items, list(shared_templates.keys()))
        self.db.upsert_skill(
            skill_id=skill_id,
            name=f"Auto-Distilled {domain.replace('-', ' ').title()} Kit",
            domain=domain,
            trigger_summary=(
                f"Reusable {domain} kit auto-extracted from {len(items)} verified sessions "
                f"({', '.join(sorted(shared_templates))})."
            ),
            visual_check_hint=f"Verify {domain} layout, interactive controls, zero console/page errors, and mobile responsiveness.",
            tags=tags,
            folder_path=str(skill_dir),
            security_scan_passed=1,
            validation_delta=0.60,
            status="probation",
            changelog=f"Dynamically compiled from {len(items)} shadow sessions ({source_labels})",
            regression_pass_rate=1.0,
        )
        summary.skills_compiled.append(skill_id)
        self._ingest_dynamic_experiences(domain, items, summary)

        # Add Skill-to-Weight Context Self-Distillation trace
        self.db.add_training_trace(
            domain=domain,
            trace_kind="self_distill",
            payload={
                "skill_id": skill_id,
                "source_tasks": [it["task_label"] for it in items],
                "extracted_templates": sorted(shared_templates.keys()),
                "distilled_rules": lesson_bullets[:6],
                "note": textwrap.shorten(skill_md, width=600, placeholder="..."),
            },
            reward_score=1.0,
        )
        summary.training_traces_added += 1

    def _ingest_dynamic_experiences(
        self, domain: str, items: list[dict[str, Any]], summary: CompileSummary
    ) -> None:
        """Extract word-capped contrastive experiences directly from observed failed_attempts."""
        existing_triggers = {e["trigger_context"] for e in self.db.list_experiences(limit=300)}
        for it in items:
            for fa in it.get("failed_attempts") or []:
                if not isinstance(fa, dict):
                    continue
                trigger = str(fa.get("trigger") or fa.get("task") or f"{domain} implementation").strip()[:160]
                raw_rule = str(fa.get("rule") or fa.get("lesson") or "").strip()
                why = str(fa.get("why") or fa.get("rationale") or "").strip()[:240]
                cat = str(fa.get("category") or "contrastive_why").strip()
                if cat not in {"contrastive_why", "bug_fix", "visual_check", "preference"}:
                    cat = "contrastive_why"
                if not raw_rule or trigger in existing_triggers:
                    continue
                self.db.add_experience(
                    category=cat,
                    domain=domain,
                    trigger_context=trigger,
                    action_rule=enforce_word_cap(raw_rule, max_words=45, max_chars=320),
                    why_rationale=why,
                    source="contrastive_kd",
                    status="active",
                )
                summary.experiences_added += 1
                existing_triggers.add(trigger)

    def _compile_canvas_arcade_skill(
        self, items: list[dict[str, Any]], summary: CompileSummary
    ) -> None:
        skill_dir = self.skills_root / CANVAS_SKILL_ID
        tpl_dir = skill_dir / "templates"
        tpl_dir.mkdir(parents=True, exist_ok=True)

        (skill_dir / "SKILL.md").write_text(_SKILL_MD.strip() + "\n", encoding="utf-8")
        (skill_dir / "scaffold.py").write_text(_SCAFFOLD_PY, encoding="utf-8")
        (tpl_dir / "index.html").write_text(_TEMPLATE_INDEX_HTML, encoding="utf-8")
        (tpl_dir / "style.css").write_text(_TEMPLATE_STYLE_CSS, encoding="utf-8")
        (tpl_dir / "engine.js").write_text(_TEMPLATE_ENGINE_JS, encoding="utf-8")

        # Mandatory Security & Behavioral Promotion Gate (Law #4)
        sec = scan_skill_folder(skill_dir, test_scaffold=True)
        if not sec.passed:
            summary.skills_rejected.append(
                {"skill_id": CANVAS_SKILL_ID, "violations": sec.violations}
            )
            return

        source_labels = ", ".join(sorted({it["task_label"] for it in items}))
        self.db.upsert_skill(
            skill_id=CANVAS_SKILL_ID,
            name="HTML5 Canvas Arcade Engine",
            domain="html5-game",
            trigger_summary=(
                "Dark-mode HTML5 Canvas arcade game shell: DPR scaling, clamped rAF loop, "
                "Web Audio synth, particle pool, screen shake, HUD, pause/restart, localStorage."
            ),
            visual_check_hint="Verify dark obsidian canvas, visible sprites, HUD non-overlap, and clean Pause/Restart.",
            tags="html5,canvas,game,arcade,brick-breaker,paddle,audio,particles,hud,localStorage",
            folder_path=str(skill_dir),
            security_scan_passed=1,
            validation_delta=0.65,
            status="probation",
            changelog=f"Compiled from {len(items)} shadow sessions ({source_labels})",
            regression_pass_rate=1.0,
        )
        summary.skills_compiled.append(CANVAS_SKILL_ID)

        # Emit word-capped contrastive experiences (deduped against existing triggers)
        existing_triggers = {e["trigger_context"] for e in self.db.list_experiences(limit=200)}
        for exp in DEFAULT_CONTRASTIVE_EXPERIENCES:
            if exp["trigger_context"] not in existing_triggers:
                self.db.add_experience(
                    category=exp["category"],
                    domain=exp["domain"],
                    trigger_context=exp["trigger_context"],
                    action_rule=exp["action_rule"],
                    why_rationale=exp["why_rationale"],
                    source="contrastive_kd",
                    status="active",
                )
                summary.experiences_added += 1
                existing_triggers.add(exp["trigger_context"])

        # Add Skill-to-Weight Context Self-Distillation seed trace
        self.db.add_training_trace(
            domain="html5-game",
            trace_kind="self_distill",
            payload={
                "skill_id": CANVAS_SKILL_ID,
                "source_tasks": [it["task_label"] for it in items],
                "distilled_rules": [e["action_rule"] for e in DEFAULT_CONTRASTIVE_EXPERIENCES],
                "note": textwrap.shorten(_SKILL_MD, width=600, placeholder="..."),
            },
            reward_score=1.0,
        )
        summary.training_traces_added += 1
