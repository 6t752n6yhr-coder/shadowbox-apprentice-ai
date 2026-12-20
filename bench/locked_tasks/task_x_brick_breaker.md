# Task X (HELD-OUT TARGET — NEVER LEAK TO SHADOW TASKS)
domain: html5-game
id: task_x_brick_breaker
title: Neon Brick Breaker

## Prompt
Build a polished, responsive, dark-mode HTML5 Canvas Brick Breaker game (`index.html`, `style.css`, `game.js` — plus any shared engine module) with:
1. Smooth paddle physics controlled via ArrowLeft/ArrowRight, A/D, or mouse/touch drag, with delta-time clamping (`dt <= 0.05`) and DPR-aware crisp `<canvas>` rendering.
2. Angle-based ball bounce off the paddle and walls, plus a multi-row grid of multi-hit neon bricks (tough bricks take 2 hits and shift color) and falling power-ups (e.g., wide paddle or extra score/life).
3. Synthesized Web Audio API sound effects (bounce, brick shatter, power-up, game over) safely unlocked on first user click/interaction (zero uncaught AudioContext errors).
4. Object-pooled particle bursts and subtle screen shake on brick breaks.
5. Clean state machine (`MENU -> PLAYING -> PAUSED -> GAME_OVER`) with:
   - Start overlay (`#start-btn`)
   - Live dark-mode HUD (`#score`, `#lives`, `#high-score`, `#status`) with zero overlap at both `1280x720` desktop and `390x844` mobile
   - Pause/Resume modal triggered by `Space` or `Escape` (or `#pause-btn`)
   - Game Over overlay with `#restart-btn` that cleanly resets score, lives, bricks, paddle, ball, and cancels any previous `requestAnimationFrame` loop
6. `localStorage` high-score persistence across page reloads.
7. Zero external CDN dependencies, zero uncaught `pageerror`, zero `console.error`.
