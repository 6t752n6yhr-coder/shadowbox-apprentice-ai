# Shadow Task A (Composable Primitive A)
domain: html5-game
id: shadow_a_space_dodger
title: Orbital Space Dodger

## Prompt
Build a dark-mode HTML5 Canvas game called Orbital Space Dodger demonstrating:
1. Clean `requestAnimationFrame` loop with delta-time clamping (`Math.min(dt, 0.05)`) and single-loop lifecycle (`cancelAnimationFrame` before restart).
2. DPR-aware crisp Canvas scaling and smooth keyboard (`ArrowLeft`/`ArrowRight`, `A`/`D`) + mouse movement for a player spacecraft dodging falling asteroids.
3. Synthesized Web Audio API sound effects (thruster hum/dodge ping/collision thud) unlocked safely on the first user click.
4. Start screen (`#start-btn`), live HUD (`#score`, `#lives`, `#high-score`, `#status`), pause (`Escape`/`Space`), Game Over + clean `#restart-btn`, and `localStorage` high-score persistence.
5. Zero external CDN dependencies and zero console/page errors.
