"""28-Module, >= 165 KB 3D WebGL Voxel Arena FPS ProjectSpec for Local Qwen3.5-4B + LoRA.

Uses the exact same `window.FPS` architecture, contracts, and 10-check WebGL Playwright Oracle
as the Gemini Helium/Hydrogen 325 KB reference build, decomposed into 28 focused ~6.0-7.2 KB
single-responsibility modules so every module fits inside O(1) active context (ctx=6144) and
completes cleanly per checkpoint on consumer 4-core CPU hardware without truncation.
"""

from __future__ import annotations

from core.orchestrator import ModuleSpec, ProjectSpec

LOCAL_EXTRA_CONTRACTS = """# VOXEL ARENA 3D — Compact Global Contracts (`window.FPS`)
1. Namespace: start every JS file with `window.FPS = window.FPS || {};` and attach onto `window.FPS.<Sub>` (`Math3D`, `TexturePatterns`, `Textures`, `Renderer`, `WeaponsData`, `Weapons`, `WorldBuilder`, `MapDefs`, `Maps`, `Physics`, `Characters`, `Audio`, `Combat`, `Bots`, `HUD`, `Input`, `Menus`, `App`).
2. Coordinates: right-handed Y-up, floor at `y = 0`. Forward = `[-sin(yaw)*cos(pitch), sin(pitch), -cos(yaw)*cos(pitch)]`, Right = `[cos(yaw), 0, -sin(yaw)]`.
3. Required DOM IDs: `#gl`, `#hud`, `#start-overlay`, `#start-btn`, `#pause-overlay`, `#resume-btn`, `#restart-btn`, `#gameover-overlay`, `#again-btn`, `#touch`. Zero external HTTPS CDN links. Zero horizontal overflow at `1280x720` and `390x844`.
4. Required Hook: `window.__SHADOWBOX_FPS__ = { getState(), restart(), setWeapon(slot) }` where `getState()` returns `{ mode, mapId, hp, maxHp, armor, kills, deaths, bestKills, ammo, reserve, weaponIndex, weaponName, shotsFired, botsAlive, timeLeft }`.
5. Distilled Cross-Module Invariants (learned from Reference Integration):
   - `FPS.Math3D.mat4LookAt(out, ...)` MUST accept BOTH 9 scalars AND 3 arrays `(out, eye, center, up)` with Y-up `[0, 1, 0]`. Provide `mat4Mul` (and `mat4Multiply` alias).
   - `WebGLRenderer.init(canvas, atlasOrObj)` MUST unwrap `const img = (atlasOrObj && atlasOrObj.canvas) ? atlasOrObj.canvas : atlasOrObj` before `gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img)` and create context with `{ antialias: false, preserveDrawingBuffer: true }`.
   - `MeshBuf` MUST provide `reset()` (`clear` alias) and `addBox(...)` (`box` alias).
   - `FPS.Audio` is a ready singleton (`FPS.Audio.unlock()`, `FPS.Audio.sfx(name, vol)`).
   - `FPS.Combat.createPlayerState` ALWAYS initializes 5-element numeric `loadout`, `ammo`, and `reserve` arrays.
"""


def build_voxel_fps_local28_spec(project_id: str = "fps3d_local4b_160kb") -> ProjectSpec:
    """Return a 28-module, >= 165 KB modular spec where each module is ~6.0-7.2 KB."""
    modules = [
        ModuleSpec(
            path="styles/base.css",
            purpose="Core viewport, WebGL/HUD canvas layering, chunky voxel typography, bevel overlays, and arcade button system",
            min_bytes=3400,
            max_tokens=1750,
            required_exports=["#gl", "#hud", ".overlay", ".hidden", ".btn"],
            subsystem_tags=["css", "arcade-ui", "layout"],
            spec="""Write `styles/base.css` (>= 3.6 KB, clean compact CSS rules, NO long comments, NO unrequested debug overlays, every `{` MUST have a matching `}`!):
- Reset (`* { box-sizing: border-box; margin: 0; padding: 0; }`), `html, body { width: 100%; height: 100%; overflow: hidden; background: #0a1520; color: #fff; font-family: "Trebuchet MS", Verdana, sans-serif; }`.
- Fullscreen layered `#gl` (z-index 1) and `#hud` (z-index 2, pointer-events: none) with `image-rendering: pixelated`.
- Chunky arcade overlays (`.overlay`, `.overlay.dark`, `.overlay.hidden { display: none !important; }`), `.pane`, `.pane-wide`, `.pane-sm` with dark bevel borders & inner highlight shadows.
- Title styling (`h1`, `.subtitle`, `.stat-strip`, `.stat-pill`), chunky 3D bevel buttons (`.btn`, `.btn.go`, `.btn.hot`, `.btn.gold`, `.btn.dim`, `.btn.sm`, `:hover`, `:active`), utility classes (`.row`, `.spread`, `.stack`, `.muted`, `.tag`, `.badge`).
Stop cleanly after the last closing `}`.""",
        ),
        ModuleSpec(
            path="styles/menus.css",
            purpose="Navigation tabs, Arena picker cards, 5-tab Armory grid, Skins cards, Settings, Scoreboard, and mobile #touch responsive rules",
            depends_on=["styles/base.css"],
            min_bytes=3400,
            max_tokens=1750,
            required_exports=["#start-overlay", "#pause-overlay", "#gameover-overlay", "#touch", "@media"],
            subsystem_tags=["css", "menus", "responsive", "mobile-touch"],
            spec="""Write `styles/menus.css` (>= 3.6 KB, clean compact CSS rules, NO long comments, do NOT repeat `*`, `body`, `#gl`, `#hud`, or `.btn` rules already in `styles/base.css`!):
- Start by defining explicit rules for `#start-overlay`, `#pause-overlay`, and `#gameover-overlay` (centered scrollable modal panes, headers, `.bottom-action-bar`).
- Top menu tab bar (`.nav-tabs`, `.tab-btn`, `.tab-btn.active`), `#menu-body` scrollable container.
- Arena picker grid (`.map-grid`, `.map-card`, `.map-card.selected`, `.map-thumb`), Armory grid (`.armory-tabs`, `.armory-grid`, `.weapon-card`, `.weapon-card.equipped`, `.stat-bar`, `.stat-fill`), Skin grid (`.skin-grid`, `.skin-card`, `.skin-card.selected`).
- Settings (`.setting-row`), Game Over `.score-table`, Pause `.control-hints-panel kbd`.
- Mobile `#touch` dual-stick & action pad (`.stick-base`, `.stick-knob`, `.touch-actions`, `.touch-btn`, `.touch-fire`, `.touch-jump`, `.touch-reload`, `.touch-swap`).
- `@media (max-width: 720px)` and `@media (max-width: 440px)` ensuring ZERO horizontal overflow (`scrollWidth <= innerWidth`) at `390x844`!
Every `{` MUST have a matching `}`.""",
        ),
        ModuleSpec(
            path="src/math_core.js",
            purpose="PRNG, scalar helpers, color RGB/Hex utilities, Vec3 algebra, and localStorage profile persistence",
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Math3D", "mulberry32", "clamp", "lerp", "hexToRgb", "loadProfile", "saveProfile"],
            subsystem_tags=["math3d", "vec3", "localStorage"],
            spec="""Write `src/math_core.js` (>= 5.8 KB) creating `window.FPS = window.FPS || {}; window.FPS.Math3D = window.FPS.Math3D || {};`:
- PRNG: `mulberry32(seed)`, `hash2(x, y, seed)`, `randRange(lo, hi)`.
- Scalars: `clamp(v, lo, hi)`, `lerp(a, b, t)`, `smoothstep(a, b, x)`, `normAngle(a)`, `angleDiff(a, b)`, `degToRad(d)`, `radToDeg(r)`.
- Colors: `hexToRgb(hex)` (returns `[r,g,b]` in `0..1`), `rgbToHex(r, g, b)`, `shadeRgb(rgb, factor)`, `mixRgb(a, b, t)`.
- Vec3: `vec3(x,y,z)`, `v3Add`, `v3Sub`, `v3Scale`, `v3Dot`, `v3Cross`, `v3Len`, `v3Norm`, `v3Dist`, `v3Lerp`, `forwardFromYawPitch(yaw, pitch)`, `rightFromYaw(yaw)`.
- Profile persistence (`STORAGE_KEY = 'voxel_arena_3d_profile_v1'`): `defaultProfile()`, `loadProfile()`, `saveProfile(p)`, `recordMatchStats(kills, deaths, won, mapId)` safely wrapped in try/catch. Attach all functions onto `window.FPS.Math3D`.""",
            contract_test_js="""
const M = window.FPS.Math3D;
assert(M && M.clamp(15, 0, 10) === 10 && M.lerp(0, 10, 0.25) === 2.5);
const rgb = M.hexToRgb('#ff8000');
assert(rgb[0] > 0.99 && rgb[1] > 0.45 && rgb[1] < 0.55 && rgb[2] < 0.01);
const fwd = M.forwardFromYawPitch(0, 0);
assert(Math.abs(fwd[2] + 1) < 0.001);
const prof = M.loadProfile(); prof.bestKills = 9; M.saveProfile(prof);
assert.strictEqual(M.loadProfile().bestKills, 9);
""",
        ),
        ModuleSpec(
            path="src/math_mat4.js",
            purpose="Full column-major Float32Array 4x4 matrix library (Perspective, dual-signature LookAt, Mul, TRS, Project)",
            depends_on=["src/math_core.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["mat4Create", "mat4Identity", "mat4Mul", "mat4Perspective", "mat4LookAt", "mat4Project"],
            subsystem_tags=["math3d", "matrix", "camera"],
            spec="""Write `src/math_mat4.js` (>= 6.2 KB) extending `window.FPS.Math3D` with complete column-major `Float32Array(16)` 4x4 matrices:
- `mat4Create()`, `mat4Identity(out)`, `mat4Copy(out, a)`, `mat4Mul(out, a, b)` (plus `mat4Multiply` alias), `mat4Translate(out, a, x, y, z)`, `mat4Scale(out, a, x, y, z)`, `mat4RotateX(out, a, rad)`, `mat4RotateY(out, a, rad)`, `mat4RotateZ(out, a, rad)`.
- `mat4Perspective(out, fovRad, aspect, near, far)` (standard WebGL right-handed perspective with `out[11] = -1`).
- `mat4LookAt(out, a1, a2, a3, ...)`: MUST cleanly support BOTH 9 scalars `(out, ex, ey, ez, cx, cy, cz, ux, uy, uz)` AND 3 arrays `(out, eyeArr, centerArr, upArr)`! Standard right-handed lookAt (`z = normalize(eye - center)`, `x = normalize(cross(up, z))`, `y = cross(z, x)`).
- `mat4Ortho(out, l, r, b, t, n, f)`, `mat4FromTRS(out, pos, rotXYZ, scale)`, `mat4TransformPoint(m, x, y, z)`, `mat4Project(m, x, y, z)` returning `{ x, y, z, w, ndcX, ndcY, ndcZ, visible }`. Attach all onto `window.FPS.Math3D`.""",
            contract_test_js="""
const M = window.FPS.Math3D;
const p = M.mat4Perspective(M.mat4Create(), Math.PI / 3, 16 / 9, 0.1, 200);
assert(p[0] > 0 && p[5] > 0 && p[11] === -1, 'bad perspective');
const v1 = M.mat4LookAt(M.mat4Create(), 0, 2, 5, 0, 2, 0, 0, 1, 0);
const v2 = M.mat4LookAt(M.mat4Create(), [0, 2, 5], [0, 2, 0], [0, 1, 0]);
for (let i = 0; i < 16; i++) assert(Math.abs(v1[i] - v2[i]) < 1e-5, 'scalar vs array lookAt mismatch');
const vp = M.mat4Mul(M.mat4Create(), p, v1);
const proj = M.mat4Project(vp, 0, 2, 0);
assert(proj && proj.visible && Math.abs(proj.ndcX) < 0.01 && Math.abs(proj.ndcY) < 0.01);
const projUp = M.mat4Project(vp, 0, 4, 0);
assert(projUp && projUp.visible && projUp.ndcY > 0.1, 'Y-up camera is inverted! ndcY=' + projUp.ndcY);
""",
        ),
        ModuleSpec(
            path="src/textures_patterns.js",
            purpose="Procedural 16x16 pixel-art tile painting primitives (brick, stone, crate, metal, neon, hazard, water, lava, icons)",
            depends_on=["src/math_core.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.TexturePatterns", "paintBrick", "paintCrate", "paintMetal", "paintNeon", "paintPickupIcon"],
            subsystem_tags=["textures", "pixel-art", "canvas-2d"],
            spec="""Write `src/textures_patterns.js` (>= 6.2 KB) defining `window.FPS.TexturePatterns`:
- Deterministic 16x16 pixel-art painting routines taking `(ctx, ox, oy, palette)` using `FPS.Math3D.hash2`:
  `paintNoiseStone`, `paintBrick`, `paintCobble`, `paintWoodPlanks`, `paintCrate`, `paintMetal`, `paintHazard`, `paintNeon`, `paintGrass`, `paintWater`, `paintLava`, `paintGlass`, `paintJumpPad`, `paintTarget`, `paintRoof`, `paintPickupIcon` (draws crisp pixel heart, shield, or ammo clip icon centered in 16x16 tile).
- Each routine paints authentic pixel-level highlights, shadows, seams, rivets, or mortar lines onto the 16x16 block `(ox, oy)`.""",
            contract_test_js="""
const TP = window.FPS.TexturePatterns;
assert(TP && typeof TP.paintBrick === 'function' && typeof TP.paintPickupIcon === 'function');
const ctx = document.createElement('canvas').getContext('2d');
TP.paintBrick(ctx, 0, 0, { base: '#9e3b2e', alt: '#822c21', mortar: '#d6d0c8' });
TP.paintCrate(ctx, 16, 0, { base: '#8b5a2b', dark: '#5c3818', light: '#b37a42' });
TP.paintPickupIcon(ctx, 32, 0, 'heart');
""",
        ),
        ModuleSpec(
            path="src/textures_atlas.js",
            purpose="256x256 16x16 procedural pixel-art atlas builder, 28+ named tile UV registry, and 2D tile preview helper",
            depends_on=["src/math_core.js", "src/textures_patterns.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Textures", "buildAtlas", "getTileUV", "TILE_NAMES", "drawTilePreview"],
            subsystem_tags=["textures", "atlas", "uv"],
            spec="""Write `src/textures_atlas.js` (>= 5.8 KB) attaching `window.FPS.Textures`:
- Registers **28 named pixel tiles** in `TILE_NAMES` & `TILE_INDEX` (`stone`, `stoneDark`, `brick`, `brickDark`, `cobble`, `wood`, `planks`, `crate`, `metal`, `metalDark`, `hazard`, `neonBlue`, `neonPink`, `neonGreen`, `gold`, `grass`, `dirt`, `sand`, `obsidian`, `water`, `lava`, `glass`, `jumpPad`, `heart`, `shieldTex`, `ammoTex`, `target`, `foliage`, `roofTile`, `concrete`).
- `buildAtlas()` creates & caches a 256x256 `<canvas>` (`16x16` grid of `16x16` tiles), paints every tile via `FPS.TexturePatterns`, and returns `{ canvas, width: 256, height: 256, tilePx: 16, grid: 16 }`.
- `getTileUV(name)` returns `{ u0, v0, u1, v1, col, row }` with `0.001` sub-pixel inset to avoid bleeding, falling back cleanly to `'stone'`.
- `drawTilePreview(ctx, tileName, x, y, size)` draws a crisp pixelated preview onto a 2D UI canvas.""",
            contract_test_js="""
const T = window.FPS.Textures;
const a = T.buildAtlas();
assert.strictEqual(a.width, 256); assert.strictEqual(a.height, 256);
assert(T.TILE_NAMES.length >= 24);
for (const k of ['stone', 'brick', 'crate', 'metal', 'neonBlue', 'grass', 'lava', 'water', 'jumpPad', 'heart', 'shieldTex', 'ammoTex']) {
  const uv = T.getTileUV(k);
  assert(uv.u1 > uv.u0 && uv.v1 > uv.v0 && uv.u0 >= 0 && uv.u1 <= 1);
}
""",
        ),
        ModuleSpec(
            path="src/renderer_mesh.js",
            purpose="Zero-GC typed-array MeshBuf voxel geometry builder (boxes, transformed boxes, beams, billboards)",
            depends_on=["src/math_core.js", "src/math_mat4.js", "src/textures_atlas.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Renderer", "MeshBuf"],
            subsystem_tags=["webgl", "mesh-buffer", "geometry"],
            spec="""Write `src/renderer_mesh.js` (>= 6.6 KB) attaching `MeshBuf` onto `window.FPS.Renderer = window.FPS.Renderer || {}`:
- Interleaved 10-float vertex layout: `[x, y, z, u, v, r, g, b, a, useTex]`, pre-allocated `Float32Array` + `Uint16Array` with dynamic capacity growth (`ensureCapacity`) so it never overflows!
- Methods: `reset()` (with `clear()` alias), `pushVertex(x, y, z, u, v, r, g, b, a, useTex)`, `pushQuad(p0, p1, p2, p3, uv, rgb, alpha, useTex)`, `addBox(x, y, z, w, h, d, tileOrFaces, tintRgb, alpha)` (with `box()` alias; min-corner `(x,y,z)` size `(w,h,d)`, per-face directional lighting: top `1.0`, bottom `0.55`, X `0.82`, Z `0.72`), `addTransformedBox(mat4, cx, cy, cz, w, h, d, tile, tintRgb, alpha)`, `addBeam(x0, y0, z0, x1, y1, z1, thickness, rgb, alpha)`, `addBillboard(x, y, z, size, camRight, camUp, tile, tintRgb, alpha)`, `vertexCount()`, `indexCount()`, `sliceVertices()`, `sliceIndices()`.""",
            contract_test_js="""
const R = window.FPS.Renderer; const M = window.FPS.Math3D;
const mb = new R.MeshBuf(2048);
mb.addBox(0, 0, 0, 2, 3, 4, 'brick', [1, 1, 1], 1);
assert.strictEqual(mb.vertexCount(), 24); assert.strictEqual(mb.indexCount(), 36);
mb.addTransformedBox(M.mat4Identity(M.mat4Create()), 0, 1, 0, 1, 1, 1, null, [1, 0.5, 0.2], 1);
assert.strictEqual(mb.vertexCount(), 48);
mb.addBeam(0, 1, 0, 0, 1, -8, 0.1, [1, 1, 0], 0.9);
assert(mb.vertexCount() > 48);
mb.reset(); assert.strictEqual(mb.vertexCount(), 0);
""",
        ),
        ModuleSpec(
            path="src/renderer_gl.js",
            purpose="WebGL 1.0 shader pipeline (atlas + vertex tint + distance fog + alpha discard) and 4-pass renderer",
            depends_on=["src/math_core.js", "src/math_mat4.js", "src/textures_atlas.js", "src/renderer_mesh.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["WebGLRenderer", "uploadStatic", "render"],
            subsystem_tags=["webgl", "shaders", "renderer"],
            spec="""Write `src/renderer_gl.js` (>= 6.6 KB) attaching `WebGLRenderer` onto `window.FPS.Renderer`:
- `init(canvas, atlasOrObj)`:
  - Acquires `webgl` or `experimental-webgl` with `{ antialias: false, preserveDrawingBuffer: true }`.
  - Unwraps `const atlasCanvas = (atlasOrObj && atlasOrObj.canvas) ? atlasOrObj.canvas : atlasOrObj;` before `gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, atlasCanvas)` with `NEAREST` filtering!
  - Compiles vertex + fragment shaders supporting `aPos`, `aUv`, `aCol`, `aAlpha`, `aUseTex`, `uMvp`, `uCamPos`, `uFogColor`, `uFogNear`, `uFogFar`, `uTex`, linear distance fog, and alpha discard `< 0.08`.
  - Allocates static & dynamic VBO/IBO buffers.
- `resize()`: sets canvas backing size to `clientWidth * dpr` × `clientHeight * dpr` (`dpr <= 1.5`), calls `gl.viewport`.
- `uploadStatic(meshBuf)`: uploads static arena mesh to GPU (`STATIC_DRAW`).
- `render(viewProj, camPos, dynBuf, alphaBuf, viewmodelBuf, viewmodelProj, skyRgb, fogRgb, fogNear, fogFar)`: clears with `skyRgb`, renders opaque static + dynamic passes with `DEPTH_TEST`, renders `alphaBuf` with `BLEND` + `depthMask(false)`, then clears `DEPTH_BUFFER_BIT` and renders `viewmodelBuf` with `viewmodelProj`.""",
            contract_test_js="""
const R = window.FPS.Renderer; const M = window.FPS.Math3D; const T = window.FPS.Textures;
const glr = new R.WebGLRenderer();
const cv = document.getElementById('gl');
glr.init(cv, T.buildAtlas());
const mb = new R.MeshBuf(512);
mb.addBox(0, 0, 0, 2, 2, 2, 'stone', [1, 1, 1], 1);
glr.uploadStatic(mb);
const id = M.mat4Identity(M.mat4Create());
glr.render(id, [0, 2, 5], mb, mb, mb, id, [0.4, 0.7, 0.95], [0.4, 0.7, 0.95], 15, 90);
""",
        ),
        ModuleSpec(
            path="src/weapons_primary.js",
            purpose="Primary & Backup weapon catalogs (8 distinct voxel guns with 3D model part blueprints and balanced combat stats)",
            depends_on=["src/math_core.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.WeaponsData", "PRIMARY_WEAPONS", "BACKUP_WEAPONS"],
            subsystem_tags=["weapons", "catalog", "voxel-models"],
            spec="""Write `src/weapons_primary.js` (>= 6.4 KB) defining `window.FPS.WeaponsData = window.FPS.WeaponsData || {}`:
- `PRIMARY_WEAPONS` (4 weapons, `tab: 'Primary', slotIndex: 0`):
  1. `pulse_rifle` (Pulse Rifle, hitscan, 24 dmg, 620 rpm, 30 mag, 180 reserve)
  2. `tactical_smg` (Vector SMG, hitscan, 16 dmg, 880 rpm, 36 mag, 216 reserve)
  3. `voxel_shotgun` (Pixel Pump Shotgun, hitscan, 15 dmg × 7 pellets, 78 rpm, 8 mag, 48 reserve)
  4. `heavy_lmg` (Titan LMG, hitscan, 21 dmg, 720 rpm, 60 mag, 240 reserve)
- `BACKUP_WEAPONS` (4 weapons, `tab: 'Backup', slotIndex: 1`):
  5. `pixel_pistol` (Combat Pistol, hitscan, 26 dmg, 400 rpm, 15 mag, 90 reserve)
  6. `dual_blasters` (Neon Blasters, hitscan, 20 dmg, 560 rpm, 24 mag, 144 reserve)
  7. `magnum_revolver` (Apex Revolver, hitscan, 54 dmg, 150 rpm, 6 mag, 42 reserve)
  8. `burst_sidearm` (Tactical Burst, hitscan, 19 dmg × 3 pellets, 280 rpm, 18 mag, 108 reserve)
- Every weapon includes `id, name, tab, slotIndex, kind, damage, headshotMul, rpm, magSize, reserve, reloadSec, pellets, spread, range, recoil, projSpeed, splashRadius, tracerColor, sfx, desc`, and a detailed `parts` array (6–9 3D voxel `[cx, cy, cz, w, h, d, hexColor]` boxes modeling receiver, barrel, grip, magazine, sight, stock, muzzle!).""",
            contract_test_js="""
const WD = window.FPS.WeaponsData;
assert(WD && WD.PRIMARY_WEAPONS.length === 4 && WD.BACKUP_WEAPONS.length === 4);
for (const w of [...WD.PRIMARY_WEAPONS, ...WD.BACKUP_WEAPONS]) {
  assert(w.id && w.damage > 0 && w.rpm > 0 && w.parts.length >= 5);
}
""",
        ),
        ModuleSpec(
            path="src/weapons_special.js",
            purpose="Melee/Special/Sniper weapon catalogs (9 weapons), 8 character skins, and unified FPS.Weapons API",
            depends_on=["src/math_core.js", "src/weapons_primary.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Weapons", "WEAPON_TABS", "WEAPONS", "SKINS", "getWeapon", "getWeaponsByTab", "defaultLoadout"],
            subsystem_tags=["weapons", "skins", "armory"],
            spec="""Write `src/weapons_special.js` (>= 6.8 KB) defining `window.FPS.Weapons`:
- `WEAPON_TABS = ['Primary', 'Backup', 'Melee', 'Special', 'Sniper']`.
- 9 additional weapons across Melee (`slotIndex: 2`: `pixel_blade`, `cyber_katana`, `titan_hammer`), Special (`slotIndex: 3`: `plasma_cannon` beam, `rocket_launcher` projectile with `splashRadius: 5.5`, `cryo_flamer`), Sniper (`slotIndex: 4`: `rail_sniper` beam, `scout_rifle`, `void_lance`) — each with 5–8 detailed 3D `parts` boxes!
- Combines `PRIMARY_WEAPONS`, `BACKUP_WEAPONS`, and these 9 into `WEAPONS` (17 total weapons).
- `SKINS`: **8 distinct voxel character skins** (`Ranger`, `Cyber Knight`, `Crimson SpecOps`, `Neon Ninja`, `Golden Paladin`, `Hazard Engineer`, `Arctic Sniper`, `Obsidian Bot`) with `id, name, head, face, visor, torso, accent, arms, legs, boots`.
- Exports: `WEAPON_TABS`, `WEAPONS`, `SKINS`, `getWeapon(id)`, `getWeaponsByTab(tab)`, `getSkin(idOrIdx)`, `defaultLoadout()` (`['pulse_rifle','pixel_pistol','pixel_blade','plasma_cannon','rail_sniper']`), `randomLoadout()`, `weaponStatRatings(w)`.""",
            contract_test_js="""
const W = window.FPS.Weapons;
assert(W && W.WEAPONS.length >= 16 && W.SKINS.length === 8 && W.WEAPON_TABS.length === 5);
for (const tab of W.WEAPON_TABS) assert(W.getWeaponsByTab(tab).length >= 3, tab);
const lo = W.defaultLoadout();
assert.strictEqual(lo.length, 5);
for (const id of lo) assert(W.getWeapon(id).parts.length >= 4);
""",
        ),
        ModuleSpec(
            path="src/world_builder.js",
            purpose="Voxel World geometry & AABB collision builder (boxes, floors, walls, pillars, crates, stairs, bridges, towers, arches, jump pads, water, spawns, pickups)",
            depends_on=["src/math_core.js", "src/textures_atlas.js", "src/renderer_mesh.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.WorldBuilder", "World"],
            subsystem_tags=["world-builder", "geometry", "aabb"],
            spec="""Write `src/world_builder.js` (>= 6.6 KB) attaching `World` onto `window.FPS.WorldBuilder`:
- Chainable voxel architecture builder storing `solids`, `visuals`, `pads`, `waters`, `spawns`, `pickups`, `waypoints`:
  - `box(x, y, z, w, h, d, tile, tint, solid=true)`: `(x,y,z)` is min corner and `(w,h,d)` are POSITIVE sizes (`x1=x+w, y1=y+h, z1=z+d`)!
  - `floor(bounds, tile, thickness=1)`: creates solid ground slab from `x=-bounds..+bounds, z=-bounds..+bounds, y=-thickness..0` so top surface is at `y = 0`!
  - `perimeterWalls(bounds, height, tile, trimTile)`
  - `pillar(cx, y, cz, width, height, tile, capTile)`
  - `crate(x, y, z, size=1.6, tile='crate')` and `crateCluster(x, y, z, seed)`
  - `stairs(x, y, z, width, totalHeight, steps, dir, tile)` (step height `<= 0.45m` for smooth step-up!)
  - `bridge(x0, y, z0, x1, z1, width, tile, railTile)`
  - `tower(cx, y, cz, w, h, tile, accentTile)`
  - `arch(cx, y, cz, span, height, thickness, axis, tile)`
  - `pad(cx, y, cz, vy=13.5)`
  - `water(x, y, z, w, h, d, kind='water')`
  - `spawn(x, y, z, yaw=0)`, `pickup(x, y, z, kind)`, `waypoint(x, y, z)`
- `compile(bounds)`: bakes solids + visuals into static opaque `mesh` (`MeshBuf`) and translucent waters into `alphaMesh` (`MeshBuf`), returning `{ mesh, alphaMesh, solids, pads, waters, spawns, pickups, waypoints, bounds }`.""",
            contract_test_js="""
const WB = window.FPS.WorldBuilder;
const w = new WB.World();
w.floor(20, 'stone').perimeterWalls(20, 6, 'brick', 'stoneDark').crate(2, 0, 2, 1.5, 'crate')
 .stairs(-5, 0, 0, 3, 2.4, 6, 'e', 'cobble').pad(0, 0, -6, 14).spawn(0, 0.1, 8, 0).pickup(4, 0.5, 4, 'health');
const c = w.compile(20);
assert(c.mesh.vertexCount() > 100 && c.solids.length >= 10 && c.pads.length === 1 && c.spawns.length === 1);
assert(c.solids.some(s => s.x0 <= -18 && s.x1 >= 18 && s.y1 <= 0.05 && s.y0 < 0), 'missing solid y<=0 floor slab');
""",
        ),
        ModuleSpec(
            path="src/map_courtyard.js",
            purpose="Arena 1 — Sunset Courtyard (raised central bastion, 4 staircases, twin sniper towers, cover crates, fountain, jump pads)",
            depends_on=["src/world_builder.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.MapDefs", "courtyard"],
            subsystem_tags=["maps", "arena-courtyard"],
            spec="""Write `src/map_courtyard.js` (>= 5.8 KB) registering `window.FPS.MapDefs = window.FPS.MapDefs || {}; window.FPS.MapDefs.courtyard = { ... }`:
- Metadata: `id: 'courtyard', name: 'Sunset Courtyard', subtitle: 'Medieval Brick Plaza', sky: [0.95, 0.58, 0.34], fog: [0.93, 0.60, 0.38], fogNear: 24, fogFar: 72, bounds: 24`.
- `build(w)`: floor (`stone`), perimeter walls (`brick` + `stoneDark` battlements), central raised bastion (`y=0..2.2`) with 4 climbable staircases (`n/s/e/w`) and golden trim pillars, twin corner sniper towers with open arches, 6 wooden crate cover clusters, shallow courtyard water pools, 2 neon jump pads, **8 clear unobstructed ground spawns** (`y: 0.1`, facing inward toward `(0, 1.5, 0)` so initial 3D view shows the vivid courtyard & bastion!), **6 pickups** (`health/armor/ammo`), and **14 AI waypoints**.""",
            contract_test_js="""
const md = window.FPS.MapDefs.courtyard;
const c = md.build(new window.FPS.WorldBuilder.World()).compile(md.bounds);
assert(c.mesh.vertexCount() > 300 && c.solids.length >= 25 && c.spawns.length >= 8 && c.pickups.length >= 6 && c.waypoints.length >= 10);
""",
        ),
        ModuleSpec(
            path="src/map_bunker.js",
            purpose="Arena 2 — Cyber Bunker (neon reactor core, upper catwalks, ramps, hazard cover, 4 jump pads)",
            depends_on=["src/world_builder.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["bunker"],
            subsystem_tags=["maps", "arena-bunker"],
            spec="""Write `src/map_bunker.js` (>= 5.8 KB) registering `window.FPS.MapDefs.bunker`:
- Metadata: `id: 'bunker', name: 'Cyber Bunker', subtitle: 'Neon Reactor Core', sky: [0.09, 0.14, 0.26], fog: [0.10, 0.16, 0.30], fogNear: 20, fogFar: 66, bounds: 24`.
- `build(w)`: metallic floor (`metalDark`), fortified obsidian+neon walls, central glowing neon reactor tower (`neonBlue`/`neonPink`) with upper catwalk ring + 4 bridges, corner ramps/stairs, hazard-striped low cover bunkers, 4 jump pads launching onto catwalks, 8 clear unobstructed spawns facing center, 6 pickups, 14 AI waypoints.""",
            contract_test_js="""
const md = window.FPS.MapDefs.bunker;
const c = md.build(new window.FPS.WorldBuilder.World()).compile(md.bounds);
assert(c.mesh.vertexCount() > 300 && c.solids.length >= 25 && c.spawns.length >= 8 && c.pads.length >= 4);
""",
        ),
        ModuleSpec(
            path="src/map_skybridge.js",
            purpose="Arena 3 — Sky Citadel (twin elevated stone castles, 3 multi-tier sky bridges, central pagoda island)",
            depends_on=["src/world_builder.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["skybridge"],
            subsystem_tags=["maps", "arena-skybridge"],
            spec="""Write `src/map_skybridge.js` (>= 5.8 KB) registering `window.FPS.MapDefs.skybridge`:
- Metadata: `id: 'skybridge', name: 'Sky Citadel', subtitle: 'Twin Castle Bridges', sky: [0.38, 0.78, 0.96], fog: [0.55, 0.84, 0.98], fogNear: 28, fogFar: 80, bounds: 26`.
- `build(w)`: lush grass & stone deck, twin north/south stone castles with arches & stairs, 3 parallel elevated sky bridges with railings, central golden pagoda pavilion, crate barricades, decorative water moat, 4 jump pads, 8 clear inward-facing spawns, 6 pickups, 14 AI waypoints.""",
            contract_test_js="""
const md = window.FPS.MapDefs.skybridge;
const c = md.build(new window.FPS.WorldBuilder.World()).compile(md.bounds);
assert(c.mesh.vertexCount() > 300 && c.solids.length >= 25 && c.spawns.length >= 8 && c.waypoints.length >= 10);
""",
        ),
        ModuleSpec(
            path="src/map_foundry.js",
            purpose="Arena 4 — Lava Foundry + unified FPS.Maps registry, buildMap(), and 2D tactical blueprint thumbnail renderer",
            depends_on=["src/world_builder.js", "src/map_courtyard.js", "src/map_bunker.js", "src/map_skybridge.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Maps", "MAPS", "getMap", "buildMap", "drawMapThumbnail"],
            subsystem_tags=["maps", "arena-foundry", "thumbnails"],
            spec="""Write `src/map_foundry.js` (>= 6.6 KB) registering `window.FPS.MapDefs.foundry` AND exporting `window.FPS.Maps`:
- `foundry` (**Lava Foundry**): `sky: [0.28, 0.10, 0.08], fog: [0.34, 0.13, 0.09], fogNear: 20, fogFar: 64, bounds: 24`, obsidian+metal smelter arena with recessed lava pools (`kind: 'lava'`), steel catwalk bridges, central furnace forge with stairs, crate cover, jump pads, 8 spawns, 6 pickups, 14 waypoints.
- `window.FPS.Maps`:
  - `MAPS = [MapDefs.courtyard, MapDefs.bunker, MapDefs.skybridge, MapDefs.foundry]`
  - `getMap(id)` (fallback `MAPS[0]`)
  - `buildMap(id)`: builds & compiles map with `new FPS.WorldBuilder.World()`, returning `{ ...meta, ...compiled }`.
  - `drawMapThumbnail(ctx, mapId, w, h)`: draws crisp top-down 2D tactical blueprint showing solids, water/lava pools, jump pads, and spawn dots!""",
            contract_test_js="""
const Maps = window.FPS.Maps;
assert.strictEqual(Maps.MAPS.length, 4);
for (const m of Maps.MAPS) {
  const b = Maps.buildMap(m.id);
  assert(b.mesh.vertexCount() > 300 && b.solids.length >= 20 && b.spawns.length >= 8);
}
Maps.drawMapThumbnail(document.createElement('canvas').getContext('2d'), 'courtyard', 160, 120);
""",
        ),
        ModuleSpec(
            path="src/physics_move.js",
            purpose="Swept-AABB 3D collision solver, stair step-up, crouch clearance, jump pads, water/lava hazard zones, and walk bob",
            depends_on=["src/math_core.js", "src/map_foundry.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Physics", "P_RADIUS", "P_HEIGHT", "P_EYE", "boxOverlap", "playerAABB", "hitsWorld", "movePlayer"],
            subsystem_tags=["physics", "collision", "movement"],
            spec="""Write `src/physics_move.js` (>= 6.6 KB) creating `window.FPS.Physics = window.FPS.Physics || {}`:
- Constants: `P_RADIUS = 0.38`, `P_HEIGHT = 1.76`, `P_CROUCH = 1.18`, `P_EYE = 1.56`, `P_CROUCH_EYE = 1.02`, `GRAVITY = 26.0`, `JUMP_VEL = 9.6`, `WALK_SPEED = 7.4`, `CROUCH_SPEED = 4.2`, `STEP_HEIGHT = 0.52`.
- `bodyH(p)`, `eyeH(p)`, `boxOverlap(a, b)`, `playerAABB(p, x, y, z)`, `hitsWorld(p, x, y, z, world)`.
- `moveAxis(p, axis, delta, world)` with sub-stepping AND automatic stair step-up (`STEP_HEIGHT`) on horizontal collisions when grounded.
- `zoneAt(x, y, z, world)` (`'water'|'lava'|null`) and `padAt(p, world)`.
- `movePlayer(p, dt, input, world)`: applies yaw/pitch clamping (`[-1.42, 1.42]`), horizontal ground/air accel & friction, crouch ceiling check, jump & jump-pad impulse, water buoyancy, lava flag, arena bounds clamp, walk-bob `p.walkPhase` & `p.speedFrac`, returning `{ jumped, landed, padLaunched, inWater, inLava }`.""",
            contract_test_js="""
const Ph = window.FPS.Physics;
const world = window.FPS.Maps.buildMap('courtyard');
const sp = world.spawns[0];
const p = { id: 'me', x: sp.x, y: sp.y, z: sp.z, vx: 0, vy: 0, vz: 0, yaw: sp.yaw || 0, pitch: 0, onGround: true, crouch: false, alive: true, walkPhase: 0, speedFrac: 0 };
const sx = p.x, sz = p.z;
for (let i = 0; i < 45; i++) Ph.movePlayer(p, 0.033, { fwd: 1, right: 0, jump: i === 0, crouch: false }, world);
assert(Math.hypot(p.x - sx, p.z - sz) > 0.5, 'player failed to move');
assert(p.y >= -0.05 && p.y < 10, 'player fell through floor! y=' + p.y);
""",
        ),
        ModuleSpec(
            path="src/physics_ray.js",
            purpose="Exact Slab Ray-AABB world raycast, ray-player headshot detection, unified castRay, and line-of-sight losClear",
            depends_on=["src/math_core.js", "src/physics_move.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["rayBox", "rayWorld", "rayPlayer", "castRay", "losClear"],
            subsystem_tags=["physics", "raycast", "hitscan"],
            spec="""Write `src/physics_ray.js` (>= 5.8 KB) extending `window.FPS.Physics`:
- `rayBox(ox, oy, oz, dx, dy, dz, b, maxT)` exact IEEE-safe slab intersection returning `{ t, nx, ny, nz } | null`.
- `rayWorld(ox, oy, oz, dx, dy, dz, maxT, world)` returning closest solid hit `{ t, x, y, z, nx, ny, nz, solid } | null`.
- `rayPlayer(target, ox, oy, oz, dx, dy, dz, maxT)` returning `{ t, x, y, z, nx, ny, nz, player: target, headshot }` where `headshot` is `true` when hit Y is in the top 28% of `bodyH(target)`!
- `castRay(ox, oy, oz, dx, dy, dz, maxT, world, players, ignoreId)` returning unified closest hit (`kind: 'player'|'world'`, `t, x, y, z, nx, ny, nz, player, headshot`).
- `losClear(ax, ay, az, bx, by, bz, world)` returning `boolean`.""",
            contract_test_js="""
const Ph = window.FPS.Physics;
const target = { id: 'b1', x: 0, y: 0, z: -6, alive: true, crouch: false };
const hh = Ph.rayPlayer(target, 0, 1.6, 0, 0, 0, -1, 50);
assert(hh && hh.headshot === true && Math.abs(hh.t - 5.62) < 0.6);
const hb = Ph.rayPlayer(target, 0, 0.8, 0, 0, 0, -1, 50);
assert(hb && hb.headshot === false);
const world = window.FPS.Maps.buildMap('courtyard');
const cr = Ph.castRay(0, 1.6, 0, 0, 0, -1, 50, world, [target], 'me');
assert(cr && cr.t > 0);
""",
        ),
        ModuleSpec(
            path="src/characters_rig.js",
            purpose="Articulated 3D blocky voxel character renderer (head, visor, armor torso, swinging limbs, hit flash, held 3D gun)",
            depends_on=["src/math_core.js", "src/math_mat4.js", "src/renderer_mesh.js", "src/weapons_special.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Characters", "drawGunModel", "drawCharacter"],
            subsystem_tags=["characters", "3d-rig", "voxel"],
            spec="""Write `src/characters_rig.js` (>= 6.4 KB) defining `window.FPS.Characters = window.FPS.Characters || {}`:
- `drawGunModel(mb, baseMat, weapon, light, scale=1.0)`: transforms and renders every voxel box in `weapon.parts` via `mb.addTransformedBox`.
- `drawCharacter(mb, p, camDist, timeSec)`:
  - Looks up `FPS.Weapons.getSkin(p.skin)` and active weapon via `FPS.Weapons.getWeapon(p.weaponId)`.
  - Builds full articulated 3D blocky voxel character (boots, swinging left/right legs, armored torso + belt + chest emblem + backpack, swinging left arm, aiming right arm holding 3D gun via `drawGunModel`, chunky head with visor band, eyes, and helmet crest!).
  - Applies crouch compression, death fall tilt when `!p.alive`, and crisp bright hit-flash tint when `p.hitFlash > 0`.""",
            contract_test_js="""
const C = window.FPS.Characters; const R = window.FPS.Renderer; const W = window.FPS.Weapons;
const mb = new R.MeshBuf(8192);
const w = W.getWeapon(W.defaultLoadout()[0]);
const bot = { id: 'b1', x: 0, y: 0, z: -5, yaw: 0, pitch: 0, skin: 2, alive: true, crouch: false, walkPhase: 1.1, speedFrac: 0.8, hitFlash: 0, weaponId: w.id };
C.drawCharacter(mb, bot, 8, 1.0);
assert(mb.vertexCount() >= 180, 'got ' + mb.vertexCount());
""",
        ),
        ModuleSpec(
            path="src/characters_vm.js",
            purpose="First-person 3D weapon viewmodel (bob, recoil, reload, melee slash, muzzle flash), muzzleOf, and 2D Armory/Skin previews",
            depends_on=["src/math_core.js", "src/math_mat4.js", "src/renderer_mesh.js", "src/weapons_special.js", "src/characters_rig.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["drawViewmodel", "muzzleOf", "drawGunPreview2D", "drawSkinPreview2D"],
            subsystem_tags=["viewmodel", "armory-previews", "3d-weapons"],
            spec="""Write `src/characters_vm.js` (>= 6.2 KB) extending `window.FPS.Characters`:
- `drawViewmodel(mb, p, weaponOrDt, dtOrTime, maybeTime)`: supports BOTH `(mb, p, weapon, dt, timeSec)` AND `(mb, p, dt, timeSec)` (auto-resolving `weapon` from `FPS.Weapons.getWeapon(p.weaponId)` if omitted!).
  - Renders blocky right forearm + equipped 3D weapon in bottom-right camera view with walk figure-8 bob, recoil kick-back & pitch lift, reload dip tilt, weapon swap rise, melee slash arc, and glowing voxel muzzle flash burst when `p.muzzleTimer > 0`!
- `muzzleOf(p, weapon)` returning world-space `[x, y, z]` tracer/projectile origin.
- `drawGunPreview2D(canvas, weapon)` & `drawSkinPreview2D(canvas, skin)`: crisp pixel-art 2D previews for the Armory & Skins tabs.""",
            contract_test_js="""
const C = window.FPS.Characters; const R = window.FPS.Renderer; const W = window.FPS.Weapons;
const vm = new R.MeshBuf(4096);
const w = W.getWeapon(W.defaultLoadout()[0]);
const p = { id: 'me', x: 0, y: 0, z: 0, yaw: 0, pitch: 0, skin: 0, alive: true, walkPhase: 1.0, speedFrac: 0.7, weaponId: w.id, recoilKick: 0.2, muzzleTimer: 0.05, reloadTimer: 0, swapTimer: 0, meleeAnim: 0 };
C.drawViewmodel(vm, p, w, 0.016, 1.0);
assert(vm.vertexCount() >= 96, 'vm verts=' + vm.vertexCount());
const mz = C.muzzleOf(p, w);
assert(Array.isArray(mz) && mz.length === 3 && Number.isFinite(mz[0]));
C.drawGunPreview2D(document.createElement('canvas'), w);
C.drawSkinPreview2D(document.createElement('canvas'), W.SKINS[0]);
""",
        ),
        ModuleSpec(
            path="src/audio.js",
            purpose="Zero-dependency procedural Web Audio API synthesizer for all 18 weapon, combat, movement, pickup, and UI sound effects",
            depends_on=["src/math_core.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Audio", "AudioEngine", "unlock", "sfx"],
            subsystem_tags=["audio", "web-audio", "sfx"],
            spec="""Write `src/audio.js` (>= 6.6 KB) creating `AudioEngine` and attaching a ready singleton directly onto `window.FPS.Audio` (with `window.FPS.Audio.AudioEngine = AudioEngine`):
- Lazy safe `unlock()` creating `AudioContext || webkitAudioContext` inside try/catch, `setMuted(bool)`, `setVolume(0..1)`, per-channel cooldown rate-limiter, cached white/pink noise buffers.
- Synthesizes all 18 SFX in `sfx(name, vol=1.0)`: `rifle`, `smg`, `shotgun`, `pistol`, `sniper`, `plasma`, `rocket`, `melee`, `reload`, `empty`, `hit`, `headshot`, `kill`, `explosion`, `jump`, `jumpPad`, `pickup`, `damage`, `uiClick`, `countdown`, `victory`.""",
            contract_test_js="""
const A = window.FPS.Audio;
assert(A && typeof A.unlock === 'function' && typeof A.sfx === 'function');
A.unlock(); A.setVolume(0.7); A.setMuted(false);
for (const n of ['rifle','shotgun','sniper','plasma','rocket','melee','reload','hit','headshot','kill','explosion','jump','pickup','victory']) A.sfx(n, 0.8);
""",
        ),
        ModuleSpec(
            path="src/combat_fx.js",
            purpose="Combat state, voxel particles (blood/sparks/smoke/explosions), 3D tracer beams, explosive projectiles, pickups rendering, killfeed & toasts",
            depends_on=["src/math_core.js", "src/textures_atlas.js", "src/renderer_mesh.js", "src/physics_ray.js", "src/audio.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Combat", "createCombatState", "bloodBurst", "sparkBurst", "addTracer", "spawnProjectile", "updateEffects", "updateProjectiles", "renderEffects", "addKillFeed", "addToast"],
            subsystem_tags=["combat", "particles", "projectiles", "effects"],
            spec="""Write `src/combat_fx.js` (>= 6.6 KB) initializing `window.FPS.Combat = window.FPS.Combat || {}`:
- `createCombatState()` returning `{ particles: [], tracers: [], projectiles: [], pickups: [], killFeed: [], toastMsg: '', toastTimer: 0, screenShake: 0 }`.
- Voxel particles: `spawnParticle`, `bloodBurst`, `sparkBurst`, `smokePuff`, `explosionBurst`, `addTracer`, `updateEffects(state, dt)` (gravity, bounce/fade, screenShake decay, toast/killfeed timers).
- Projectiles & splash explosions: `spawnProjectile(game, shooter, weapon, ox, oy, oz, dx, dy, dz)`, `explode(game, x, y, z, radius, maxDmg, byId, cause)`, `updateProjectiles(game, dt)` (supports both `(game, dt)` and `(state, game, dt)`!).
- `renderEffects(state, dynBuf, alphaBuf, camRight, camUp, timeSec)`: renders voxel particles, 3D tracer beams, flying rockets, and spinning bobbing pickup cubes (`heart`/`shieldTex`/`ammoTex`)!
- `addKillFeed(game, killerName, victimName, cause)` and `addToast(game, msg)`.""",
            contract_test_js="""
const Cb = window.FPS.Combat; const R = window.FPS.Renderer;
const st = Cb.createCombatState();
Cb.sparkBurst(st, 0, 1, 0, 8, [1, 0.8, 0.2], 4);
Cb.addTracer(st, 0, 1, 0, 0, 1, -10, [1, 0.9, 0.2], 0.08, 0.15);
Cb.updateEffects(st, 0.03);
const db = new R.MeshBuf(2048), ab = new R.MeshBuf(2048);
Cb.renderEffects(st, db, ab, [1, 0, 0], [0, 1, 0], 1.0);
assert(ab.vertexCount() > 0, 'effects should emit geometry');
""",
        ),
        ModuleSpec(
            path="src/combat_weapons.js",
            purpose="Player combat state, weapon fire/reload/swap state machine, armor-mitigated damage, eliminations, respawns, and pickups logic",
            depends_on=["src/math_core.js", "src/weapons_special.js", "src/map_foundry.js", "src/physics_ray.js", "src/characters_vm.js", "src/audio.js", "src/combat_fx.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["createPlayerState", "getActiveWeapon", "tryFire", "fireWeapon", "startReload", "swapTo", "applyDamage", "respawnPlayer", "initPickups", "updatePickups"],
            subsystem_tags=["combat", "weapons-logic", "pickups"],
            spec="""Write `src/combat_weapons.js` (>= 6.8 KB) extending `window.FPS.Combat`:
- `createPlayerState(id, name, isHuman, skinIdx, loadout)`: ALWAYS initializes valid 5-slot `loadout`, numeric `ammo[]`, and numeric `reserve[]` from `FPS.Weapons.getWeapon(wid)`, plus `hp: 100, maxHp: 100, armor: 50, maxArmor: 100, alive: true, slot: 0, weaponId, kills: 0, deaths: 0, streak: 0, shotsFired: 0, shotsHit: 0`, timers, and movement state.
- `getActiveWeapon(p)`, `canFire(p)`, `tryFire(game, p, dt)`, `fireWeapon(game, p)` (handles `hitscan`, `beam`, `melee`, and `projectile`, increments `p.shotsFired`, decrements `p.ammo[p.slot]`, triggers recoil/muzzle/tracers/particles/audio, auto-reloads on 0).
- `startReload(game, p)`, `finishReload(p)`, `swapTo(game, p, slot)`.
- `applyDamage(game, target, dmg, byId, cause, isHeadshot)` (40% armor absorption, hitmarker/headshot chime, directional hit flash), `killPlayer(game, victim, byId, cause)`, `respawnPlayer(game, p)` (chooses spawn farthest from enemies!).
- `initPickups(game)` & `updatePickups(game, dt)` (health +45, armor +40, ammo refill, 14s respawn).""",
            contract_test_js="""
const Cb = window.FPS.Combat; const W = window.FPS.Weapons; const Maps = window.FPS.Maps;
const world = Maps.buildMap('courtyard');
const me = Cb.createPlayerState('me', 'PLAYER', true, 0, W.defaultLoadout());
const bot = Cb.createPlayerState('b1', 'BOT1', false, 1, W.defaultLoadout());
me.x = 0; me.y = 0; me.z = 5; me.yaw = 0; bot.x = 0; bot.y = 0; bot.z = -3;
const game = { world, players: [me, bot], combat: Cb.createCombatState(), time: 0 };
Cb.initPickups(game);
const a0 = me.ammo[0];
Cb.fireWeapon(game, me);
assert.strictEqual(me.shotsFired, 1);
assert.strictEqual(me.ammo[0], a0 - 1);
Cb.swapTo(game, me, 1); assert.strictEqual(me.slot, 1);
const tot0 = bot.hp + bot.armor;
Cb.applyDamage(game, bot, 40, 'me', 'shot', false);
assert(bot.hp + bot.armor < tot0);
""",
        ),
        ModuleSpec(
            path="src/bots.js",
            purpose="3-tier tactical AI bots (Rookie/Veteran/Ace) with LOS targeting, strafing, pickup seeking, waypoint patrol, stuck recovery, and weapon swapping",
            depends_on=["src/math_core.js", "src/weapons_special.js", "src/map_foundry.js", "src/physics_ray.js", "src/combat_weapons.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Bots", "BOT_DIFFICULTIES", "BOT_NAMES", "makeBot", "botThink"],
            subsystem_tags=["ai", "bots", "pathing"],
            spec="""Write `src/bots.js` (>= 6.6 KB) attaching `window.FPS.Bots`:
- `BOT_DIFFICULTIES` (Rookie, Veteran, Ace) & `BOT_NAMES` (12 callsigns).
- `makeBot(id, name, difficultyIdx, skinIdx, loadout)` using `FPS.Combat.createPlayerState` + `ai` controller state.
- `botThink(bot, game, dt)`: scans visible enemies (`losClear`), prioritizes health/armor/ammo pickups when hurt/low, patrols `game.world.waypoints` with stuck-jump recovery, strafes & hops in combat, swaps slots by distance, smoothly turns & aims with difficulty-tuned spread, returns `{ fwd, right, jump, crouch, fire, reload, swapSlot, yaw, pitch }`.""",
            contract_test_js="""
const B = window.FPS.Bots; const Cb = window.FPS.Combat; const W = window.FPS.Weapons; const Maps = window.FPS.Maps;
const world = Maps.buildMap('courtyard');
const me = Cb.createPlayerState('me', 'PLAYER', true, 0, W.defaultLoadout());
const bot = B.makeBot('b1', 'VEX-09', 1, 2, W.defaultLoadout());
me.z = 8; bot.z = -8;
const game = { world, players: [me, bot], combat: Cb.createCombatState(), time: 1.0 };
Cb.initPickups(game);
const inp = B.botThink(bot, game, 0.05);
assert(inp && typeof inp.fwd === 'number' && typeof inp.yaw === 'number' && typeof inp.fire === 'boolean');
""",
        ),
        ModuleSpec(
            path="src/hud.js",
            purpose="Crisp 2D Arcade Canvas HUD (dynamic crosshair, headshot hitmarker, scoreboard, killfeed, minimap radar, HP/Armor bars, 5-slot hotbar, 3D bot tags)",
            depends_on=["src/math_core.js", "src/math_mat4.js", "src/weapons_special.js", "src/combat_weapons.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.HUD", "init", "resize", "drawHUD"],
            subsystem_tags=["hud", "canvas-2d", "radar", "crosshair"],
            spec="""Write `src/hud.js` (>= 7.0 KB) attaching `window.FPS.HUD`:
- `init(canvas)`, `resize()`, `worldToScreen(x, y, z, viewProj, w, h)`, pixel primitives (`txt`, `box`, `frame`, `meter`), and `drawHUD(game, dt)`:
  - Dynamic 4-bar crosshair + white/gold hitmarker X + reload bar.
  - Top-center arcade scoreboard (`KILLS`, `MM:SS` timer, Arena name, `BEST`), responsive at 390px mobile width.
  - Top-left minimap radar (solids, pickups, enemy triangles, player FOV cone).
  - Top-right fading killfeed.
  - Bottom-left HP + Armor pixel bars, bottom-right Weapon name + `AMMO / RESERVE` + 5-slot hotbar (`1-5`).
  - World-space floating enemy name + mini HP bars projected via `FPS.Math3D.mat4Project`.
  - Red directional damage vignette & centered streak/pickup toast banners.""",
            contract_test_js="""
const H = window.FPS.HUD; const Cb = window.FPS.Combat; const W = window.FPS.Weapons; const Maps = window.FPS.Maps; const M = window.FPS.Math3D;
H.init(document.getElementById('hud')); H.resize();
const world = Maps.buildMap('courtyard');
const me = Cb.createPlayerState('me', 'PLAYER', true, 0, W.defaultLoadout());
const bot = Cb.createPlayerState('b1', 'VEX-09', false, 1, W.defaultLoadout()); bot.z = -10;
const game = { mode: 'playing', world, players: [me, bot], me, combat: Cb.createCombatState(), timeLeft: 150, bestKills: 5, viewProj: M.mat4Identity(M.mat4Create()), time: 1.0 };
Cb.initPickups(game);
H.drawHUD(game, 0.016);
""",
        ),
        ModuleSpec(
            path="src/input.js",
            purpose="Unified keyboard, mouse/pointer-lock, arrow-key/drag look, and responsive mobile dual-stick #touch controls",
            depends_on=["src/math_core.js"],
            min_bytes=4400,
            max_tokens=2400,
            required_exports=["window.FPS.Input", "init", "gather", "setSensitivity", "requestPointer", "releasePointer"],
            subsystem_tags=["input", "controls", "touch"],
            spec="""Write `src/input.js` (>= 6.0 KB) attaching `window.FPS.Input`:
- Tracks `KeyW/A/S/D`, `ArrowLeft/Right/Up/Down` (smooth yaw/pitch camera look without needing pointer lock!), `Space` jump, `ShiftLeft/KeyC` crouch, `KeyF` + left mouse click fire (works even without pointer lock!), `KeyR` reload, `Digit1`–`Digit5` slots, `Escape`/`KeyP` pause callback, mouse wheel slot cycle.
- Supports pointer lock (`requestPointer`, `releasePointer`, `isPointerLocked`) AND drag-look fallback.
- Binds mobile `#touch` joystick (`#stick-base`, `#stick-knob`) + `#t-fire`, `#t-jump`, `#t-reload`, `#t-swap`, `#t-pause` + `applyTouchMode(mode)`.
- `gather(dt)` returns `{ fwd, right, jump, crouch, fire, reload, swapSlot, yawDelta, pitchDelta }`.""",
            contract_test_js="""
const I = window.FPS.Input;
I.init(document.getElementById('gl'), { onPause() {}, onFireClick() {} });
I.setSensitivity(1.1);
const g = I.gather(0.016);
assert(g && typeof g.fwd === 'number' && typeof g.yawDelta === 'number' && typeof g.fire === 'boolean');
""",
        ),
        ModuleSpec(
            path="src/ui_menus.js",
            purpose="Chunky arcade screen router (PLAY, ARENAS with 2D maps, 5-tab ARMORY with gun previews, SKINS, SETTINGS, Pause & GameOver UI)",
            depends_on=["src/math_core.js", "src/weapons_special.js", "src/map_foundry.js", "src/characters_vm.js", "src/audio.js"],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.Menus", "initMenus", "renderMenuTab", "updateGameOverUI"],
            subsystem_tags=["arcade-menus", "armory-ui", "dom"],
            spec="""Write `src/ui_menus.js` (>= 6.6 KB) attaching `window.FPS.Menus`:
- `initMenus(game, actions)` wires `#menu-tabs` (`PLAY`, `ARENAS`, `ARMORY`, `SKINS`, `SETTINGS`), `#start-btn`, `#resume-btn`, `#restart-btn`, `#again-btn`, `#menu-btn`, `#gameover-menu-btn`.
- `renderMenuTab(tabName)`:
  - `PLAY`: Arena pills, Difficulty (`Rookie/Veteran/Ace`), Bot count (`3/5/7`), stats readout.
  - `ARENAS`: 4 map cards with live 2D canvas blueprint previews (`FPS.Maps.drawMapThumbnail`).
  - `ARMORY`: 5 category tabs with live 2D pixel-gun canvas previews (`FPS.Characters.drawGunPreview2D`), damage/RPM/accuracy stat bars, equip toggle saving to `localStorage`.
  - `SKINS`: 8 character skin cards with `FPS.Characters.drawSkinPreview2D`.
  - `SETTINGS`: Sensitivity, Audio Volume, Mute toggle, Touch Mode (`auto/on/off`), Reset Stats.
- `updatePauseUI(game)` and `updateGameOverUI(game)` updating scoreboard table and final kills/best stats.""",
            contract_test_js="""
const Mn = window.FPS.Menus; const W = window.FPS.Weapons; const M = window.FPS.Math3D;
const game = { mapId: 'courtyard', difficulty: 1, botCount: 5, loadout: W.defaultLoadout(), skinIdx: 0, profile: M.loadProfile(), players: [] };
Mn.initMenus(game, { startMatch() {}, togglePause() {}, restart() {}, leaveMatch() {}, onSettingChange() {} });
Mn.renderMenuTab('PLAY'); Mn.renderMenuTab('ARMORY'); Mn.renderMenuTab('SKINS');
""",
        ),
        ModuleSpec(
            path="src/game_loop.js",
            purpose="Main game loop, 3D WebGL frame pipeline, bot/player simulation, match lifecycle, and __SHADOWBOX_FPS__ oracle hook",
            depends_on=[
                "src/math_core.js", "src/math_mat4.js", "src/textures_atlas.js", "src/renderer_mesh.js",
                "src/renderer_gl.js", "src/weapons_special.js", "src/world_builder.js", "src/map_foundry.js",
                "src/physics_move.js", "src/physics_ray.js", "src/characters_rig.js", "src/characters_vm.js",
                "src/audio.js", "src/combat_fx.js", "src/combat_weapons.js", "src/bots.js", "src/hud.js",
                "src/input.js", "src/ui_menus.js",
            ],
            min_bytes=5400,
            max_tokens=2400,
            required_exports=["window.FPS.App", "window.__SHADOWBOX_FPS__", "init", "startMatch", "togglePause", "restart"],
            subsystem_tags=["game-loop", "integration", "webgl-render"],
            spec="""Write `src/game_loop.js` (>= 6.8 KB) attaching `window.FPS.App` AND `window.__SHADOWBOX_FPS__`:
- Manages `G` (`mode: 'menu'|'playing'|'paused'|'gameover'`, `mapId`, `difficulty: 1`, `botCount: 5`, `timeLeft`, `profile`, `loadout`, `skinIdx`, `world`, `players`, `me`, `combat`, `renderer`, `dynBuf`, `alphaBuf`, `vmBuf`, `projMat`, `viewMat`, `viewProj`, `vmProjMat`).
- `init()`: loads profile, saves profile immediately to `localStorage`, builds atlas (`FPS.Textures.buildAtlas()`), initializes `WebGLRenderer` with `atlas.canvas`, initializes `FPS.HUD`, `FPS.Input`, `FPS.Menus`, loads initial preview map (`FPS.Maps.buildMap('courtyard')` + `renderer.uploadStatic(world.mesh)`), starts `requestAnimationFrame(loop)`.
- `startMatch(mapId)`: builds arena, uploads static mesh, creates human player + `botCount` AI bots via `FPS.Bots.makeBot` placed cleanly at distinct map spawns facing inward (`y: sp.y, yaw: sp.yaw`), initializes pickups, unlocks `FPS.Audio.unlock()`, hides overlays, sets `mode = 'playing'`.
- `stepGame(dt)`: gathers input (`FPS.Input.gather`), updates `me.yaw`/`me.pitch`, moves human & bots via `FPS.Physics.movePlayer`, runs `FPS.Combat.tryFire`, `startReload`, `swapTo`, `updateProjectiles`, `updateEffects`, `updatePickups`, decrements `timeLeft`, updates `bestKills` in `localStorage`.
- `renderFrame(dt)`: computes right-handed Y-up `mat4Perspective` + `mat4LookAt(viewMat, camX, camY, camZ, camX+fx, camY+fy, camZ+fz, 0, 1, 0)` + `mat4Mul(viewProj, projMat, viewMat)` (orbiting camera in menu, first-person eye camera in match!), fills `dynBuf` (bots), `alphaBuf` (world.alphaMesh + particles/tracers), `vmBuf` (`drawViewmodel`), calls `renderer.render(...)` and `FPS.HUD.drawHUD(G, dt)`.
- `togglePause()`, `restart()`, `endMatch()`, `leaveMatch()`.
- `window.__SHADOWBOX_FPS__ = { getState(), restart(), setWeapon(slot) }` matching exact contract fields!
- Boots safely on `DOMContentLoaded` (or immediately if readyState !== 'loading').""",
            contract_test_js="""
const App = window.FPS.App; const Hook = window.__SHADOWBOX_FPS__;
assert(App && Hook && typeof App.startMatch === 'function' && typeof Hook.getState === 'function');
App.init();
App.startMatch('courtyard');
const s1 = Hook.getState();
assert.strictEqual(s1.mode, 'playing'); assert(s1.botsAlive >= 3 && s1.hp > 0 && s1.ammo > 0);
App.togglePause(); assert.strictEqual(Hook.getState().mode, 'paused');
Hook.restart(); assert.strictEqual(Hook.getState().mode, 'playing');
""",
        ),
        ModuleSpec(
            path="index.html",
            purpose="Zero-dependency offline HTML5 shell with WebGL/HUD canvases, arcade overlays, touch pad, and ordered 25-module script tags",
            depends_on=["styles/base.css", "styles/menus.css", "src/game_loop.js"],
            min_bytes=4200,
            max_tokens=1750,
            required_exports=[
                'id="gl"', 'id="hud"', 'id="start-overlay"', 'id="start-btn"',
                'id="pause-overlay"', 'id="resume-btn"', 'id="restart-btn"',
                'id="gameover-overlay"', 'id="again-btn"', 'src="src/math_core.js"', 'src="src/game_loop.js"',
            ],
            subsystem_tags=["html", "shell"],
            spec="""Write `index.html` (>= 4.4 KB) — 100% offline zero-dependency HTML5 document:
- Links ONLY local `styles/base.css` and `styles/menus.css`.
- `<canvas id="gl"></canvas>` and `<canvas id="hud"></canvas>`.
- `#start-overlay` with title, stats strip (`#stat-best`, `#stat-total`, `#stat-matches`), `#menu-tabs`, `#menu-body`, and prominent green `#start-btn` ("PLAY VS BOTS").
- `#pause-overlay.overlay.dark.hidden` (`#resume-btn`, `#restart-btn`, `#menu-btn`, control hints).
- `#gameover-overlay.overlay.dark.hidden` (final stats, `#final-board`, `#again-btn`, `#gameover-menu-btn`).
- `#touch.hidden` (`#stick-base`, `#stick-knob`, `#t-fire`, `#t-jump`, `#t-reload`, `#t-swap`, `#t-pause`).
- Ordered `<script src="...">` tags for ALL 25 JS files in exact topological order:
  1. `src/math_core.js`
  2. `src/math_mat4.js`
  3. `src/textures_patterns.js`
  4. `src/textures_atlas.js`
  5. `src/renderer_mesh.js`
  6. `src/renderer_gl.js`
  7. `src/weapons_primary.js`
  8. `src/weapons_special.js`
  9. `src/world_builder.js`
  10. `src/map_courtyard.js`
  11. `src/map_bunker.js`
  12. `src/map_skybridge.js`
  13. `src/map_foundry.js`
  14. `src/physics_move.js`
  15. `src/physics_ray.js`
  16. `src/characters_rig.js`
  17. `src/characters_vm.js`
  18. `src/audio.js`
  19. `src/combat_fx.js`
  20. `src/combat_weapons.js`
  21. `src/bots.js`
  22. `src/hud.js`
  23. `src/input.js`
  24. `src/ui_menus.js`
  25. `src/game_loop.js`""",
        ),
    ]

    return ProjectSpec(
        project_id=project_id,
        domain="webgl-3d-fps",
        title="Voxel Arena 3D — Local 4B 28-Module 165+ KB WebGL FPS",
        goal=(
            "Author a complete, 165+ KB, 28-module, zero-dependency 3D WebGL Voxel Arena First-Person Shooter "
            "using local Qwen3.5-4B + LoRA and Shadowbox distilled architectural contracts & subsystem experiences."
        ),
        architecture_contracts_md=LOCAL_EXTRA_CONTRACTS,
        modules=modules,
        target_min_total_bytes=155_000,
        bundle_output="dist/voxel-arena-3d-local4b-bundle.html",
    )
