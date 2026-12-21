/* Shadowbox Studio V1.0 — Reactive Desktop Frontend (Zero Dependencies) */
(() => {
  const $ = (id) => document.getElementById(id);
  const VIEW_TITLES = {
    build: 'Build Studio',
    memory: 'Memory & Skills',
    teacher: 'Observer & Cloud Teacher',
    models: 'Models & LoRA Forge',
    benchmarks: 'Benchmarks & System Health',
  };

  const PRESETS = {
    fps3d: {
      mode: 'orchestrate',
      domain: 'webgl-3d-fps',
      prompt: 'Build a 16-module, 160+ KB zero-dependency 3D WebGL Voxel Arena First-Person Shooter with 4 multi-level arenas, 16 weapons across 5 tabs, 8 character skins, tactical AI bots, 3D weapon viewmodel, Web Audio SFX, 2D arcade HUD, and mobile touch controls.',
    },
    saas: {
      mode: 'single',
      domain: 'web-app',
      prompt: 'Build a multi-view offline SaaS Issue & Sprint Tracker with Overview KPIs, SVG Bar Chart, Board/Table filtering, localStorage persistence, Dark/Light theme toggle, and zero mobile overflow at 390x844.',
    },
    arcade: {
      mode: 'single',
      domain: 'html5-game',
      prompt: 'Build a Neon Brick Breaker HTML5 Canvas arcade game with crisp Start/Pause/Game Over overlays, procedural Web Audio SFX, multi-row colored bricks, paddle physics, and localStorage high-score persistence.',
    },
  };

  let allSkills = [];
  let allExps = [];
  let showingVision = false;

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
  }

  function addLog(tag, detail, kind = '') {
    const tl = $('live-timeline');
    if (!tl) return;
    const now = new Date().toISOString().slice(11, 19);
    const row = document.createElement('div');
    row.className = `log-row ${kind}`;
    row.innerHTML = `<div class="log-meta"><span>${esc(tag)}</span><span>${now} UTC</span></div><div class="log-body">${esc(detail)}</div>`;
    tl.prepend(row);
    while (tl.children.length > 120) tl.removeChild(tl.lastChild);
  }

  // Navigation switching
  document.querySelectorAll('.nav-item').forEach((btn) => {
    btn.addEventListener('click', () => {
      const view = btn.dataset.view;
      document.querySelectorAll('.nav-item').forEach((b) => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.view').forEach((v) => v.classList.toggle('active', v.id === `view-${view}`));
      $('view-title').textContent = VIEW_TITLES[view] || 'Shadowbox Studio';
      if (view === 'memory') refreshMemory();
      if (view === 'models' || view === 'benchmarks') refreshDoctor();
      if (view === 'benchmarks') refresh3dStats();
    });
  });

  // Preset chips
  document.querySelectorAll('.chip[data-preset]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const p = PRESETS[chip.dataset.preset];
      if (!p) return;
      $('sel-mode').value = p.mode;
      $('sel-domain').value = p.domain;
      $('prompt-input').value = p.prompt;
    });
  });

  async function refreshStatus() {
    try {
      const r = await fetch('/api/status');
      const d = await r.json();
      $('engine-label').textContent = `${d.model || 'Qwen3.5-4B'} · ${d.lora || 'base'}`;
      $('lock-pill').textContent = d.lock && d.lock.intact ? `SHA-256 LOCK: ${d.lock.files_verified}/${d.lock.files_verified}` : 'LOCK CHECK';
      $('nav-skills-cnt').textContent = (d.counts && d.counts.skills) || 0;

      const mem = d.memory || {};
      const usedMb = Number(mem.app_ram_mb || 0);
      const pct = Math.min(100, Math.round((usedMb / 12288) * 100));
      $('ram-pct').textContent = `${pct}%`;
      const fill = $('ram-fill');
      fill.style.width = `${Math.max(6, pct)}%`;
      fill.classList.toggle('warn', pct > 80);
      $('ram-detail').textContent = `${Math.round(usedMb)} MB / 12,288 MB (${mem.system_used_gb || 0}/${mem.system_total_gb || 0} GB sys)`;
    } catch (_) {}
  }

  async function refreshWorkspaces() {
    try {
      const r = await fetch('/api/v1/workspaces');
      const d = await r.json();
      const sel = $('sel-workspace');
      const cur = sel.value;
      sel.innerHTML = '<option value="">Select workspace...</option>';
      (d.workspaces || []).forEach((w) => {
        const opt = document.createElement('option');
        opt.value = w.url;
        opt.textContent = `${w.name} (${w.kb} KB)`;
        sel.appendChild(opt);
      });
      if (cur) sel.value = cur;
    } catch (_) {}
  }

  async function refreshMemory() {
    try {
      const [sr, er] = await Promise.all([fetch('/api/skills'), fetch('/api/experiences')]);
      allSkills = (await sr.json()).skills || [];
      allExps = (await er.json()).experiences || [];
      renderMemory();
    } catch (_) {}
  }

  function renderMemory() {
    const q = ($('mem-search').value || '').toLowerCase().trim();
    const sk = allSkills.filter((s) => !q || JSON.stringify(s).toLowerCase().includes(q));
    const ex = allExps.filter((e) => !q || JSON.stringify(e).toLowerCase().includes(q));
    $('skills-total').textContent = sk.length;
    $('exp-total').textContent = ex.length;
    $('nav-skills-cnt').textContent = allSkills.length;

    $('studio-skills-list').innerHTML = sk.length
      ? sk.map((s) => `
          <div class="mem-card">
            <div class="mem-head">
              <span class="mem-title">${esc(s.name || s.skill_id)}</span>
              <span class="pill ${s.status === 'active' ? 'pill-ok' : 'pill-warn'}">${esc(s.status)} · v${s.active_version || 1}</span>
            </div>
            <div class="mem-desc">${esc(s.trigger_summary || '')}</div>
            <div class="mem-foot">
              <span>domain: ${esc(s.domain)}</span>
              <span>score: ${Number(s.net_value_score || 0).toFixed(2)}</span>
              <span>uses: ${s.usage_count || 0}</span>
              <button class="btn btn-sm btn-ghost" style="margin-left:auto" onclick="window.__rollbackSkill('${esc(s.skill_id)}')">Versions</button>
              <button class="btn btn-sm btn-ghost" onclick="window.__toggleSkill('${esc(s.skill_id)}','${s.status === 'active' ? 'demoted' : 'active'}')">${s.status === 'active' ? 'Demote' : 'Activate'}</button>
            </div>
          </div>`).join('')
      : '<div class="preview-empty">No matching skills yet.</div>';

    $('studio-exp-list').innerHTML = ex.length
      ? ex.map((e) => `
          <div class="mem-card">
            <div class="mem-head">
              <span class="mem-title">[${esc(e.category)}] ${esc(e.trigger_context || '')}</span>
              <span class="pill">${esc(e.domain || 'general')}</span>
            </div>
            <div class="mem-desc">${esc(e.action_rule || '')}</div>
            <div class="mem-foot"><span>source: ${esc(e.source)}</span><span>score: ${Number(e.net_value_score || 0).toFixed(2)}</span></div>
          </div>`).join('')
      : '<div class="preview-empty">No matching experiences yet.</div>';
  }

  window.__toggleSkill = async (skillId, nextStatus) => {
    await fetch(`/api/v1/skills/${encodeURIComponent(skillId)}/status`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: nextStatus }),
    });
    refreshMemory();
  };

  window.__rollbackSkill = async (skillId) => {
    try {
      const vr = await fetch(`/api/v1/skills/${encodeURIComponent(skillId)}/versions`);
      const vd = await vr.json();
      const versions = vd.versions || [];
      if (versions.length < 2) {
        addLog('SKILL_VERSIONS', `${skillId}: only v${vd.active_version || 1} exists (${versions[0] ? versions[0].git_commit_sha.slice(0, 8) : 'initial'}).`);
        return;
      }
      const prev = versions[1];
      const rb = await fetch(`/api/v1/skills/${encodeURIComponent(skillId)}/rollback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ version: prev.version }),
      });
      const rbd = await rb.json();
      addLog('SKILL_ROLLBACK', `${skillId} -> v${rbd.rolled_back_to_version} (git_restored=${rbd.git_restored})`, rbd.ok ? 'ok' : 'err');
      refreshMemory();
    } catch (err) {
      addLog('SKILL_ROLLBACK_ERR', String(err), 'err');
    }
  };

  async function refreshDoctor() {
    try {
      const r = await fetch('/api/v1/doctor');
      const d = await r.json();
      const hw = d.hardware || {};
      const checks = d.checks || {};

      $('health-grid').innerHTML = Object.entries(checks).map(([k, v]) => `
        <div class="health-row">
          <span class="health-key">${v.ok ? '✅' : '⚠️'} ${esc(k)}</span>
          <span class="health-val">${esc(v.detail)}</span>
        </div>`).join('');

      const live = checks.llama_server_live && checks.llama_server_live.ok;
      $('model-live-pill').textContent = live ? 'LLAMA-SERVER LIVE' : 'STANDBY';
      $('model-live-pill').className = `pill ${live ? 'pill-ok' : 'pill-warn'}`;
      $('engine-dot').classList.toggle('off', !live);

      $('model-info-list').innerHTML = [
        ['Platform / Arch', `${hw.os_name || '?'} / ${hw.arch || '?'}`],
        ['Accelerator', `${hw.accelerator || 'cpu'} (${hw.gpu_name || 'CPU'})`],
        ['RAM Envelope', `${hw.ram_available_gb || 0} GB free / ${hw.ram_total_gb || 0} GB total (rec ctx=${hw.recommended_ctx || 6144})`],
        ['Backbone GGUF', (checks.backbone_gguf && checks.backbone_gguf.detail) || '—'],
        ['Multimodal Vision', (checks.mmproj_vision && checks.mmproj_vision.detail) || '—'],
        ['Active LoRA', (checks.lora_adapter && checks.lora_adapter.detail) || '—'],
      ].map(([k, v]) => `<div class="health-row"><span class="health-key">${esc(k)}</span><span class="health-val">${esc(v)}</span></div>`).join('');

      const tOk = checks.cloud_teacher && checks.cloud_teacher.ok;
      $('teacher-status').textContent = tOk ? 'KEY CONFIGURED' : 'KEY NOT SET';
      $('teacher-status').className = `pill ${tOk ? 'pill-ok' : 'pill-warn'}`;
    } catch (_) {}

    try {
      const ar = await fetch('/api/v1/models/adapters');
      const ad = await ar.json();
      const sel = $('sel-lora-adapter');
      if (sel) {
        sel.innerHTML = '<option value="">Base Model (No LoRA)</option>';
        (ad.adapters || []).forEach((a) => {
          const opt = document.createElement('option');
          opt.value = a.path;
          opt.textContent = `${a.name} (${a.size_mb} MB)${a.active ? ' · Active' : ''}`;
          if (a.active) opt.selected = true;
          sel.appendChild(opt);
        });
      }
    } catch (_) {}

    try {
      const hr = await fetch('/api/v1/observer/hooks/status');
      const hd = await hr.json();
      const el = $('hook-install-val');
      if (el) el.textContent = hd.claude_hook_installed ? 'Installed in ~/.claude/settings.json' : 'Not installed yet (ready)';
    } catch (_) {}

    try {
      const er = await fetch('/api/v1/exports');
      const ed = await er.json();
      const files = ed.exports || [];
      $('exports-list').innerHTML = files.length
        ? files.map((f) => `<div class="health-row"><span class="health-key">${esc(f.name)}</span><span class="health-val">${f.kb} KB · ${f.rows} rows</span></div>`).join('')
        : '<div class="preview-empty">No Colab SFT JSONL exports yet.</div>';
    } catch (_) {}
  }

  async function refresh3dStats() {
    try {
      const r = await fetch('/api/v1/benchmarks/summary');
      const d = await r.json();
      const loc = d.fps3d_local;
      const tch = d.fps3d_teacher;
      const best = (loc && Number(loc.integration_score || 0) > 0) ? loc : tch;
      if (best) {
        const kb = ((best.total_bytes || 0) / 1024).toFixed(1);
        const sc = Number(best.integration_score || 0).toFixed(3);
        const locNote = (loc && best !== loc && (loc.completed_modules || 0) > 0)
          ? ` · Local 4B: ${loc.completed_modules}/${loc.total_modules} mods`
          : '';
        $('kpi-3d-val').textContent = `0.100 → ${sc}`;
        $('kpi-3d-sub').textContent = `${kb} KB · ${best.completed_modules || 0}/${best.total_modules || 16} Modules Verified${locNote}`;
      }
    } catch (_) {}
  }

  // Trigger Dream Mode
  async function runDreamMode() {
    addLog('DREAM_MODE', 'Running Contrastive Compiler + Security Gate + Memory GC...');
    try {
      const r = await fetch('/api/idle/run', { method: 'POST' });
      const d = await r.json();
      addLog('DREAM_DONE', JSON.stringify(d.summary || d), d.ok ? 'ok' : 'err');
      refreshMemory();
      refreshStatus();
    } catch (err) {
      addLog('DREAM_ERR', String(err), 'err');
    }
  }
  $('btn-dream-top').addEventListener('click', runDreamMode);
  $('btn-dream-mem').addEventListener('click', runDreamMode);
  $('mem-search').addEventListener('input', renderMemory);
  $('btn-clear-log').addEventListener('click', () => { $('live-timeline').innerHTML = ''; });
  $('btn-recheck-health').addEventListener('click', refreshDoctor);
  $('btn-refresh-models').addEventListener('click', refreshDoctor);

  // Workspace Preview selector & Vision frame toggle
  $('sel-workspace').addEventListener('change', (e) => {
    const url = e.target.value;
    showingVision = false;
    $('ws-vision-img').classList.add('hidden');
    if (url) {
      $('ws-iframe').src = url;
      $('ws-iframe').classList.remove('hidden');
      $('ws-empty').classList.add('hidden');
    } else {
      $('ws-iframe').classList.add('hidden');
      $('ws-empty').classList.remove('hidden');
    }
  });

  $('btn-toggle-vision').addEventListener('click', () => {
    showingVision = !showingVision;
    if (showingVision) {
      $('ws-vision-img').src = `/api/preview/screenshot?t=${Date.now()}`;
      $('ws-vision-img').classList.remove('hidden');
      $('ws-iframe').classList.add('hidden');
      $('ws-empty').classList.add('hidden');
    } else {
      $('ws-vision-img').classList.add('hidden');
      if ($('sel-workspace').value) $('ws-iframe').classList.remove('hidden');
      else $('ws-empty').classList.remove('hidden');
    }
  });

  // Teacher connection test
  $('btn-test-teacher').addEventListener('click', async () => {
    $('teacher-test-out').textContent = 'Testing live API connection...';
    const r = await fetch('/api/v1/teacher/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider: $('cfg-provider').value,
        model: $('cfg-model').value,
        fallback_model: $('cfg-fallback').value,
      }),
    });
    const d = await r.json();
    $('teacher-test-out').textContent = JSON.stringify(d, null, 2);
  });

  $('btn-save-teacher').addEventListener('click', async () => {
    const r = await fetch('/api/v1/teacher/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        provider: $('cfg-provider').value,
        model: $('cfg-model').value,
        fallback_model: $('cfg-fallback').value,
        daily_budget_usd: Number($('cfg-budget').value || 5.0),
      }),
    });
    const d = await r.json();
    $('teacher-test-out').textContent = JSON.stringify(d, null, 2);
  });

  if ($('btn-preview-hook')) {
    $('btn-preview-hook').addEventListener('click', async () => {
      const r = await fetch('/api/v1/observer/hooks/install', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target: 'claude_code', apply: false }),
      });
      const d = await r.json();
      $('observer-hook-out').textContent = JSON.stringify(d.snippet || d, null, 2);
    });
  }

  if ($('btn-install-hook')) {
    $('btn-install-hook').addEventListener('click', async () => {
      const r = await fetch('/api/v1/observer/hooks/install', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target: 'claude_code', apply: true }),
      });
      const d = await r.json();
      $('observer-hook-out').textContent = JSON.stringify(d, null, 2);
      refreshDoctor();
    });
  }

  if ($('btn-apply-adapter')) {
    $('btn-apply-adapter').addEventListener('click', async () => {
      const loraPath = $('sel-lora-adapter').value;
      const r = await fetch('/api/v1/models/adapter', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ lora_path: loraPath }),
      });
      const d = await r.json();
      $('adapter-status').textContent = d.ok
        ? `Saved to config.yaml: ${d.lora_path || 'Base Model (No LoRA)'} (applies on next server start)`
        : `Error: ${JSON.stringify(d)}`;
      refreshDoctor();
      refreshStatus();
    });
  }

  // Launch build job from Studio UI
  $('btn-launch-task').addEventListener('click', async () => {
    const prompt = $('prompt-input').value.trim();
    if (!prompt) {
      addLog('INPUT_REQUIRED', 'Enter a task prompt or choose a preset chip first.', 'err');
      return;
    }
    const mode = $('sel-mode').value;
    const engine = $('sel-engine').value;
    const domain = $('sel-domain').value;
    $('btn-launch-task').disabled = true;
    $('run-status-pill').textContent = 'RUNNING';
    $('run-status-pill').className = 'pill pill-accent';
    addLog('BUILD_START', `[${mode}/${engine}/${domain}] ${prompt.slice(0, 140)}`);

    try {
      const r = await fetch('/api/v1/tasks/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt, mode, engine, domain }),
      });
      const d = await r.json();
      addLog('BUILD_QUEUED', JSON.stringify(d), d.ok ? 'ok' : 'err');
    } catch (err) {
      addLog('BUILD_ERR', String(err), 'err');
    } finally {
      setTimeout(() => { $('btn-launch-task').disabled = false; }, 1200);
    }
  });

  // Subscribe to SSE telemetry stream
  const es = new EventSource('/api/events');
  es.onmessage = (ev) => {
    try {
      const d = JSON.parse(ev.data);
      if (d.type === 'heartbeat') return;
      const isOk = String(d.type).includes('done') || String(d.type).includes('pass');
      const isErr = String(d.type).includes('err') || String(d.type).includes('retry');
      addLog(`${d.type || 'EVENT'}${d.tool ? ' · ' + d.tool : ''}`, d.message || JSON.stringify(d), isOk ? 'ok' : (isErr ? 'err' : ''));
      if (d.type === 'orchestration_done' || d.type === 'task_done') {
        $('run-status-pill').textContent = 'DONE';
        $('run-status-pill').className = 'pill pill-ok';
        refreshWorkspaces();
        refreshStatus();
      }
    } catch (_) {}
  };

  // Boot
  refreshStatus();
  refreshWorkspaces();
  refreshMemory();
  refreshDoctor();
  refresh3dStats();
  setInterval(refreshStatus, 5000);
})();
