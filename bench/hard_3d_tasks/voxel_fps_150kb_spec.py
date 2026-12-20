"""16-Module, 160+ KB 3D WebGL Voxel Arena FPS ProjectSpec (inspired by pixel-gun-arena.html).

Used identically for BOTH:
  - Frontier Teacher Reference generation (live Gemini Helium / Hydrogen)
  - Local 4B Post-Learning generation (Qwen3.5-4B + LoRA + Distilled Subsystem Memory)

Zero pre-built implementation templates: every module is authored from scratch and verified
by strict syntax + isolated Node.js contract tests + the 10-check Playwright WebGL Oracle.
"""

from __future__ import annotations

from core.orchestrator import ModuleSpec, ProjectSpec

SHARED_CONTRACTS_MD = """# VOXEL ARENA 3D — Shared Multi-Module Architecture Contracts (`window.FPS`)

1. **Global Namespace:** Every JS module begins with `window.FPS = window.FPS || {};` and attaches its subsystem cleanly onto `window.FPS.<Sub>`:
   - `window.FPS.Math3D` (`src/math3d.js`): PRNG, scalar math, Vec3, column-major Float32Array 4x4 matrices, color helpers, `localStorage` profile (`loadProfile`, `saveProfile`).
   - `window.FPS.Textures` (`src/textures.js`): 256x256 procedural 16x16 pixel-art texture atlas (`buildAtlas()`, `getTileUV(name)`, `TILE_NAMES`, `drawTilePreview(ctx, name, x, y, size)`).
   - `window.FPS.Renderer` (`src/renderer.js`): `MeshBuf` class (dynamic/static vertex/index builder with 6-face voxel boxes, rotated boxes, quads, beams) + `WebGLRenderer` class (`init(canvas, atlasCanvas)`, `resize()`, `uploadStatic(meshBuf)`, `render(viewProj, camPos, dynBuf, alphaBuf, viewmodelBuf, viewmodelProj, skyRgb, fogRgb, fogNear, fogFar)`).
   - `window.FPS.Weapons` (`src/weapons.js`): `WEAPON_TABS` (`['Primary','Backup','Melee','Special','Sniper']`), `WEAPONS` (>=15 distinct weapons), `SKINS` (8 character skins), `getWeapon(id)`, `getWeaponsByTab(tab)`, `defaultLoadout()`.
   - `window.FPS.WorldBuilder` (`src/world_builder.js`): `World` class (`box`, `wall`, `pillar`, `crate`, `stairs`, `bridge`, `arch`, `pad`, `water`, `spawn`, `pickup`, `compile()` -> `{ mesh, solids, pads, waters, spawns, pickups, bounds }`).
   - `window.FPS.Maps` (`src/maps.js`): `MAPS` (4 multi-level arenas: `courtyard`, `bunker`, `skybridge`, `foundry`), `getMap(id)`, `buildMap(id)` -> compiled world object + metadata (`id`, `name`, `sky`, `fog`, `fogNear`, `fogFar`, `sunDir`, `bounds`).
   - `window.FPS.Physics` (`src/physics.js`): Constants (`P_RADIUS`, `P_HEIGHT`, `P_CROUCH`, `P_EYE`, `GRAVITY`), `boxOverlap`, `playerAABB`, `hitsWorld`, `movePlayer(p, dt, input, world)`, `rayWorld(ox, oy, oz, dx, dy, dz, maxT, world)`, `rayPlayer(p, ox, oy, oz, dx, dy, dz, maxT)`, `castRay(ox, oy, oz, dx, dy, dz, maxT, world, players, ignoreId)`, `losClear(ax, ay, az, bx, by, bz, world)`.
   - `window.FPS.Characters` (`src/characters.js`): `drawCharacter(mb, player, camDist, timeSec)`, `drawGunModel(mb, mat4, weapon, light, scale)`, `drawViewmodel(mb, player, dt, timeSec)`, `muzzleOf(player)`.
   - `window.FPS.Audio` (`src/audio.js`): Singleton instance directly on `window.FPS.Audio` (`FPS.Audio.unlock()`, `FPS.Audio.setMuted(bool)`, `FPS.Audio.setVolume(v)`, `FPS.Audio.sfx(name, vol)` — call methods directly on `FPS.Audio`, NOT on `AudioEngine` class!).
   - `window.FPS.Combat` (`src/combat.js`): `createCombatState()`, `spawnParticle`, `bloodBurst`, `sparkBurst`, `smokePuff`, `addTracer`, `updateEffects(state, dt)`, `spawnProjectile`, `updateProjectiles(state, game, dt)`, `explode`, `tryFire(game, player, dt)`, `fireWeapon(game, player)`, `startReload(game, player)`, `swapTo(game, player, slot)`, `applyDamage(game, target, dmg, byId, cause)`, `respawnPlayer(game, player)`, `initPickups(game)`, `updatePickups(game, dt)`, `addKillFeed(game, killer, victim, cause)`, `addToast(game, msg)`.
   - `window.FPS.Bots` (`src/bots.js`): `BOT_DIFFICULTIES` (Rookie, Veteran, Ace), `makeBot(id, name, difficulty, skinIdx, loadout)`, `botThink(bot, game, dt)` returning `{ fwd, right, jump, crouch, fire, reload, swapSlot, yaw, pitch }`.
   - `window.FPS.HUD` (`src/hud.js`): `init(canvas)`, `resize()`, `worldToScreen(x, y, z, viewProj, w, h)`, `drawHUD(game, dt)`.
   - `window.FPS.Input` (`src/input.js`): `init(glCanvas, callbacks)`, `gather(dt)` returning `{ fwd, right, jump, crouch, fire, reload, swapSlot, yawDelta, pitchDelta }`, `isPointerLocked()`, `requestPointer()`, `releasePointer()`, `applyTouchMode()`.
   - `window.FPS.App` (`src/ui_and_game.js`): Full chunky arcade menus (Main, Map Select, Loadout Armory, Skins, Settings), match lifecycle (`startMatch`, `stepGame`, `renderFrame`, `togglePause`, `endMatch`, `restart`), and `window.__SHADOWBOX_FPS__` oracle hook (`getState()`, `restart()`, `setWeapon(slot)`).

2. **Coordinate System:** Right-handed Y-up. Floor at `y = 0`. Player eye at `p.y + eyeHeight`. Camera looks along `forward = [-sin(yaw)*cos(pitch), sin(pitch), -cos(yaw)*cos(pitch)]`, `right = [cos(yaw), 0, -sin(yaw)]`.

3. **Required DOM IDs (for UI + Oracle):**
   - Canvases: `<canvas id="gl">`, `<canvas id="hud">`
   - Overlays: `#start-overlay` (visible on load, hidden via `.hidden` when match starts), `#pause-overlay` (`.hidden` initially, toggled by `Escape`), `#gameover-overlay` (`.hidden` initially), `#touch` (mobile controls).
   - Buttons: `#start-btn` (immediately starts match on click!), `#resume-btn`, `#restart-btn`, `#again-btn`, `#menu-btn`.
   - Instrumentation: `window.__SHADOWBOX_FPS__.getState()` MUST return `{ mode: 'menu'|'playing'|'paused'|'gameover', mapId, hp, maxHp, armor, kills, deaths, bestKills, ammo, reserve, weaponIndex, weaponName, shotsFired, botsAlive, timeLeft }`.

4. **Strict Offline & WebGL Hygiene:**
   - Zero external HTTPS scripts/fonts/CDN links.
   - `glCanvas.getContext('webgl', { antialias: false, preserveDrawingBuffer: true }) || glCanvas.getContext('experimental-webgl', { antialias: false, preserveDrawingBuffer: true })`.
   - Safe responsive layout at `1280x720` AND `390x844` (`document.documentElement.scrollWidth <= window.innerWidth + 2`).
"""


def build_voxel_fps_150kb_spec(project_id: str = "voxel_fps_150kb") -> ProjectSpec:
    """Return the complete 16-module, >= 160 KB 3D Voxel Arena FPS specification."""
    modules = [
        ModuleSpec(
            path="styles.css",
            purpose="Chunky voxel arcade UI styling, armory grids, HUD overlays, and responsive mobile layout",
            min_bytes=8500,
            max_tokens=3600,
            required_exports=["#gl", "#hud", "#start-overlay", "#pause-overlay", "#gameover-overlay", ".hidden", "#touch"],
            subsystem_tags=["css", "arcade-ui", "responsive", "mobile-touch"],
            spec="""Build the complete chunky voxel arcade stylesheet (`styles.css`, >= 9 KB) matching retro pixel-art 3D arena FPS games:
- Strict box-sizing reset, `html, body { width: 100%; height: 100%; overflow: hidden; margin: 0; }` so desktop (`1280x720`) and mobile (`390x844`) have ZERO horizontal overflow (`scrollWidth <= innerWidth`).
- Full-viewport layered `#gl` (z-index: 1) and `#hud` (z-index: 2, pointer-events: none) canvases with `image-rendering: pixelated`.
- Chunky bevel-bordered arcade overlays (`.overlay`, `.overlay.dark`, `.overlay.hidden { display: none !important; }`) with sky-gradient backdrop on menu, dark translucent pause/gameover panels, crisp pixel drop shadows (`box-shadow: inset 0 0 0 4px ..., 0 8px 0 #0A1520`).
- Main menu layout (`.shell`, `.pane`, `.pane-wide`), chunky 3D arcade buttons (`.btn`, `.btn.go`, `.btn.hot`, `.btn.gold`, `.btn.dim`, `.btn.sm`, hover/active press offset).
- Top navigation tabs (`.nav-tabs`, `.tab-btn`, `.tab-btn.active`), Map Picker grid (`.map-grid`, `.map-card`, `.map-card.selected`, `.map-thumb`), Loadout Armory 5-tab selector & weapon cards (`.armory-grid`, `.weapon-card`, `.weapon-stats`, `.stat-bar`, `.stat-fill`), Character Skin grid (`.skin-grid`, `.skin-card`), Settings rows (`.setting-row`, range sliders, toggle pills), and Match Summary scoreboard table (`.score-table`).
- Responsive mobile dual-stick & action button styles inside `#touch` (`.touch-zone`, `.stick-base`, `.stick-knob`, `.touch-btn`, `.touch-fire`, `.touch-jump`, `.touch-reload`, `.touch-slots`) hidden on non-touch desktop unless enabled.
- `@media (max-width: 720px)` and `@media (max-width: 440px)` rules ensuring every menu card, grid, header, and button scales cleanly within `390px` width without overflowing.""",
        ),
        ModuleSpec(
            path="src/math3d.js",
            purpose="Deterministic PRNG, scalar/Vec3 math, full 4x4 column-major Float32Array matrix library, color utilities, and localStorage profile persistence",
            min_bytes=8500,
            max_tokens=3600,
            required_exports=["window.FPS.Math3D", "mat4Perspective", "mat4LookAt", "mat4Mul", "loadProfile", "saveProfile"],
            subsystem_tags=["math3d", "matrix", "vec3", "localStorage"],
            spec="""Build `src/math3d.js` (>= 9 KB) attaching `window.FPS.Math3D`:
- Deterministic PRNG factory `mulberry32(seed)` and `hash2(x, y, seed)`.
- Scalar helpers: `clamp(v, lo, hi)`, `lerp(a, b, t)`, `smoothstep(a, b, x)`, `normAngle(a)`, `angleDiff(a, b)`, `degToRad(d)`, `radToDeg(r)`, `randRange(lo, hi)`.
- Color helpers: `hexToRgb(hex)` (returning `[r,g,b]` in `0..1`), `rgbToHex(r,g,b)`, `shadeRgb(rgb, factor)`, `mixRgb(a, b, t)`.
- Full `Vec3` helpers: `vec3(x,y,z)`, `v3Add`, `v3Sub`, `v3Scale`, `v3Dot`, `v3Cross`, `v3Len`, `v3Norm`, `v3Dist`, `v3Lerp`, `forwardFromYawPitch(yaw, pitch)`, `rightFromYaw(yaw)`.
- Complete WebGL column-major `Float32Array(16)` 4x4 matrix suite:
  `mat4Create()`, `mat4Identity(out)`, `mat4Copy(out, a)`, `mat4Mul(out, a, b)`, `mat4Translate(out, a, x, y, z)`, `mat4Scale(out, a, x, y, z)`, `mat4RotateX(out, a, rad)`, `mat4RotateY(out, a, rad)`, `mat4RotateZ(out, a, rad)`, `mat4Perspective(out, fovRad, aspect, near, far)`, `mat4LookAt(out, ex, ey, ez, cx, cy, cz, ux, uy, uz)`, `mat4Ortho(out, l, r, b, t, n, f)`, `mat4TransformPoint(m, x, y, z)`, `mat4Project(m, x, y, z)` returning `{ x, y, z, w, ndcX, ndcY, ndcZ, visible }`, `mat4FromTRS(out, pos, rotXYZ, scale)`.
- `localStorage` profile store (`STORAGE_KEY = 'voxel_arena_3d_profile_v1'`): `defaultProfile()`, `loadProfile()`, `saveProfile(profile)`, `recordMatchStats(kills, deaths, won, mapId)` safely wrapped in try/catch.""",
            contract_test_js="""
const M = window.FPS.Math3D;
assert(M, 'FPS.Math3D missing');
assert.strictEqual(M.clamp(15, 0, 10), 10);
assert.strictEqual(M.lerp(0, 10, 0.25), 2.5);
const id = M.mat4Identity(M.mat4Create());
assert.strictEqual(id.length, 16);
assert.strictEqual(id[0], 1); assert.strictEqual(id[15], 1);
const persp = M.mat4Perspective(M.mat4Create(), Math.PI / 3, 16 / 9, 0.1, 200);
assert(persp[0] > 0 && persp[5] > 0 && persp[11] === -1, 'invalid perspective matrix');
const view = M.mat4LookAt(M.mat4Create(), 0, 2, 5, 0, 2, 0, 0, 1, 0);
const vp = M.mat4Mul(M.mat4Create(), persp, view);
const proj = M.mat4Project(vp, 0, 2, 0);
assert(proj && Math.abs(proj.ndcX) < 0.01 && Math.abs(proj.ndcY) < 0.01, 'center point should project to NDC origin');
const prof = M.loadProfile();
prof.bestKills = 12;
M.saveProfile(prof);
assert.strictEqual(M.loadProfile().bestKills, 12);
""",
        ),
        ModuleSpec(
            path="src/textures.js",
            purpose="Procedural 256x256 pixel-art texture atlas (16x16 grid of 16x16 hand-crafted pixel tiles) + UV registry",
            depends_on=["src/math3d.js"],
            min_bytes=11500,
            max_tokens=3800,
            required_exports=["window.FPS.Textures", "buildAtlas", "getTileUV", "TILE_NAMES"],
            subsystem_tags=["textures", "pixel-art", "canvas-atlas", "webgl"],
            spec="""Build `src/textures.js` (>= 12 KB) attaching `window.FPS.Textures`:
- Constructs a 256x256 offscreen `<canvas>` divided into a 16x16 grid of crisp 16x16 pixel-art tiles (`ATLAS_SIZE = 256`, `TILE_PX = 16`, `GRID_COLS = 16`).
- Provide rich procedural pixel-painting primitives (`fillNoise`, `drawBrickPattern`, `drawCratePattern`, `drawMetalPlate`, `drawCircuitNeon`, `drawHazardStripes`, `drawStoneBlock`, `drawWaterRipples`, `drawLavaGlow`, `drawGrassTop`, `drawSandDunes`, `drawWoodPlanks`, `drawGlassWindow`, `drawPickupIcon`, `drawFaceTile`).
- Paint at least **24 named distinct pixel tiles** in `TILE_NAMES` / `TILE_INDEX`:
  `stone`, `stoneDark`, `brick`, `brickDark`, `cobble`, `wood`, `planks`, `crate`, `metal`, `metalDark`, `hazard`, `neonBlue`, `neonPink`, `neonGreen`, `gold`, `grass`, `dirt`, `sand`, `obsidian`, `water`, `lava`, `glass`, `jumpPad`, `heart`, `shieldTex`, `ammoTex`, `target`, `foliage`, `roofTile`, `concrete`.
- `buildAtlas()` creates, paints, caches, and returns `{ canvas, width: 256, height: 256, tilePx: 16, grid: 16 }`.
- `getTileUV(name)` returns `{ u0, v0, u1, v1, col, row }` with tiny sub-pixel inset (`0.001`) to eliminate atlas bleeding, falling back cleanly to `'stone'` if an unknown name is passed.
- `drawTilePreview(ctx, tileName, x, y, size)` draws a crisp nearest-neighbor zoomed tile onto a 2D UI canvas.""",
            contract_test_js="""
const T = window.FPS.Textures;
assert(T && typeof T.buildAtlas === 'function', 'FPS.Textures missing');
const atlas = T.buildAtlas();
assert.strictEqual(atlas.width, 256);
assert.strictEqual(atlas.height, 256);
assert(Array.isArray(T.TILE_NAMES) && T.TILE_NAMES.length >= 20, 'need >= 20 named tiles');
for (const name of ['stone', 'brick', 'crate', 'metal', 'neonBlue', 'grass', 'lava', 'water', 'jumpPad', 'heart', 'shieldTex', 'ammoTex']) {
  const uv = T.getTileUV(name);
  assert(uv && uv.u0 >= 0 && uv.u1 <= 1 && uv.u1 > uv.u0 && uv.v1 > uv.v0, 'invalid UV for ' + name);
}
const fallback = T.getTileUV('nonexistent_tile_xyz');
assert(fallback && fallback.u1 > fallback.u0, 'unknown tile must fallback cleanly');
""",
        ),
        ModuleSpec(
            path="src/renderer.js",
            purpose="Zero-dependency WebGL 1.0 voxel renderer, shaders with directional shading + distance fog, and MeshBuf geometry builder",
            depends_on=["src/math3d.js", "src/textures.js"],
            min_bytes=12000,
            max_tokens=3800,
            required_exports=["window.FPS.Renderer", "MeshBuf", "WebGLRenderer"],
            subsystem_tags=["webgl", "shaders", "mesh-buffer", "renderer"],
            spec="""Build `src/renderer.js` (>= 12.5 KB) attaching `window.FPS.Renderer`:
- `MeshBuf` class (pre-allocated typed arrays `Float32Array` for interleaved vertex buffer `[x, y, z, u, v, r, g, b, a, useTex]` = 10 floats/vertex, plus `Uint16Array` or `Uint32Array` indices with safe auto-growth or capacity guard):
  - `reset()` resets vertex/index cursors to 0 with zero GC allocations per frame.
  - `pushVertex(x, y, z, u, v, r, g, b, a, useTex)` returns vertex index.
  - `pushQuad(p0, p1, p2, p3, uv, rgb, alpha, useTex)` adds 2 triangles (6 indices).
  - `addBox(x, y, z, w, h, d, tileOrTiles, tintRgb, alpha)` builds an axis-aligned 6-face voxel box centered on `(x, y, z)` or min-corner `(x, y, z)` — document and use **min-corner `(x, y, z)` with dimensions `(w, h, d)`** consistently everywhere, with per-face directional lighting (`top: 1.0`, `bottom: 0.55`, `+X/-X: 0.82`, `+Z/-Z: 0.72`) and UV tiling proportional to face dimensions!
  - `addTransformedBox(mat4, cx, cy, cz, w, h, d, tile, tintRgb, alpha)` builds a centered box transformed by a 4x4 matrix (used for articulated characters, swinging limbs, held 3D weapons, and first-person viewmodels!).
  - `addBeam(x0, y0, z0, x1, y1, z1, thickness, rgb, alpha)` builds a crossed-quad 3D tracer/laser beam between two 3D points.
  - `addBillboard(x, y, z, size, camRight, camUp, tile, tintRgb, alpha)` builds a camera-facing voxel particle or pickup sprite.
  - `vertexCount()`, `indexCount()`, `sliceVertices()`, `sliceIndices()`.
- `WebGLRenderer` class:
  - `init(canvas, atlasCanvas)`: acquires `webgl` / `experimental-webgl` with `{ antialias: false, preserveDrawingBuffer: true }`, compiles & links textured+tinted+fogged vertex/fragment shaders (exponential/linear distance fog blending toward `uFogColor`, alpha discard `< 0.1`, nearest-neighbor `TEXTURE_2D` atlas upload), creates static + dynamic VBO/IBO pairs.
  - `resize()`: synchronizes canvas drawing buffer with CSS client dimensions (clamped DPR `<= 1.5` for crisp fast rendering).
  - `uploadStatic(meshBuf)`: uploads arena static geometry once per match (`STATIC_DRAW`).
  - `render(viewProj, camPos, dynBuf, alphaBuf, viewmodelBuf, viewmodelProj, skyRgb, fogRgb, fogNear, fogFar)`:
    1. Clears color & depth buffer with `skyRgb`.
    2. Draws static world mesh + dynamic opaque mesh (`dynBuf`: bots, pickups, solid projectiles) with `DEPTH_TEST` enabled.
    3. Draws alpha/effects mesh (`alphaBuf`: tracers, explosions, particles, water) with `BLEND` (`SRC_ALPHA`, `ONE_MINUS_SRC_ALPHA`) and `depthMask(false)`.
    4. Clears depth buffer and renders first-person 3D weapon viewmodel (`viewmodelBuf`) with `viewmodelProj` so the gun NEVER clips through arena walls!""",
            contract_test_js="""
const R = window.FPS.Renderer;
const M = window.FPS.Math3D;
const T = window.FPS.Textures;
assert(R && R.MeshBuf && R.WebGLRenderer, 'FPS.Renderer exports missing');
const mb = new R.MeshBuf(2048);
mb.addBox(0, 0, 0, 2, 3, 4, 'brick', [1, 1, 1], 1);
assert(mb.vertexCount() === 24 && mb.indexCount() === 36, 'addBox should emit 24 verts / 36 indices');
const id = M.mat4Identity(M.mat4Create());
mb.addTransformedBox(id, 0, 1, 0, 1, 1, 1, null, [1, 0.5, 0.2], 1);
assert(mb.vertexCount() === 48 && mb.indexCount() === 72, 'addTransformedBox failed');
mb.addBeam(0, 1, 0, 0, 1, -10, 0.08, [1, 0.9, 0.2], 0.9);
assert(mb.vertexCount() > 48, 'addBeam should add vertices');
const cv = document.getElementById('gl');
const glr = new R.WebGLRenderer();
glr.init(cv, T.buildAtlas().canvas);
glr.uploadStatic(mb);
glr.render(id, [0, 2, 5], mb, mb, mb, id, [0.4, 0.7, 0.95], [0.4, 0.7, 0.95], 15, 90);
""",
        ),
        ModuleSpec(
            path="src/weapons.js",
            purpose="5-tab weapon arsenal (15+ distinct voxel weapons with 3D model parts) + 8 character skins",
            depends_on=["src/math3d.js"],
            min_bytes=12000,
            max_tokens=3800,
            required_exports=["window.FPS.Weapons", "WEAPON_TABS", "WEAPONS", "SKINS", "getWeapon", "defaultLoadout"],
            subsystem_tags=["weapons", "skins", "content-tables", "loadout"],
            spec="""Build `src/weapons.js` (>= 12.5 KB) attaching `window.FPS.Weapons`:
- `WEAPON_TABS = ['Primary', 'Backup', 'Melee', 'Special', 'Sniper']` (5 weapon categories just like Pixel Gun Arena).
- `WEAPONS`: Array of **16 distinct, balanced weapons** (at least 3 per tab):
  - **Primary:** `pulse_rifle` (Assault Rifle), `tactical_smg` (Rapid SMG), `voxel_shotgun` (Pump Shotgun, 7 pellets), `heavy_lmg` (Minigun/LMG)
  - **Backup:** `pixel_pistol` (Sidearm), `dual_blasters` (Fast Energy Pistols), `magnum_revolver` (High-damage Hand Cannon)
  - **Melee:** `pixel_blade` (Combat Knife/Sword), `cyber_katana` (Long Reach Katana), `titan_hammer` (Shock Hammer)
  - **Special:** `plasma_cannon` (Plasma Beam/Bolt), `rocket_launcher` (Explosive Rocket with splash radius), `cryo_flamer` (Short-range Rapid Stream)
  - **Sniper:** `rail_sniper` (High-velocity Railgun), `scout_rifle` (Semi-auto Marksman), `void_lance` (Piercing Laser Sniper)
- Every weapon object MUST have: `id`, `name`, `tab`, `slotIndex` (0..4), `kind` (`'hitscan'|'projectile'|'melee'|'beam'`), `damage`, `headshotMul`, `rpm`, `magSize`, `reserve`, `reloadSec`, `pellets`, `spread`, `range`, `recoil`, `projSpeed`, `splashRadius`, `tracerColor` (`[r,g,b]`), `sfx`, `desc`, and `parts` (array of 3D voxel box descriptors `[cx, cy, cz, w, h, d, hexColor]` describing barrel, body, magazine, stock, grip, sight, muzzle accent so both 3D viewmodels and 2D Armory canvas previews render distinct recognizable pixel guns!).
- `SKINS`: Array of **8 distinct chunky voxel character skins** (`Ranger`, `Cyber Knight`, `Crimson SpecOps`, `Neon Ninja`, `Golden Paladin`, `Hazard Engineer`, `Arctic Sniper`, `Obsidian Bot`), each with `id`, `name`, `head`, `face`, `visor`, `torso`, `accent`, `arms`, `legs`, `boots`.
- Helpers: `getWeapon(id)`, `getWeaponsByTab(tab)`, `getSkin(idOrIdx)`, `defaultLoadout()` (returns 5 weapon IDs, one per tab), `randomLoadout()`, `weaponStatRatings(w)` (normalized 0..100 `{ power, fireRate, accuracy, mobility }` for Armory UI bars).""",
            contract_test_js="""
const W = window.FPS.Weapons;
assert(W && Array.isArray(W.WEAPONS) && W.WEAPONS.length >= 15, 'need >= 15 weapons');
assert.strictEqual(W.WEAPON_TABS.length, 5);
assert(Array.isArray(W.SKINS) && W.SKINS.length >= 8, 'need >= 8 skins');
for (const tab of W.WEAPON_TABS) {
  const list = W.getWeaponsByTab(tab);
  assert(list.length >= 3, 'tab ' + tab + ' needs >= 3 weapons');
}
const lo = W.defaultLoadout();
assert.strictEqual(lo.length, 5);
for (const wid of lo) {
  const w = W.getWeapon(wid);
  assert(w && w.damage > 0 && w.rpm > 0 && Array.isArray(w.parts) && w.parts.length >= 3, 'invalid weapon ' + wid);
}
""",
        ),
        ModuleSpec(
            path="src/world_builder.js",
            purpose="Voxel World geometry & collision builder (boxes, walls, pillars, stairs, bridges, arches, jump pads, water, spawns, pickups)",
            depends_on=["src/math3d.js", "src/textures.js", "src/renderer.js"],
            min_bytes=9500,
            max_tokens=3600,
            required_exports=["window.FPS.WorldBuilder", "World"],
            subsystem_tags=["world-builder", "geometry", "aabb", "level-design"],
            spec="""Build `src/world_builder.js` (>= 10 KB) attaching `window.FPS.WorldBuilder`:
- `World` class constructing both render geometry (`MeshBuf`) AND exact collision/gameplay volumes:
  - Internal arrays: `solids` (`{ x0, y0, z0, x1, y1, z1, tile, climbable? }`), `visuals` (decorative non-colliding blocks), `pads` (`{ x0, y0, z0, x1, y1, z1, vy, vx, vz }`), `waters` (`{ x0, y0, z0, x1, y1, z1, kind: 'water'|'lava' }`), `spawns` (`{ x, y, z, yaw }`), `pickups` (`{ x, y, z, kind: 'health'|'armor'|'ammo' }`), `waypoints` (`{ x, y, z }` for bot navigation).
  - Builder methods (all chainable returning `this`):
    - `box(x, y, z, w, h, d, tile, tint, solid=true)`: adds block to geometry + `solids` if `solid`.
    - `floor(bounds, tile, thickness=1)`: creates arena ground slab `[-bounds, -thickness, -bounds]` size `[bounds*2, thickness, bounds*2]`.
    - `perimeterWalls(bounds, height, tile, trimTile)`: encloses the arena on 4 sides with trim accents.
    - `pillar(cx, y, cz, width, height, tile, capTile)`: vertical support pillar with decorative base & cap.
    - `crate(x, y, z, size=1.6, tile='crate')`: cover crate.
    - `crateCluster(x, y, z, seed)`: tactical stacked cover cluster.
    - `stairs(x, y, z, width, totalHeight, steps, dir, tile)`: stepped climbable staircase along `'n'|'s'|'e'|'w'` where each step height <= 0.45m so player/bots smoothly step up!
    - `bridge(x0, y, z0, x1, z1, width, tile, railTile)`: elevated walkway with side safety rails.
    - `tower(cx, y, cz, w, h, tile, accentTile)`: multi-story sniper/vantage tower with open windows.
    - `arch(cx, y, cz, span, height, thickness, axis, tile)`: walkable archway.
    - `pad(cx, y, cz, vy=13.5)`: glowing neon jump pad (`jumpPad` tile).
    - `water(x, y, z, w, h, d, kind='water')`: translucent water or damaging lava pool.
    - `spawn(x, y, z, yaw=0)`: spawn point + automatic bot waypoint.
    - `pickup(x, y, z, kind)`: health/armor/ammo pickup anchor.
    - `waypoint(x, y, z)`: AI patrol node.
  - `compile(bounds)`: bakes all solid + decorative geometry into one static `MeshBuf` and returns `{ mesh, alphaMesh, solids, pads, waters, spawns, pickups, waypoints, bounds }`.""",
            contract_test_js="""
const WB = window.FPS.WorldBuilder;
assert(WB && WB.World, 'WorldBuilder.World missing');
const w = new WB.World();
w.floor(20, 'stone').perimeterWalls(20, 6, 'brick', 'stoneDark').crate(2, 0, 2, 1.5, 'crate');
w.stairs(-5, 0, 0, 3, 2.4, 6, 'e', 'cobble').pad(0, 0, -6, 14).spawn(0, 0.2, 8, 0).pickup(4, 0.5, 4, 'health');
const compiled = w.compile(20);
assert(compiled.mesh.vertexCount() > 100, 'compiled mesh too small');
assert(compiled.solids.length >= 10, 'expected solid AABBs');
assert.strictEqual(compiled.pads.length, 1);
assert.strictEqual(compiled.spawns.length, 1);
assert.strictEqual(compiled.pickups.length, 1);
""",
        ),
        ModuleSpec(
            path="src/maps.js",
            purpose="4 handcrafted multi-level 3D voxel arenas (Sunset Courtyard, Cyber Bunker, Sky Bridge, Lava Foundry)",
            depends_on=["src/math3d.js", "src/textures.js", "src/renderer.js", "src/world_builder.js"],
            min_bytes=13000,
            max_tokens=4000,
            required_exports=["window.FPS.Maps", "MAPS", "getMap", "buildMap"],
            subsystem_tags=["maps", "arenas", "level-design"],
            spec="""Build `src/maps.js` (>= 13.5 KB) attaching `window.FPS.Maps`:
- Define **4 rich, visually distinct, multi-level playable 3D voxel arenas** in `MAPS`:
  1. `courtyard` (**Sunset Courtyard**): Warm sunset sky `[0.95, 0.58, 0.34]`, warm amber fog, brick & stone medieval/arcade plaza (`bounds: 24`), central raised bastion with 4 corner staircases, twin sniper watchtowers, perimeter battlements, wooden crate clusters, fountain/water channel, 2 jump pads, >= 8 spread spawn points, >= 6 pickups, >= 12 AI waypoints.
  2. `bunker` (**Cyber Bunker**): Deep neon dusk sky `[0.09, 0.14, 0.26]`, cyan-indigo fog, metal & obsidian sci-fi arena (`bounds: 24`), central glowing neon reactor core with catwalk bridges, upper perimeter ledges with ramps, hazard-striped cover bunkers, 4 jump pads launching onto catwalks, >= 8 spawns, >= 6 pickups, >= 12 waypoints.
  3. `skybridge` (**Sky Citadel**): Bright azure daylight sky `[0.38, 0.78, 0.96]`, crisp sky fog, twin elevated stone castles connected by 3 wide multi-tier sky bridges (`bounds: 26`), central pagoda island, archways, grass/gold trim courtyards, jump pads across gaps, >= 8 spawns, >= 6 pickups, >= 12 waypoints.
  4. `foundry` (**Lava Foundry**): Dramatic volcanic ember sky `[0.28, 0.10, 0.08]`, orange haze fog, obsidian & steel industrial smelter (`bounds: 24`), recessed lava channels (`kind: 'lava'`) spanned by metal grating bridges, central forge platform with stairs, heavy crate cover, jump pads, >= 8 spawns, >= 6 pickups, >= 12 waypoints.
- IMPORTANT: Ensure EVERY spawn point sits strictly on clear open ground (`y >= 0.05` and NOT inside any solid AABB!) and faces inward toward the central action so the opening 3D frame looks immediately vivid and unobstructed!
- `getMap(id)` returns map definition (defaulting to `MAPS[0]`).
- `buildMap(id)` executes `map.build(new World())`, compiles it, and returns the enriched arena object (`id`, `name`, `subtitle`, `sky`, `fog`, `fogNear`, `fogFar`, `bounds`, `mesh`, `alphaMesh`, `solids`, `pads`, `waters`, `spawns`, `pickups`, `waypoints`).
- `drawMapThumbnail(ctx, mapId, w, h)` draws a crisp top-down 2D tactical blueprint preview of the map's solids, waters, pads, and spawns onto a menu card canvas.""",
            contract_test_js="""
const Maps = window.FPS.Maps;
assert(Maps && Array.isArray(Maps.MAPS) && Maps.MAPS.length === 4, 'need 4 maps');
for (const m of Maps.MAPS) {
  const built = Maps.buildMap(m.id);
  assert(built && built.mesh && built.mesh.vertexCount() > 300, 'map ' + m.id + ' mesh too sparse');
  assert(built.solids.length >= 20, 'map ' + m.id + ' needs rich multi-level geometry');
  assert(built.spawns.length >= 6, 'map ' + m.id + ' needs >= 6 spawns');
  assert(built.pickups.length >= 4, 'map ' + m.id + ' needs >= 4 pickups');
  assert(built.waypoints.length >= 8, 'map ' + m.id + ' needs >= 8 waypoints');
  assert(Array.isArray(built.sky) && built.sky.length === 3, 'map ' + m.id + ' missing sky RGB');
}
""",
        ),
        ModuleSpec(
            path="src/physics.js",
            purpose="Swept-AABB player/bot 3D movement, step-up stairs, jump pads, water/lava checks, ray-world & ray-player headshot raycasting",
            depends_on=["src/math3d.js", "src/maps.js"],
            min_bytes=10500,
            max_tokens=3600,
            required_exports=["window.FPS.Physics", "movePlayer", "rayWorld", "rayPlayer", "castRay", "losClear"],
            subsystem_tags=["physics", "collision", "raycast", "movement"],
            spec="""Build `src/physics.js` (>= 11 KB) attaching `window.FPS.Physics`:
- Physics constants: `P_RADIUS = 0.38`, `P_HEIGHT = 1.76`, `P_CROUCH = 1.18`, `P_EYE = 1.56`, `P_CROUCH_EYE = 1.02`, `GRAVITY = 26.0`, `JUMP_VEL = 9.6`, `WALK_SPEED = 7.4`, `CROUCH_SPEED = 4.2`, `STEP_HEIGHT = 0.52`.
- `bodyH(p)` & `eyeH(p)` returning standing or crouched dimensions.
- `boxOverlap(a, b)` exact 3D AABB overlap test (`a.x0 < b.x1 && a.x1 > b.x0 && ...`).
- `playerAABB(p, x, y, z)` returning `{ x0: x-r, y0: y, z0: z-r, x1: x+r, y1: y+bodyH(p), z1: z+r }`.
- `hitsWorld(p, x, y, z, world)` returning first colliding solid AABB or `null`.
- `moveAxis(p, axis, delta, world)` performing safe sub-stepped axis-by-axis resolution with automatic stair step-up (`STEP_HEIGHT`) on horizontal X/Z collisions when grounded!
- `zoneAt(x, y, z, world)` checking `world.waters` (`'water'|'lava'|null`) and `padAt(p, world)` checking `world.pads`.
- `movePlayer(p, dt, input, world)`:
  - Applies yaw/pitch clamping (`pitch in [-1.42, 1.42]`), horizontal acceleration & friction (ground vs air control), crouch toggle (preventing uncrouch under low ceiling), coyote-time jump, jump-pad launch impulse, water buoyancy, lava hazard damage flag, arena boundary clamping, walk-bob cycle (`p.walkPhase`), and returns `{ jumped, landed, padLaunched, inWater, inLava }`.
- Exact Slab Ray-AABB intersection:
  - `rayBox(ox, oy, oz, dx, dy, dz, b, maxT)` returning `{ t, nx, ny, nz } | null`.
  - `rayWorld(ox, oy, oz, dx, dy, dz, maxT, world)` returning closest world hit `{ t, x, y, z, nx, ny, nz, solid } | null`.
  - `rayPlayer(target, ox, oy, oz, dx, dy, dz, maxT)` testing target AABB and marking `headshot: true` when hit Y is in the top 28% of `bodyH(target)`!
  - `castRay(ox, oy, oz, dx, dy, dz, maxT, world, players, ignoreId)` returning unified closest hit (`kind: 'player'|'world'`, `t`, `x`, `y`, `z`, `nx`, `ny`, `nz`, `player`, `headshot`).
  - `losClear(ax, ay, az, bx, by, bz, world)` verifying unobstructed line of sight between two 3D points.""",
            contract_test_js="""
const Ph = window.FPS.Physics;
const Maps = window.FPS.Maps;
assert(Ph && typeof Ph.movePlayer === 'function' && typeof Ph.castRay === 'function', 'Physics exports missing');
const world = Maps.buildMap('courtyard');
const sp = world.spawns[0];
const p = { id: 'me', x: sp.x, y: sp.y, z: sp.z, vx: 0, vy: 0, vz: 0, yaw: sp.yaw || 0, pitch: 0, onGround: true, crouch: false, alive: true, walkPhase: 0 };
const startZ = p.z, startX = p.x;
for (let i = 0; i < 15; i++) Ph.movePlayer(p, 0.033, { fwd: 1, right: 0, jump: i === 0, crouch: false }, world);
assert(Math.hypot(p.x - startX, p.z - startZ) > 0.5, 'player failed to move forward');
const target = { id: 'bot1', x: 0, y: 0, z: -6, alive: true, crouch: false };
const hHead = Ph.rayPlayer(target, 0, 1.6, 0, 0, 0, -1, 50);
assert(hHead && hHead.headshot === true && Math.abs(hHead.t - 5.62) < 0.6, 'headshot rayPlayer failed');
const hBody = Ph.rayPlayer(target, 0, 0.8, 0, 0, 0, -1, 50);
assert(hBody && hBody.headshot === false, 'body rayPlayer failed');
""",
        ),
        ModuleSpec(
            path="src/characters.js",
            purpose="Articulated 3D voxel character rigs, held 3D voxel guns, and animated first-person 3D weapon viewmodels",
            depends_on=["src/math3d.js", "src/textures.js", "src/renderer.js", "src/weapons.js"],
            min_bytes=10500,
            max_tokens=3600,
            required_exports=["window.FPS.Characters", "drawCharacter", "drawGunModel", "drawViewmodel", "muzzleOf"],
            subsystem_tags=["characters", "viewmodel", "3d-rig", "weapons-render"],
            spec="""Build `src/characters.js` (>= 11 KB) attaching `window.FPS.Characters`:
- Articulated blocky voxel character rig (`RIG` constants based on classic 32-pixel-tall character `U = 1.76 / 32`):
  - `drawGunModel(mb, baseMat, weapon, light, scale=1.0)`: iterates `weapon.parts` (`[cx, cy, cz, w, h, d, hexColor]`) and emits crisp shaded 3D boxes onto `MeshBuf` using `addTransformedBox`.
  - `drawCharacter(mb, p, camDist, timeSec)`:
    - Looks up `SKINS[p.skin % SKINS.length]`.
    - Computes walk swing (`Math.sin(p.walkPhase) * speedFactor`), crouch compression, hit-flash tint (bright red-white flash when `p.hitFlash > 0`), and death fall/tilt if `!p.alive`.
    - Renders boots, left & right swinging legs, torso with armor chest accent & belt, backpack/cape detail, left & right arms (right arm aiming forward holding active `weapon`), chunky head with face/eyes, visor band, and helmet crest!
    - Renders the character's currently equipped 3D weapon attached to their right hand via `drawGunModel`.
  - `drawViewmodel(mb, p, weapon, dt, timeSec)`:
    - Renders the first-person blocky right forearm + equipped 3D voxel weapon in the bottom-right of the camera view (`x: +0.34, y: -0.28, z: -0.58`) with:
      - Smooth figure-8 walk bob driven by `p.walkPhase`
      - Crisp recoil kick-back & upward pitch kick driven by `p.recoilKick`
      - Reload dip/tilt animation when `p.reloadTimer > 0`
      - Weapon swap raise animation when `p.swapTimer > 0`
      - Melee slash arc swing when `weapon.kind === 'melee'` and `p.meleeAnim > 0`
      - Bright glowing voxel muzzle flash starburst boxes at the gun barrel tip when `p.muzzleTimer > 0`!
  - `muzzleOf(p, weapon)` returning the world-space `[x, y, z]` origin for tracer beams & projectiles from the player's camera/gun barrel.
  - `drawGunPreview2D(canvas, weapon)` & `drawSkinPreview2D(canvas, skin)`: crisp isometric/side pixel previews for the Loadout Armory & Skin Selector menus!""",
            contract_test_js="""
const C = window.FPS.Characters;
const R = window.FPS.Renderer;
const W = window.FPS.Weapons;
assert(C && typeof C.drawCharacter === 'function' && typeof C.drawViewmodel === 'function', 'Characters exports missing');
const mb = new R.MeshBuf(8192);
const w = W.getWeapon(W.defaultLoadout()[0]);
const bot = { id: 'b1', x: 0, y: 0, z: -5, yaw: 0, pitch: 0, skin: 2, alive: true, crouch: false, walkPhase: 1.2, speedFrac: 0.8, hitFlash: 0, weaponId: w.id, recoilKick: 0.2, muzzleTimer: 0.05, reloadTimer: 0, swapTimer: 0 };
C.drawCharacter(mb, bot, 8, 1.0);
const afterChar = mb.vertexCount();
assert(afterChar >= 180, 'articulated character should emit rich voxel parts, got ' + afterChar);
const vm = new R.MeshBuf(4096);
C.drawViewmodel(vm, bot, w, 0.016, 1.0);
assert(vm.vertexCount() >= 96, 'viewmodel should emit arm + weapon + muzzle flash, got ' + vm.vertexCount());
const mz = C.muzzleOf(bot, w);
assert(Array.isArray(mz) && mz.length === 3 && Number.isFinite(mz[0]), 'muzzleOf invalid');
""",
        ),
        ModuleSpec(
            path="src/audio.js",
            purpose="Zero-dependency procedural Web Audio API synthesizer for all weapon shots, hits, explosions, movement, pickups, and UI feedback",
            depends_on=["src/math3d.js"],
            min_bytes=8500,
            max_tokens=3400,
            required_exports=["window.FPS.Audio", "AudioEngine"],
            subsystem_tags=["audio", "web-audio", "sfx"],
            spec="""Build `src/audio.js` (>= 9 KB) attaching `window.FPS.Audio`:
- Zero-dependency procedural Web Audio API sound engine (`AudioEngine` singleton at `window.FPS.Audio` and class `window.FPS.Audio.AudioEngine`):
  - Lazily constructs `AudioContext || webkitAudioContext` ONLY on user gesture via `unlock()` (safely wrapped in try/catch so headless browsers never throw).
  - Master gain node, mute toggle (`setMuted(bool)`), master volume (`setVolume(0..1)`), rate-limiter per SFX channel so rapid fire never distorts or saturates audio nodes.
  - Pre-baked reusable white-noise and pink-noise `AudioBuffer` cache (`getNoiseBuffer(sec)`).
  - Synthesizes rich layered sound effects in `sfx(name, vol=1.0, pitchJitter=0.06)`:
    - `rifle`: punchy filtered noise snap + mid-low body thump
    - `smg`: tight crisp high-rate pop
    - `shotgun`: booming low sub-punch + wide metallic scatter burst
    - `pistol`: crisp snappy crack
    - `sniper`: dramatic sci-fi railgun crack + descending harmonic ring
    - `plasma`: resonant swept laser zap (`sawtooth` + bandpass sweep)
    - `rocket`: whoosh launch ignition
    - `melee`: airy blade swoosh
    - `reload`: metallic two-click mag out/in cadence
    - `empty`: dry trigger click
    - `hit`: sharp arcade hitmarker tick
    - `headshot`: crisp double chime ding!
    - `kill`: satisfying rising arcade elimination chord
    - `explosion`: deep sub-bass boom + filtered rumble decay
    - `jump` & `jumpPad`: springy upward pitch sweep
    - `pickup`: bright rising 3-note arpeggio
    - `damage`: dull thud impact
    - `uiClick`, `countdown`, `victory`.""",
            contract_test_js="""
const A = window.FPS.Audio;
assert(A && typeof A.unlock === 'function' && typeof A.sfx === 'function', 'Audio exports missing');
A.unlock();
A.setVolume(0.7);
A.setMuted(false);
for (const name of ['rifle', 'shotgun', 'sniper', 'plasma', 'rocket', 'melee', 'reload', 'hit', 'headshot', 'kill', 'explosion', 'jump', 'pickup', 'victory']) {
  A.sfx(name, 0.8);
}
A.setMuted(true);
A.sfx('rifle', 1.0);
""",
        ),
        ModuleSpec(
            path="src/combat.js",
            purpose="Complete combat simulation: hitscan/beam/melee/projectile weapons, recoil/reload, splash explosions, voxel particles, tracers, pickups, killfeed, respawns",
            depends_on=["src/math3d.js", "src/textures.js", "src/renderer.js", "src/weapons.js", "src/maps.js", "src/physics.js", "src/characters.js", "src/audio.js"],
            min_bytes=12000,
            max_tokens=3800,
            required_exports=["window.FPS.Combat", "tryFire", "fireWeapon", "startReload", "swapTo", "applyDamage", "respawnPlayer", "updateEffects", "updateProjectiles", "updatePickups"],
            subsystem_tags=["combat", "particles", "projectiles", "weapons-logic", "pickups"],
            spec="""Build `src/combat.js` (>= 12.5 KB) attaching `window.FPS.Combat`:
- `createPlayerState(id, name, isHuman, skinIdx, loadout)`: creates complete combatant state (`id, name, isHuman, skin, loadout, slot: 0, weaponId, ammo: [], reserve: [], hp: 100, maxHp: 100, armor: 50, maxArmor: 100, alive: true, respawnTimer: 0, fireCd: 0, reloadTimer: 0, swapTimer: 0, recoilKick: 0, muzzleTimer: 0, hitFlash: 0, damageDir: 0, damageFlash: 0, hitMarker: 0, hitHeadshot: false, meleeAnim: 0, kills: 0, deaths: 0, streak: 0, shotsFired: 0, shotsHit: 0, x, y, z, vx, vy, vz, yaw, pitch, onGround, crouch, walkPhase, speedFrac`).
- `createCombatState()`: holds `{ particles: [], tracers: [], projectiles: [], pickups: [], killFeed: [], toastMsg: '', toastTimer: 0, screenShake: 0 }`.
- Voxel particle system: `spawnParticle`, `bloodBurst(state, x, y, z, count, rgb)`, `sparkBurst(state, x, y, z, count, rgb, speed)`, `smokePuff(state, x, y, z, count, rgb)`, `explosionBurst(state, x, y, z, radius)`, `addTracer(state, x0, y0, z0, x1, y1, z1, rgb, width, life)`, `updateEffects(state, dt)`, `renderEffects(state, dynBuf, alphaBuf, camRight, camUp)` rendering 3D voxel particles, tracer beams, rockets, and spinning bobbing pickup cubes!
- Projectiles & explosions: `spawnProjectile(game, shooter, weapon, ox, oy, oz, dx, dy, dz)`, `updateProjectiles(game, dt)` advancing rockets/plasma bolts with world/player ray sweeps, `explode(game, x, y, z, radius, maxDmg, byId, cause)` applying distance-falloff damage + radial knockback + screen shake + sound!
- Weapon state machine: `getActiveWeapon(p)`, `canFire(p)`, `tryFire(game, p, dt)`, `fireWeapon(game, p)` (handling `hitscan` multi-pellet with spread + raycast + headshot multiplier, `beam` piercing laser, `melee` short-range wide cone check, and `projectile` launch, updating `p.shotsFired++`, ammo decrement, auto-reload at 0, recoil kick, muzzle flash, audio SFX), `startReload(game, p)`, `finishReload(p)`, `swapTo(game, p, slot)`.
- Damage, elimination & respawn: `applyDamage(game, target, dmg, byId, cause, isHeadshot)` (absorbs 40% via armor first, triggers hitmarker/headshot chime for human attacker, directional damage indicator for human victim), `killPlayer(game, victim, byId, cause)`, `respawnPlayer(game, p)` picking spawn farthest from enemies!
- Pickups: `initPickups(game)` populating from `game.world.pickups` (`health` +45 HP, `armor` +40 Armor, `ammo` refills current + all weapons, 14s respawn cooldown), `updatePickups(game, dt)`.
- `addKillFeed(game, killerName, victimName, cause)` (capped to 5 entries, 6s fade) and `addToast(game, msg)`.""",
            contract_test_js="""
const Cb = window.FPS.Combat;
const W = window.FPS.Weapons;
const Maps = window.FPS.Maps;
assert(Cb && typeof Cb.fireWeapon === 'function' && typeof Cb.applyDamage === 'function', 'Combat exports missing');
const world = Maps.buildMap('courtyard');
const me = Cb.createPlayerState('me', 'PLAYER', true, 0, W.defaultLoadout());
const bot = Cb.createPlayerState('b1', 'BOT1', false, 1, W.defaultLoadout());
me.x = 0; me.y = 0; me.z = 5; me.yaw = 0; me.pitch = 0;
bot.x = 0; bot.y = 0; bot.z = -3; bot.yaw = Math.PI; bot.pitch = 0;
const game = { world, players: [me, bot], combat: Cb.createCombatState(), time: 0 };
Cb.initPickups(game);
const beforeShots = me.shotsFired;
const beforeAmmo = me.ammo[me.slot];
Cb.fireWeapon(game, me);
assert.strictEqual(me.shotsFired, beforeShots + 1, 'shotsFired should increment');
assert.strictEqual(me.ammo[me.slot], beforeAmmo - 1, 'ammo should decrement');
Cb.swapTo(game, me, 1);
assert.strictEqual(me.slot, 1, 'swapTo slot 1 failed');
const hp0 = bot.hp + bot.armor;
Cb.applyDamage(game, bot, 40, 'me', 'shot', false);
assert(bot.hp + bot.armor < hp0, 'applyDamage did not reduce hp/armor');
""",
        ),
        ModuleSpec(
            path="src/bots.js",
            purpose="Multi-difficulty tactical voxel AI bots (patrol waypoints, LOS targeting, strafing, obstacle jumping, pickup seeking, range-aware weapon swapping)",
            depends_on=["src/math3d.js", "src/weapons.js", "src/maps.js", "src/physics.js", "src/combat.js"],
            min_bytes=10000,
            max_tokens=3600,
            required_exports=["window.FPS.Bots", "BOT_DIFFICULTIES", "makeBot", "botThink"],
            subsystem_tags=["ai", "bots", "pathing", "combat-ai"],
            spec="""Build `src/bots.js` (>= 10.5 KB) attaching `window.FPS.Bots`:
- `BOT_DIFFICULTIES`: 3 tuned profiles (`0: Rookie`, `1: Veteran`, `2: Ace`) with reaction time, aim error radians, turn speed, strafe agility, burst cadence, and engagement range.
- `BOT_NAMES`: 12 memorable arcade bot callsigns (`VEX-09`, `PIXEL-K`, `NOVA`, `KRYPT`, `BLITZ`, `ROOK`, `ECHO-7`, `COBALT`, `SPARK`, `TANGO`, `ZAP`, `APEX`).
- `makeBot(id, name, difficultyIdx, skinIdx, loadout)` creating a combat player via `FPS.Combat.createPlayerState` plus AI state (`ai: { diff, goal, strafeDir, strafeTimer, thinkTimer, stuckTimer, lastX, lastZ, targetId, reactionTimer, burstTimer }`).
- `botThink(bot, game, dt)`:
  - Target selection: scans all alive enemy players, scores by distance + line-of-sight (`FPS.Physics.losClear`), locks onto best visible target or remembers last known position briefly.
  - Pickup seeking: if `bot.hp < 55` or low ammo, prioritizes nearest active `health`/`armor`/`ammo` pickup!
  - Waypoint patrol: navigates smoothly through `game.world.waypoints` when no enemy is visible; detects getting stuck (`distMoved < 0.08` over `0.45s`) and jumps + picks a fresh clear waypoint or sidesteps.
  - Combat maneuvering: strafes rhythmically left/right, occasionally hops during firefights, maintains preferred range per weapon kind (closes in for `melee`/`shotgun`, holds medium range for `Primary`, long range for `Sniper`).
  - Range-aware weapon swapping: picks best loaded slot from bot's 5-weapon loadout based on distance to target, reloads proactively when mag is empty or behind cover.
  - Smooth angular aiming toward enemy chest/head with difficulty-scaled spread + reaction delay so bots feel lively and fair to play against!
  - Returns clean movement/action input object `{ fwd, right, jump, crouch, fire, reload, swapSlot, yaw, pitch }`.""",
            contract_test_js="""
const B = window.FPS.Bots;
const Cb = window.FPS.Combat;
const W = window.FPS.Weapons;
const Maps = window.FPS.Maps;
assert(B && typeof B.makeBot === 'function' && typeof B.botThink === 'function', 'Bots exports missing');
const world = Maps.buildMap('courtyard');
const me = Cb.createPlayerState('me', 'PLAYER', true, 0, W.defaultLoadout());
const bot = B.makeBot('b1', 'VEX-09', 1, 2, W.defaultLoadout());
me.x = 0; me.y = 0; me.z = 8;
bot.x = 0; bot.y = 0; bot.z = -8;
const game = { world, players: [me, bot], combat: Cb.createCombatState(), time: 1.0 };
Cb.initPickups(game);
const inp = B.botThink(bot, game, 0.05);
assert(inp && typeof inp.fwd === 'number' && typeof inp.yaw === 'number' && typeof inp.fire === 'boolean', 'invalid botThink output');
""",
        ),
        ModuleSpec(
            path="src/hud.js",
            purpose="Crisp 2D Canvas Arcade HUD (dynamic crosshair, hitmarkers, scoreboard, HP/Armor pixel bars, 5-slot hotbar, minimap radar, killfeed, 3D bot tags)",
            depends_on=["src/math3d.js", "src/weapons.js", "src/combat.js"],
            min_bytes=11000,
            max_tokens=3800,
            required_exports=["window.FPS.HUD", "init", "resize", "drawHUD"],
            subsystem_tags=["hud", "canvas-2d", "radar", "crosshair"],
            spec="""Build `src/hud.js` (>= 11.5 KB) attaching `window.FPS.HUD`:
- Crisp chunky pixel-arcade 2D HUD rendered onto `#hud` canvas (`init(canvas)`, `resize()`):
  - Helper primitives: `txt(str, x, y, size, color, align, shadow)`, `box(x, y, w, h, color)`, `frame(x, y, w, h, color, border)`, `meter(x, y, w, h, frac, fg, bg, border)`.
  - **Dynamic Crosshair:** 4 expanding reticle bars scaled by weapon spread & `recoilKick`, plus crisp white/gold **Hitmarker X** (gold/red on headshot!) when `me.hitMarker > 0`, and reload progress ring/bar below reticle.
  - **Top Center Scoreboard:** Compact chunky arcade banner showing `KILLS`, `MATCH TIMER (MM:SS)`, `LEADER / BEST`, and active Arena name (scales cleanly on `390px` mobile width!).
  - **Top-Right Kill Feed:** Color-coded recent eliminations (`KILLER [icon] VICTIM`) with smooth alpha fade.
  - **Top-Left Minimap Radar:** Circular/square tactical top-down radar showing nearby arena solids, active pickups (green/blue/yellow dots), enemy bot blips (red triangles), and player forward FOV cone!
  - **Bottom-Left Vitals:** Chunky pixel-framed **HP bar** (`100 / 100`) + **Armor bar** (`50 / 100`) with numeric readout and low-HP pulse warning.
  - **Bottom-Right Weapon & 5-Slot Hotbar:** Active weapon name, big crisp `AMMO / RESERVE` counter (flashing amber on low ammo, `"RELOADING..."` while reloading), plus 5 clickable/numbered hotbar boxes (`1`–`5`) highlighting the active slot!
  - **World-Space Floating Tags:** Projects visible alive enemies via `FPS.Math3D.mat4Project` to draw compact enemy name + red mini health bar above their heads (only when in front of camera and within 34m).
  - **Directional Damage Vignette & Streak Toast Banners:** Red screen-edge flash when hit + centered chunky arcade toast (`"HEADSHOT!"`, `"DOUBLE KILL!"`, `"+45 HEALTH"`).""",
            contract_test_js="""
const H = window.FPS.HUD;
const Cb = window.FPS.Combat;
const W = window.FPS.Weapons;
const Maps = window.FPS.Maps;
const M = window.FPS.Math3D;
assert(H && typeof H.init === 'function' && typeof H.drawHUD === 'function', 'HUD exports missing');
const cv = document.getElementById('hud');
H.init(cv);
H.resize();
const world = Maps.buildMap('courtyard');
const me = Cb.createPlayerState('me', 'PLAYER', true, 0, W.defaultLoadout());
const bot = Cb.createPlayerState('b1', 'VEX-09', false, 1, W.defaultLoadout());
bot.x = 0; bot.y = 0; bot.z = -10;
const game = {
  mode: 'playing', world, players: [me, bot], me, combat: Cb.createCombatState(),
  timeLeft: 145, bestKills: 7, viewProj: M.mat4Identity(M.mat4Create()), time: 2.0,
};
Cb.initPickups(game);
H.drawHUD(game, 0.016);
""",
        ),
        ModuleSpec(
            path="src/input.js",
            purpose="Unified keyboard, mouse/pointer-lock, fallback drag-look, and responsive mobile dual-stick touch input handler",
            depends_on=["src/math3d.js"],
            min_bytes=8500,
            max_tokens=3400,
            required_exports=["window.FPS.Input", "init", "gather", "requestPointer", "releasePointer"],
            subsystem_tags=["input", "controls", "pointer-lock", "touch"],
            spec="""Build `src/input.js` (>= 9 KB) attaching `window.FPS.Input`:
- Complete unified input state for desktop AND headless/mobile environments:
  - Keyboard tracking (`KeyW/A/S/D`, `ArrowUp/Down/Left/Right`, `Space` jump, `ShiftLeft/KeyC` crouch, `KeyF` fire, `KeyR` reload, `Digit1`–`Digit5` weapon slots, `Escape`/`KeyP` pause callback, `Tab` scoreboard flag).
  - **Critical Headless & Arrow-Look Compatibility:** Holding `ArrowLeft`/`ArrowRight` smoothly rotates `yawDelta` (`±2.4 rad/s`), `ArrowUp`/`ArrowDown` tilts `pitchDelta`, `KeyF` OR mouse left-click fires immediately EVEN WITHOUT Pointer Lock active (so headless browsers, trackpads, and non-locked play feel effortless!).
  - Mouse look: supports `requestPointerLock` on canvas click during active play AND mouse-drag look when pointer lock isn't active; mouse wheel cycles weapon slots `1..5`; configurable `sensitivity` (`setSensitivity(v)`).
  - Mobile touch controls (`#touch`): binds left movement virtual joystick (with visual knob clamping inside `#stick-base`), right-half screen drag look, and `#t-fire`, `#t-jump`, `#t-reload`, `#t-swap` touch buttons; `applyTouchMode(forceMode)` toggles visibility cleanly without causing overflow.
  - `gather(dt)` returns `{ fwd, right, jump, crouch, fire, reload, swapSlot, yawDelta, pitchDelta, showScoreboard }` and resets single-frame impulse accumulators cleanly.""",
            contract_test_js="""
const I = window.FPS.Input;
assert(I && typeof I.init === 'function' && typeof I.gather === 'function', 'Input exports missing');
I.init(document.getElementById('gl'), { onPause() {}, onFireClick() {} });
I.setSensitivity(1.2);
const out = I.gather(0.016);
assert(out && typeof out.fwd === 'number' && typeof out.yawDelta === 'number' && typeof out.fire === 'boolean', 'Input.gather returned invalid object');
""",
        ),
        ModuleSpec(
            path="src/ui_and_game.js",
            purpose="Main game loop, chunky arcade screen router (Main/Maps/Armory/Skins/Settings/Pause/GameOver), rendering pipeline, and __SHADOWBOX_FPS__ hook",
            depends_on=["src/math3d.js", "src/textures.js", "src/renderer.js", "src/weapons.js", "src/world_builder.js", "src/maps.js", "src/physics.js", "src/characters.js", "src/audio.js", "src/combat.js", "src/bots.js", "src/hud.js", "src/input.js"],
            min_bytes=12500,
            max_tokens=4000,
            required_exports=["window.FPS.App", "window.__SHADOWBOX_FPS__", "startMatch", "togglePause", "restart"],
            subsystem_tags=["game-loop", "arcade-menus", "armory-ui", "integration"],
            spec="""Build `src/ui_and_game.js` (>= 13 KB) attaching `window.FPS.App` AND `window.__SHADOWBOX_FPS__`:
- Owns the complete live application state (`G`: `mode: 'menu'|'playing'|'paused'|'gameover'`, `mapId`, `difficulty`, `botCount: 5`, `matchDuration: 180`, `timeLeft`, `profile`, `loadout`, `skinIdx`, `world`, `players`, `me`, `combat`, `renderer`, `dynBuf`, `alphaBuf`, `vmBuf`, `viewProj`).
- **Chunky Arcade Menu System** rendered inside `#start-overlay`:
  - Tabbed navigation (`PLAY`, `ARENAS`, `ARMORY`, `SKINS`, `SETTINGS`) plus prominent `#start-btn` ("PLAY VS BOTS") always directly clickable on the default tab!
  - **PLAY tab:** Big title, Best Kills / Total Kills / Matches stat strip, quick Arena selector pills, Bot Difficulty selector (`Rookie / Veteran / Ace`), Bot Count selector (`3 / 5 / 7`), and primary green `#start-btn`.
  - **ARENAS tab:** Grid of all 4 arenas with live 2D canvas blueprint previews (`FPS.Maps.drawMapThumbnail`).
  - **ARMORY tab:** 5 weapon category tabs (`Primary / Backup / Melee / Special / Sniper`) with live 2D pixel-gun canvas previews (`FPS.Characters.drawGunPreview2D`), damage/RPM/accuracy stat bars, and one-click equip into loadout (saved to `localStorage`!).
  - **SKINS tab:** Grid of all 8 character skins with live 2D character previews (`FPS.Characters.drawSkinPreview2D`).
  - **SETTINGS tab:** Mouse sensitivity slider, Audio volume slider, Mute toggle, Touch controls toggle (`Auto / On / Off`), Reset Stats button.
- **Pause (`#pause-overlay`) & Game Over (`#gameover-overlay`) wiring:**
  - `Escape` toggles `playing <-> paused` and shows/hides `#pause-overlay`.
  - `#resume-btn` resumes match, `#restart-btn` and `#again-btn` cleanly restart match into `playing` mode, `#menu-btn` returns to Main Menu.
- **Core Game Loop (`startMatch`, `stepGame(dt)`, `renderFrame(dt)`, `loop(ts)`):**
  - Renders a live orbiting 3D camera preview of the selected arena behind the Main Menu AND full first-person 3D gameplay during `playing`!
  - Steps player physics (`FPS.Physics.movePlayer`), bot AI (`FPS.Bots.botThink` + `movePlayer` + `tryFire`), combat (`tryFire`, `startReload`, `swapTo`, `updateProjectiles`, `updateEffects`, `updatePickups`), match countdown, and saves `bestKills` immediately to `localStorage` whenever kills improve (and on match start so `localStorage` always has the profile key!).
  - Builds `dynBuf` (characters + pickups + projectiles), `alphaBuf` (tracers + particles + arena water/lava), and `vmBuf` (first-person 3D weapon viewmodel) cleanly each frame with zero per-frame typed-array leaks.
  - Draws 2D HUD (`FPS.HUD.drawHUD`).
- **Required Oracle Instrumentation (`window.__SHADOWBOX_FPS__`):**
  - `getState()` -> `{ mode, mapId, hp, maxHp, armor, kills, deaths, bestKills, ammo, reserve, weaponIndex, weaponName, shotsFired, botsAlive, timeLeft }`
  - `restart()` -> restarts match cleanly into `'playing'` mode
  - `setWeapon(slot)` -> switches human weapon slot
- Boots cleanly on `DOMContentLoaded` (or immediately if `document.readyState !== 'loading'`).""",
            contract_test_js="""
const App = window.FPS.App;
const Hook = window.__SHADOWBOX_FPS__;
assert(App && typeof App.startMatch === 'function' && typeof App.restart === 'function', 'FPS.App exports missing');
assert(Hook && typeof Hook.getState === 'function' && typeof Hook.restart === 'function', '__SHADOWBOX_FPS__ hook missing');
App.init();
App.startMatch('courtyard');
const st = Hook.getState();
assert.strictEqual(st.mode, 'playing', 'expected playing mode after startMatch');
assert(st.botsAlive >= 3, 'expected >= 3 bots alive, got ' + st.botsAlive);
assert(st.hp > 0 && st.ammo > 0, 'expected valid hp and ammo');
App.togglePause();
assert.strictEqual(Hook.getState().mode, 'paused', 'expected paused after togglePause');
Hook.restart();
assert.strictEqual(Hook.getState().mode, 'playing', 'expected playing after Hook.restart()');
""",
        ),
        ModuleSpec(
            path="index.html",
            purpose="Semantic zero-dependency HTML shell with WebGL/HUD canvases, chunky arcade overlays, mobile touch pad, and ordered module script tags",
            depends_on=[
                "styles.css",
                "src/math3d.js",
                "src/textures.js",
                "src/renderer.js",
                "src/weapons.js",
                "src/world_builder.js",
                "src/maps.js",
                "src/physics.js",
                "src/characters.js",
                "src/audio.js",
                "src/combat.js",
                "src/bots.js",
                "src/hud.js",
                "src/input.js",
                "src/ui_and_game.js",
            ],
            min_bytes=4500,
            max_tokens=2800,
            required_exports=[
                'id="gl"',
                'id="hud"',
                'id="start-overlay"',
                'id="start-btn"',
                'id="pause-overlay"',
                'id="resume-btn"',
                'id="restart-btn"',
                'id="gameover-overlay"',
                'id="again-btn"',
                'src="src/math3d.js"',
                'src/ui_and_game.js',
            ],
            subsystem_tags=["html", "shell", "ui-dom"],
            spec="""Build `index.html` (>= 4.8 KB) — clean, semantic, 100% offline zero-dependency HTML5 document:
- Links ONLY local `<link rel="stylesheet" href="styles.css" />` (NO external URLs/CDNs/Google Fonts).
- Contains `<canvas id="gl"></canvas>` and `<canvas id="hud"></canvas>`.
- Contains `#start-overlay` with chunky arcade header (`VOXEL ARENA 3D`), tab bar (`#menu-tabs`), dynamic screen body (`#menu-body`), stats bar (`#stat-best`, `#stat-total`, `#stat-matches`), quick arena/difficulty/bot selectors, and always-accessible green `#start-btn` ("PLAY VS BOTS").
- Contains `#pause-overlay` (`.overlay.dark.hidden`) with `#resume-btn`, `#restart-btn`, `#menu-btn`, and control hints.
- Contains `#gameover-overlay` (`.overlay.dark.hidden`) with final kills/deaths/best/accuracy readout, scoreboard container (`#final-board`), `#again-btn`, and `#gameover-menu-btn`.
- Contains `#touch` mobile overlay (`.hidden`) with virtual movement joystick (`#stick-base`, `#stick-knob`), look surface, and action buttons (`#t-fire`, `#t-jump`, `#t-reload`, `#t-swap`, `#t-pause`).
- Loads ALL 14 JS modules via `<script src="...">` in exact topological dependency order:
  1. `src/math3d.js`
  2. `src/textures.js`
  3. `src/renderer.js`
  4. `src/weapons.js`
  5. `src/world_builder.js`
  6. `src/maps.js`
  7. `src/physics.js`
  8. `src/characters.js`
  9. `src/audio.js`
  10. `src/combat.js`
  11. `src/bots.js`
  12. `src/hud.js`
  13. `src/input.js`
  14. `src/ui_and_game.js`""",
        ),
    ]

    return ProjectSpec(
        project_id=project_id,
        domain="webgl-3d-fps",
        title="Voxel Arena 3D — Multi-Module 160+ KB WebGL FPS",
        goal=(
            "Build a full-scale, 160+ KB, 16-module, zero-dependency 3D WebGL Voxel Arena First-Person Shooter "
            "featuring 4 multi-level arenas, 16 voxel weapons across 5 Armory tabs, 8 character skins, "
            "procedural 256x256 pixel-art texture atlas, swept-AABB physics & headshot raycasting, "
            "tactical AI bots, 3D first-person weapon viewmodels, procedural Web Audio SFX, "
            "2D Arcade HUD with minimap radar & killfeed, chunky arcade menus, and mobile touch controls."
        ),
        architecture_contracts_md=SHARED_CONTRACTS_MD,
        modules=modules,
        target_min_total_bytes=155_000,
        bundle_output="dist/voxel-arena-3d-bundle.html",
    )
