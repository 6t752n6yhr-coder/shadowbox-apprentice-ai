# Shadow Task B (Composable Primitive B)
domain: html5-game
id: shadow_b_arena_shooter
title: Neon Arena Shooter

## Prompt
Build a dark-mode HTML5 Canvas arcade game called Neon Arena Shooter demonstrating:
1. Accurate AABB and circle-rectangle collision resolution between player projectiles, enemy drones, and arena walls.
2. Object-pooled particle bursts and subtle damped screen-shake juice when targets explode.
3. Clean finite state machine (`MENU -> PLAYING -> PAUSED -> GAME_OVER`) with `#start-btn`, `#pause-btn`, `#restart-btn`, and `Escape`/`Space` pause toggling.
4. Live HUD (`#score`, `#lives`, `#high-score`, `#status`), Web Audio API hit/shoot synth, responsive layout, and `localStorage` high-score persistence.
5. Zero external CDN dependencies and zero console/page errors.
