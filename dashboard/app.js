(() => {
  const streamEl = document.getElementById("event-stream");
  const skillsEl = document.getElementById("skills-list");
  const expEl = document.getElementById("exp-list");
  const actBadge = document.getElementById("act-badge");
  const modelBadge = document.getElementById("model-badge");
  const loraBadge = document.getElementById("lora-badge");
  const ramBadge = document.getElementById("ram-badge");
  const lockBadge = document.getElementById("lock-badge");
  const utcClock = document.getElementById("utc-clock");
  const iframeEl = document.getElementById("live-iframe");
  const shotEl = document.getElementById("live-shot");
  const emptyEl = document.getElementById("preview-empty");
  const previewMeta = document.getElementById("preview-meta");
  const countsMeta = document.getElementById("counts-meta");
  const passChart = document.getElementById("pass-chart");

  // Tabs
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-body").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    });
  });

  document.getElementById("idle-btn").addEventListener("click", async () => {
    const btn = document.getElementById("idle-btn");
    btn.disabled = true;
    btn.textContent = "Dreaming...";
    try {
      await fetch("/api/idle/run", { method: "POST" });
      await refreshAll();
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Dream Mode";
    }
  });

  function esc(s) {
    return String(s || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  }

  function appendEvent(ev) {
    if (ev.type === "heartbeat") {
      if (ev.memory) updateMemory(ev.memory);
      return;
    }
    const cls = ["ev"];
    const tag = (ev.tool || ev.channel || ev.type || "event").toUpperCase();
    if (ev.channel === "browser_vision" || ev.type === "vision") cls.push("ev-vision");
    else if (ev.type === "dream" || ev.type === "compiler" || ev.type === "security") cls.push("ev-dream");
    else if (ev.ok === true || ev.type === "pass" || ev.passed_gate === true) cls.push("ev-pass");
    else if (ev.ok === false || ev.type === "fail" || ev.passed_gate === false) cls.push("ev-fail");

    const msg = ev.message || ev.thought || ev.summary || JSON.stringify(ev.data || {});
    const div = document.createElement("div");
    div.className = cls.join(" ");
    div.innerHTML = `<div class="ev-head"><span class="ev-tag">${esc(tag)}</span><span>${esc(ev.ts || "")}</span></div><div class="ev-body">${esc(msg).slice(0, 260)}</div>`;
    streamEl.appendChild(div);
    while (streamEl.children.length > 80) streamEl.removeChild(streamEl.firstChild);
    streamEl.scrollTop = streamEl.scrollHeight;

    if (ev.act) actBadge.textContent = ev.act;
    if (ev.preview_url) showIframe(ev.preview_url);
    if (ev.screenshot_path || ev.latest_frame) refreshScreenshot();
  }

  function showIframe(url) {
    emptyEl.classList.add("hidden");
    shotEl.classList.add("hidden");
    iframeEl.classList.remove("hidden");
    if (iframeEl.src !== window.location.origin + url && iframeEl.src !== url) {
      iframeEl.src = url;
    }
    previewMeta.textContent = `LIVE WORKSPACE: ${url}`;
  }

  function refreshScreenshot() {
    emptyEl.classList.add("hidden");
    iframeEl.classList.add("hidden");
    shotEl.classList.remove("hidden");
    shotEl.src = `/api/preview/screenshot?t=${Date.now()}`;
    previewMeta.textContent = `VISION BUFFER FRAME @ ${new Date().toISOString().slice(11, 19)}Z`;
  }

  function updateMemory(m) {
    utcClock.textContent = m.utc || new Date().toISOString().slice(11, 19) + " UTC";
    const memLabel = m.vram_mb !== null && m.vram_mb !== undefined
      ? `VRAM: ${(m.vram_mb / 1024).toFixed(2)} GB | RAM: ${(m.app_ram_mb / 1024).toFixed(2)} GB`
      : `APP RAM: ${(m.app_ram_mb / 1024).toFixed(2)} GB / 12 GB`;
    ramBadge.textContent = memLabel;
    ramBadge.className = m.envelope_ok ? "pill pill-ok" : "pill pill-warn";
  }

  function renderChart(runs) {
    const cold = runs.find((r) => r.run_label.includes("cold"));
    const learned = [...runs].reverse().find((r) => r.run_label.includes("learned") || r.run_label.includes("rematch"));

    const cScore = cold ? Math.round(cold.avg_oracle_score * 100) : 0;
    const lScore = learned ? Math.round(learned.avg_oracle_score * 100) : 0;
    const cPass = cold && cold.trials_total ? Math.round((cold.trials_passed / cold.trials_total) * 100) : 0;
    const lPass = learned && learned.trials_total ? Math.round((learned.trials_passed / learned.trials_total) * 100) : 0;

    document.getElementById("kpi-cold").textContent = cold ? `${cold.trials_passed}/${cold.trials_total} (${cScore}%)` : "pending";
    document.getElementById("kpi-learned").textContent = learned ? `${learned.trials_passed}/${learned.trials_total} (${lScore}%)` : "pending";
    document.getElementById("kpi-retain").textContent = learned && learned.retention_pass_rate !== null
      ? `${Math.round(learned.retention_pass_rate * 100)}%` : "pending";
    const peak = Math.max(cold ? cold.peak_ram_mb : 0, learned ? learned.peak_ram_mb : 0);
    document.getElementById("kpi-ram").textContent = peak > 0 ? `${(peak / 1024).toFixed(2)} GB` : "--";

    const bars = [
      { label: "Cold Score", val: cScore, color: "#f87171", x: 24 },
      { label: "Cold Pass%", val: cPass, color: "#fb923c", x: 92 },
      { label: "Learn Score", val: lScore, color: "#38bdf8", x: 176 },
      { label: "Learn Pass%", val: lPass, color: "#34d399", x: 244 },
    ];
    let svg = `<line x1="12" y1="92" x2="310" y2="92" stroke="#334155" stroke-width="1"/>`;
    for (const b of bars) {
      const h = Math.max(3, Math.round((b.val / 100) * 72));
      const y = 92 - h;
      svg += `<rect x="${b.x}" y="${y}" width="44" height="${h}" rx="4" fill="${b.color}" opacity="0.9"/>`;
      svg += `<text x="${b.x + 22}" y="${y - 4}" text-anchor="middle" fill="#f8fafc" font-size="10" font-family="monospace">${b.val}%</text>`;
      svg += `<text x="${b.x + 22}" y="106" text-anchor="middle" fill="#94a3b8" font-size="9" font-family="monospace">${b.label}</text>`;
    }
    passChart.innerHTML = svg;
  }

  async function refreshAll() {
    try {
      const [st, sk, ex, bm] = await Promise.all([
        fetch("/api/status").then((r) => r.json()),
        fetch("/api/skills").then((r) => r.json()),
        fetch("/api/experiences").then((r) => r.json()),
        fetch("/api/benchmarks").then((r) => r.json()),
      ]);
      actBadge.textContent = st.act || "READY";
      modelBadge.textContent = `${st.model}${st.vision_enabled ? " + mmproj" : ""}`;
      loraBadge.textContent = `LoRA: ${st.lora}`;
      updateMemory(st.memory);
      lockBadge.textContent = st.lock.intact
        ? `SHA-256 LOCK: INTACT (${st.lock.files_verified})`
        : "SHA-256 LOCK: TAMPERED!";
      lockBadge.className = st.lock.intact ? "pill pill-ok" : "pill pill-warn";

      document.getElementById("cnt-skills").textContent = sk.skills.length;
      document.getElementById("cnt-exp").textContent = ex.experiences.length;
      countsMeta.textContent = `tasks: ${st.counts.tasks} · traces: ${st.counts.training_traces} · queue: ${st.counts.queue_pending}`;

      if (st.preview_url) showIframe(st.preview_url);
      else if (st.has_screenshot) refreshScreenshot();

      skillsEl.innerHTML = sk.skills.length
        ? sk.skills.map((s) => `<div class="card"><div class="card-top"><span class="card-name">${esc(s.skill_id)} (v${s.active_version})</span><span class="card-score">${esc(s.status)} · nv=${Number(s.net_value_score).toFixed(2)}</span></div><div class="card-desc">${esc(s.trigger_summary)}</div></div>`).join("")
        : `<div class="card"><div class="card-desc">No compiled skills yet. Run Shadow Tasks A/B/C + Dream Mode.</div></div>`;

      expEl.innerHTML = ex.experiences.length
        ? ex.experiences.map((e) => `<div class="card"><div class="card-top"><span class="card-name">[${esc(e.category)}] ${esc(e.trigger_context)}</span><span class="card-score">nv=${Number(e.net_value_score).toFixed(2)}</span></div><div class="card-desc">${esc(e.action_rule)}</div></div>`).join("")
        : `<div class="card"><div class="card-desc">No tactical experiences recorded yet.</div></div>`;

      renderChart(bm.runs || []);
    } catch (err) {
      console.error(err);
    }
  }

  // Subscribe to SSE
  const es = new EventSource("/api/events");
  es.onmessage = (msg) => {
    try {
      const ev = JSON.parse(msg.data);
      appendEvent(ev);
      if (["task_end", "dream", "compiler", "benchmark"].includes(ev.type)) refreshAll();
    } catch (e) {}
  };

  refreshAll();
  setInterval(refreshAll, 4000);
})();
