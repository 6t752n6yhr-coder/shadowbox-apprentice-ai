---
task_id: hard_3d_voxel_fps
domain: webgl-3d-fps
role: held_out_3d_shooter
---
Build a playable, zero-dependency **3D WebGL Voxel Arena First-Person Shooter** (`index.html`, CSS, JS — NO external CDN scripts or Three.js CDN) inspired by chunky voxel arcade FPS games (like Pixel Gun Arena):

1. **Real 3D WebGL Arena (`#gl` canvas):**
   - Perspective 3D camera (`FOV ~75°`) with textured voxel floor, perimeter walls, cover crates/pillars, central bastion platform, and vivid sky backdrop.
   - 3D first-person voxel weapon viewmodel rendered in the bottom-right with walk bob, recoil kick, and visible muzzle flash/tracer beams on fire.
   - At least 4 blocky 3D enemy bots patrolling and engaging across the arena with hit flashes, 3D voxel particle bursts on elimination, and automatic respawning.
2. **2D Arcade HUD Canvas (`#hud`) & Chunky Overlays:**
   - Chunky arcade Start Menu (`#start-btn` / PLAY), Pause Menu (`Escape` / `#pause-btn`, `#resume-btn`), and Game Over / Restart overlay (`#restart-btn`).
   - Crisp live HUD with center crosshair, top scoreboard (Player Kills / Match Timer / Best Kills), bottom-left HP bar (`100 HP`), bottom-right Ammo (`30 / 180`) + 3 switchable weapon slots (`1` Rifle, `2` Shotgun, `3` Plasma).
3. **Interactive Controls, Audio & Persistence:**
   - `W/A/S/D` movement + `ArrowLeft`/`ArrowRight` (and mouse look) rotation + `Space` jump + click or `F` to fire (raycast hit detection on enemy bots!) + `R` reload + `1/2/3` weapon swap + `Escape` pause.
   - Procedural Web Audio API sound effects (unlocked safely on first click) and `localStorage` best kills/score persistence.
   - Clean responsive layout at `1280x720` and `390x844` (`<= 4px` overflow) with zero `console.error` or uncaught `pageerror`.
