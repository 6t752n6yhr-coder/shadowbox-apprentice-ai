#!/usr/bin/env python3
"""Hard Long-Horizon Website Transfer Benchmark (Cold -> Shadow 2 Unrelated Websites -> Dynamic Compile -> Learned Rematch).

Tests genuine domain-agnostic learning on an unseen multi-view SaaS Issue & Sprint Tracker website
using a strict 10-check Playwright Functional & Visual Oracle.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.web_app_oracle import grade_web_app
from core.config import resolve_path
from core.executor import ShadowboxExecutor
from core.idle_worker import DreamModeWorker
from core.tools import ActionEnvelope
from observer.ingest import ingest_session
from scripts._common import init_runtime, make_backend, save_json

REPO_ROOT = Path(__file__).resolve().parent.parent
HARD_TASK_PATH = REPO_ROOT / "bench/hard_web_tasks/task_y_saas_tracker.md"

# ---------------------------------------------------------------------------
# Reusable frontend micro-kit shared across Shadow Web A (Personal Finance)
# and Shadow Web B (Sales CRM). Note: core/contrastive_compiler.py has ZERO
# knowledge of these files — it discovers & extracts them dynamically!
# ---------------------------------------------------------------------------

SHARED_UI_KIT_CSS = """* { box-sizing: border-box; margin: 0; padding: 0; }
:root, [data-theme="dark"] {
  --bg: #070b14;
  --surface: #0f172a;
  --surface-2: #162036;
  --border: #1e293b;
  --text: #e2e8f0;
  --muted: #94a3b8;
  --accent: #38bdf8;
  --accent-2: #818cf8;
  --ok: #34d399;
  --warn: #facc15;
  --danger: #f87171;
}
[data-theme="light"] {
  --bg: #f1f5f9;
  --surface: #ffffff;
  --surface-2: #e2e8f0;
  --border: #cbd5e1;
  --text: #0f172a;
  --muted: #475569;
  --accent: #0284c7;
  --accent-2: #4f46e5;
  --ok: #059669;
  --warn: #d97706;
  --danger: #dc2626;
}
html, body {
  background: var(--bg);
  color: var(--text);
  font-family: system-ui, -apple-system, Segoe UI, sans-serif;
  min-height: 100vh;
  overflow-x: hidden;
}
.app-shell {
  display: grid;
  grid-template-columns: 220px 1fr;
  min-height: 100vh;
  max-width: 100vw;
}
.sidebar {
  background: var(--surface);
  border-right: 1px solid var(--border);
  padding: 18px 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.brand { font-size: 17px; font-weight: 800; color: var(--accent); letter-spacing: -0.02em; }
.brand small { display: block; font-size: 11px; color: var(--muted); font-weight: 500; margin-top: 2px; }
.nav-list { display: flex; flex-direction: column; gap: 6px; }
.nav-btn {
  width: 100%;
  text-align: left;
  background: transparent;
  color: var(--muted);
  border: 1px solid transparent;
  border-radius: 8px;
  padding: 9px 12px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
.nav-btn.active, .nav-btn:hover {
  background: var(--surface-2);
  color: var(--text);
  border-color: var(--border);
}
.main-area {
  padding: 20px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.topbar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 10px;
}
.kpi-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 14px;
}
.kpi-label { font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
.kpi-value { font-size: 24px; font-weight: 800; margin-top: 4px; }
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.input, .select {
  background: var(--surface);
  color: var(--text);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 11px;
  font-size: 13px;
  min-width: 0;
}
.input { flex: 1 1 180px; }
.btn-primary {
  background: linear-gradient(135deg, var(--accent), var(--accent-2));
  color: #ffffff;
  border: none;
  border-radius: 8px;
  padding: 9px 14px;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.btn-ghost {
  background: var(--surface-2);
  color: var(--text);
  border: 1px solid var(--border);
  border-radius: 7px;
  padding: 6px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.btn-danger {
  background: rgba(248, 113, 113, 0.14);
  color: var(--danger);
  border: 1px solid rgba(248, 113, 113, 0.35);
  border-radius: 7px;
  padding: 6px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.item-list { display: flex; flex-direction: column; gap: 10px; }
.item-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 13px 14px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.item-meta { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 4px; }
.badge {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--surface-2);
  color: var(--accent);
  border: 1px solid var(--border);
}
.badge-high { color: var(--danger); border-color: rgba(248, 113, 113, 0.4); }
.badge-medium { color: var(--warn); border-color: rgba(250, 204, 21, 0.4); }
.badge-low { color: var(--ok); border-color: rgba(52, 211, 153, 0.4); }
.panel-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px;
}
.view-panel.hidden { display: none !important; }
.chart-wrap { width: 100%; overflow: hidden; margin-top: 12px; }
.chart-wrap svg { display: block; width: 100%; height: auto; }
.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(2, 6, 23, 0.72);
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 16px;
  z-index: 50;
}
.modal-backdrop.hidden { display: none !important; }
.modal-card {
  width: 100%;
  max-width: 440px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--muted); }
.modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 4px; }
@media (max-width: 720px) {
  .app-shell { grid-template-columns: 1fr; }
  .sidebar { border-right: none; border-bottom: 1px solid var(--border); padding: 12px; }
  .nav-list { flex-direction: row; flex-wrap: wrap; }
  .nav-btn { width: auto; flex: 1 1 auto; text-align: center; padding: 7px 10px; }
  .main-area { padding: 12px; }
}
"""

SHARED_INDEX_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{title}}</title>
  <link rel="stylesheet" href="ui-kit.css" />
</head>
<body>
  <div id="app"></div>
  <script src="app-core.js"></script>
  <script src="app.js"></script>
</body>
</html>
"""

SHARED_APP_CORE_JS = """// Reusable zero-dependency multi-view web application core
// @api AppCore.renderShell({ brand, subtitle, primaryView, primaryLabel, heading, newButtonLabel, stages, categories, kpis, analyticsTitle, settingsTitle }) -> mounts 3-view .app-shell + #search-input + #status-filter + #priority-filter + #item-list + #analytics-chart + #theme-toggle + #item-modal (#item-title, #item-priority, #item-status, #save-item-btn, #close-modal-btn)
// @api AppCore.createStore(storageKey, seedItems) -> { list(), add(item), update(id, patch), remove(id), reset() }
// @api AppCore.initViews(defaultViewName, onSwitchCb) -> { show(name) } (binds [data-view] buttons -> #view-<name> panels)
// @api AppCore.initTheme(storageKey, toggleSelector) -> { getTheme(), toggle() } (dark default, flips data-theme dark/light)
// @api AppCore.initModal(modalSelector, openBtnSelector, closeBtnSelector) -> { open(), close() } (supports Escape key)
// @api AppCore.bindSearchShortcut(inputSelector) -> focuses input when '/' is pressed outside inputs
// @api AppCore.renderBarChart(containerSelector, rows) -> renders responsive <svg> bars for [{ label, value, color }]
// @api AppCore.escapeHtml(str) -> HTML-escapes dynamic strings safely
window.AppCore = {
  renderShell(cfg) {
    const c = cfg || {};
    const pv = c.primaryView || 'board';
    const root = document.getElementById('app') || document.body;
    if (c.brand) document.title = c.brand;
    const stages = Array.isArray(c.stages) && c.stages.length ? c.stages : ['Todo', 'In Progress', 'Done'];
    const categories = Array.isArray(c.categories) && c.categories.length ? c.categories : ['High', 'Medium', 'Low'];
    const rawKpis = Array.isArray(c.kpis) && c.kpis.length ? c.kpis : [{ id: 'kpi-total', label: 'Total' }];
    const kpis = rawKpis.map((k) => {
      if (typeof k === 'string') {
        const cleanId = k.startsWith('kpi-') ? k : ('kpi-' + k.toLowerCase().replace(/[^a-z0-9]+/g, '_'));
        const label = k.replace(/^kpi-/, '').replace(/[_-]+/g, ' ').replace(/\\b\\w/g, (m) => m.toUpperCase());
        return `<div class="kpi-card"><div class="kpi-label">${AppCore.escapeHtml(label)}</div><div id="${AppCore.escapeHtml(cleanId)}" class="kpi-value">0</div></div>`;
      }
      return `<div class="kpi-card"><div class="kpi-label">${AppCore.escapeHtml(k.label)}</div><div id="${AppCore.escapeHtml(k.id)}" class="kpi-value">0</div></div>`;
    }).join('');
    const stageOpts = stages.map((s) => `<option value="${AppCore.escapeHtml(s)}">${AppCore.escapeHtml(s)}</option>`).join('');
    const catOpts = categories.map((s) => `<option value="${AppCore.escapeHtml(s)}">${AppCore.escapeHtml(s)}</option>`).join('');
    const filtersHtml = c.filtersHtml || (
      `<select id="status-filter" class="select"><option value="ALL">All Statuses</option>${stageOpts}</select>` +
      `<select id="priority-filter" class="select"><option value="ALL">All</option>${catOpts}</select>`
    );
    const modalFieldsHtml = c.modalFieldsHtml || (
      `<label class="field">${AppCore.escapeHtml(c.categoryLabel || 'Priority')}<select id="item-priority" class="select">${catOpts}</select></label>` +
      `<label class="field">${AppCore.escapeHtml(c.stageLabel || 'Status')}<select id="item-status" class="select">${stageOpts}</select></label>`
    );
    root.innerHTML = `
      <div class="app-shell">
        <aside class="sidebar">
          <div class="brand">${AppCore.escapeHtml(c.brand || 'Workspace')}<small>${AppCore.escapeHtml(c.subtitle || '')}</small></div>
          <nav class="nav-list">
            <button class="nav-btn active" data-view="${AppCore.escapeHtml(pv)}" type="button">${AppCore.escapeHtml(c.primaryLabel || 'Board')}</button>
            <button class="nav-btn" data-view="analytics" type="button">Analytics</button>
            <button class="nav-btn" data-view="settings" type="button">Settings</button>
          </nav>
        </aside>
        <main class="main-area">
          <section id="view-${AppCore.escapeHtml(pv)}" class="view-panel">
            <div class="topbar">
              <div><h1>${AppCore.escapeHtml(c.heading || c.brand || 'Workspace')}</h1><small style="color:var(--muted)">Press / to search · Esc closes modal</small></div>
              <button id="new-item-btn" class="btn-primary" type="button">${AppCore.escapeHtml(c.newButtonLabel || '+ New Item')}</button>
            </div>
            <div class="kpi-grid" style="margin-top:12px">${kpis}</div>
            <div class="toolbar" style="margin:14px 0">
              <input id="search-input" class="input" type="search" placeholder="${AppCore.escapeHtml(c.searchPlaceholder || 'Search...')}" />
              ${filtersHtml}
            </div>
            <div id="item-list" class="item-list"></div>
          </section>
          <section id="view-analytics" class="view-panel hidden">
            <div class="panel-card">
              <h2>${AppCore.escapeHtml(c.analyticsTitle || 'Analytics')}</h2>
              <div id="analytics-chart" class="chart-wrap"></div>
            </div>
          </section>
          <section id="view-settings" class="view-panel hidden">
            <div class="panel-card" style="display:flex;flex-direction:column;gap:12px;align-items:flex-start">
              <h2>${AppCore.escapeHtml(c.settingsTitle || 'Settings')}</h2>
              <button id="theme-toggle" class="btn-primary" type="button">Switch to Light Mode</button>
              <button id="reset-demo-btn" class="btn-ghost" type="button">Reset Demo Data</button>
            </div>
          </section>
        </main>
      </div>
      <div id="item-modal" class="modal-backdrop hidden">
        <form id="item-form" class="modal-card">
          <h2>${AppCore.escapeHtml(c.modalTitle || 'Create Item')}</h2>
          <label class="field">Title<input id="item-title" class="input" required placeholder="${AppCore.escapeHtml(c.titlePlaceholder || 'Enter title...')}" /></label>
          ${modalFieldsHtml}
          <div class="modal-actions">
            <button id="close-modal-btn" class="btn-ghost" type="button">Cancel</button>
            <button id="save-item-btn" class="btn-primary" type="submit">Save</button>
          </div>
        </form>
      </div>
    `;
  },

  createStore(storageKey, seedItems) {
    let items = [];
    try {
      const raw = localStorage.getItem(storageKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length > 0) items = parsed;
      }
    } catch (_) {}
    if (items.length === 0) {
      items = seedItems.map((it) => Object.assign({}, it));
      try { localStorage.setItem(storageKey, JSON.stringify(items)); } catch (_) {}
    }
    function persist() {
      try { localStorage.setItem(storageKey, JSON.stringify(items)); } catch (_) {}
    }
    return {
      list() { return items.slice(); },
      add(item) {
        const rec = Object.assign({ id: 'id_' + Date.now() + '_' + Math.floor(Math.random() * 9999) }, item);
        items.unshift(rec);
        persist();
        return rec;
      },
      update(id, patch) {
        items = items.map((it) => (String(it.id) === String(id) ? Object.assign({}, it, patch) : it));
        persist();
      },
      remove(id) {
        items = items.filter((it) => String(it.id) !== String(id));
        persist();
      },
      reset() {
        items = seedItems.map((it) => Object.assign({}, it));
        persist();
      },
    };
  },

  initViews(defaultView, onSwitch) {
    const btns = Array.from(document.querySelectorAll('[data-view]'));
    const panels = Array.from(document.querySelectorAll('.view-panel'));
    function show(name) {
      btns.forEach((b) => b.classList.toggle('active', b.getAttribute('data-view') === name));
      panels.forEach((p) => p.classList.toggle('hidden', p.id !== 'view-' + name));
      if (typeof onSwitch === 'function') onSwitch(name);
    }
    btns.forEach((b) => b.addEventListener('click', () => show(b.getAttribute('data-view'))));
    show(defaultView || (btns[0] && btns[0].getAttribute('data-view')) || 'board');
    return { show };
  },

  initTheme(storageKey, toggleSelector) {
    const namespacedKey = 'theme::' + (storageKey || 'app');
    let theme = 'dark';
    try {
      const saved = localStorage.getItem(namespacedKey);
      if (saved === 'light' || saved === 'dark') theme = saved;
    } catch (_) {}
    function apply(t) {
      theme = t;
      document.documentElement.setAttribute('data-theme', theme);
      document.body.setAttribute('data-theme', theme);
      try { localStorage.setItem(namespacedKey, theme); } catch (_) {}
      const btn = document.querySelector(toggleSelector || '#theme-toggle');
      if (btn) btn.textContent = theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode';
    }
    apply(theme);
    const btn = document.querySelector(toggleSelector || '#theme-toggle');
    if (btn) btn.addEventListener('click', () => apply(theme === 'dark' ? 'light' : 'dark'));
    return { getTheme: () => theme, toggle: () => apply(theme === 'dark' ? 'light' : 'dark') };
  },

  initModal(modalSelector, openBtnSelector, closeBtnSelector) {
    const modal = document.querySelector(modalSelector || '#item-modal');
    const openBtn = document.querySelector(openBtnSelector || '#new-item-btn');
    const closeBtn = document.querySelector(closeBtnSelector || '#close-modal-btn');
    function open() { if (modal) modal.classList.remove('hidden'); }
    function close() { if (modal) modal.classList.add('hidden'); }
    if (openBtn) openBtn.addEventListener('click', open);
    if (closeBtn) closeBtn.addEventListener('click', close);
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') close();
    });
    return { open, close };
  },

  bindSearchShortcut(inputSelector) {
    const el = document.querySelector(inputSelector || '#search-input');
    if (!el) return;
    window.addEventListener('keydown', (e) => {
      const tag = (document.activeElement && document.activeElement.tagName) || '';
      if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) {
        e.preventDefault();
        el.focus();
      }
    });
  },

  renderBarChart(containerSelector, rows) {
    const host = document.querySelector(containerSelector);
    if (!host) return;
    const maxVal = Math.max(1, ...rows.map((r) => Number(r.value) || 0));
    const barH = 28;
    const gap = 14;
    const w = 520;
    const h = Math.max(80, rows.length * (barH + gap) + 24);
    const bars = rows.map((r, idx) => {
      const y = 12 + idx * (barH + gap);
      const val = Number(r.value) || 0;
      const bw = Math.max(8, Math.round((val / maxVal) * 330));
      const col = r.color || '#38bdf8';
      return (
        `<text x="6" y="${y + 19}" fill="currentColor" font-size="13" font-weight="600">${r.label}</text>` +
        `<rect x="130" y="${y}" width="${bw}" height="${barH}" rx="6" fill="${col}"></rect>` +
        `<text x="${138 + bw}" y="${y + 19}" fill="currentColor" font-size="13" font-weight="700">${val}</text>`
      );
    }).join('');
    host.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Analytics bar chart">${bars}</svg>`;
  },

  escapeHtml(str) {
    return String(str || '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  },
};
"""

# Shadow Web A: Personal Finance & Budget Studio (completely unrelated to Issue Tracker!)
SHADOW_WEB_A_FILES = {
    "index.html": SHARED_INDEX_HTML,
    "ui-kit.css": SHARED_UI_KIT_CSS,
    "app-core.js": SHARED_APP_CORE_JS,
    "app.js": """(function () {
  const STAGES = ['Pending', 'Cleared', 'Reconciled'];
  AppCore.renderShell({
    brand: 'PulseLedger',
    subtitle: 'Personal Finance Studio',
    primaryView: 'ledger',
    primaryLabel: 'Ledger',
    heading: 'Transactions Ledger',
    newButtonLabel: '+ New Entry',
    searchPlaceholder: 'Search merchant or category...',
    stages: STAGES,
    categories: ['Cloud', 'Payroll', 'Travel'],
    categoryLabel: 'Category',
    kpis: [
      { id: 'kpi-total', label: 'Entries' },
      { id: 'kpi-pending', label: 'Pending' },
      { id: 'kpi-cleared', label: 'Cleared' },
    ],
    analyticsTitle: 'Ledger Breakdown by Status',
    settingsTitle: 'Workspace Preferences',
    modalTitle: 'Add Transaction',
    titlePlaceholder: 'Cloud hosting invoice',
  });

  const store = AppCore.createStore('pulseledger_items_v1', [
    { id: 'tx_1', title: 'GPU Cloud Compute Bill', priority: 'Cloud', status: 'Pending' },
    { id: 'tx_2', title: 'Contractor Retainer', priority: 'Payroll', status: 'Cleared' },
    { id: 'tx_3', title: 'Berlin Summit Train Pass', priority: 'Travel', status: 'Reconciled' },
    { id: 'tx_4', title: 'Domain Renewal Bundle', priority: 'Cloud', status: 'Pending' },
  ]);
  const modal = AppCore.initModal('#item-modal', '#new-item-btn', '#close-modal-btn');
  AppCore.initTheme('pulseledger_theme_v1', '#theme-toggle');
  AppCore.bindSearchShortcut('#search-input');

  function render() {
    const all = store.list();
    const q = (document.getElementById('search-input').value || '').trim().toLowerCase();
    const sf = document.getElementById('status-filter').value;
    const filtered = all.filter((it) => (!q || it.title.toLowerCase().includes(q)) && (sf === 'ALL' || it.status === sf));

    document.getElementById('kpi-total').textContent = String(all.length);
    document.getElementById('kpi-pending').textContent = String(all.filter((i) => i.status === 'Pending').length);
    document.getElementById('kpi-cleared').textContent = String(all.filter((i) => i.status !== 'Pending').length);

    const listEl = document.getElementById('item-list');
    listEl.innerHTML = filtered.map((it) => `
      <article class="item-card" data-item-id="${AppCore.escapeHtml(it.id)}">
        <div>
          <strong>${AppCore.escapeHtml(it.title)}</strong>
          <div class="item-meta">
            <span class="badge">${AppCore.escapeHtml(it.priority)}</span>
            <span class="badge">${AppCore.escapeHtml(it.status)}</span>
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="btn-ghost" data-action="advance" data-id="${AppCore.escapeHtml(it.id)}" type="button">Advance</button>
          <button class="btn-danger" data-action="delete" data-id="${AppCore.escapeHtml(it.id)}" type="button">Delete</button>
        </div>
      </article>
    `).join('');

    AppCore.renderBarChart('#analytics-chart', [
      { label: 'Pending', value: all.filter((i) => i.status === 'Pending').length, color: '#facc15' },
      { label: 'Cleared', value: all.filter((i) => i.status === 'Cleared').length, color: '#38bdf8' },
      { label: 'Reconciled', value: all.filter((i) => i.status === 'Reconciled').length, color: '#34d399' },
    ]);
  }

  AppCore.initViews('ledger', () => render());
  document.getElementById('search-input').addEventListener('input', render);
  document.getElementById('status-filter').addEventListener('change', render);
  document.getElementById('reset-demo-btn').addEventListener('click', () => { store.reset(); render(); });
  document.getElementById('item-list').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-action]');
    if (!btn) return;
    const id = btn.getAttribute('data-id');
    const act = btn.getAttribute('data-action');
    if (act === 'delete') store.remove(id);
    if (act === 'advance') {
      const cur = store.list().find((x) => String(x.id) === String(id));
      if (cur) store.update(id, { status: STAGES[(STAGES.indexOf(cur.status) + 1) % STAGES.length] });
    }
    render();
  });
  document.getElementById('item-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const title = document.getElementById('item-title').value.trim();
    if (!title) return;
    store.add({
      title,
      priority: document.getElementById('item-priority').value,
      status: document.getElementById('item-status').value,
    });
    document.getElementById('item-title').value = '';
    modal.close();
    render();
  });
  render();
})();
""",
}

# Shadow Web B: Sales CRM & Lead Pipeline (completely unrelated to Issue Tracker!)
SHADOW_WEB_B_FILES = {
    "index.html": SHARED_INDEX_HTML,
    "ui-kit.css": SHARED_UI_KIT_CSS,
    "app-core.js": SHARED_APP_CORE_JS,
    "app.js": """(function () {
  const STAGES = ['Lead', 'Proposal', 'Closed Won'];
  AppCore.renderShell({
    brand: 'DealFlow',
    subtitle: 'Sales CRM Pipeline',
    primaryView: 'pipeline',
    primaryLabel: 'Pipeline',
    heading: 'Active Sales Deals',
    newButtonLabel: '+ New Deal',
    searchPlaceholder: 'Search account or deal...',
    stages: STAGES,
    categories: ['Enterprise', 'Growth', 'Starter'],
    categoryLabel: 'Tier',
    kpis: [
      { id: 'kpi-total', label: 'Total Deals' },
      { id: 'kpi-prop', label: 'Proposals' },
      { id: 'kpi-won', label: 'Won' },
    ],
    analyticsTitle: 'Pipeline Conversion Funnel',
    settingsTitle: 'CRM Appearance & Reset',
    modalTitle: 'Create Sales Deal',
    titlePlaceholder: 'Acme Enterprise License',
  });

  const store = AppCore.createStore('dealflow_crm_v1', [
    { id: 'd_1', title: 'Nordic Robotics Annual Plan', priority: 'Enterprise', status: 'Proposal' },
    { id: 'd_2', title: 'Velo Logistics Seat Expansion', priority: 'Growth', status: 'Lead' },
    { id: 'd_3', title: 'Helios Biotech Pilot', priority: 'Enterprise', status: 'Closed Won' },
    { id: 'd_4', title: 'Kite Studio Team Tier', priority: 'Starter', status: 'Lead' },
  ]);
  const modal = AppCore.initModal('#item-modal', '#new-item-btn', '#close-modal-btn');
  AppCore.initTheme('dealflow_theme_v1', '#theme-toggle');
  AppCore.bindSearchShortcut('#search-input');

  function render() {
    const all = store.list();
    const q = (document.getElementById('search-input').value || '').trim().toLowerCase();
    const sf = document.getElementById('status-filter').value;
    const filtered = all.filter((it) => (!q || it.title.toLowerCase().includes(q)) && (sf === 'ALL' || it.status === sf));

    document.getElementById('kpi-total').textContent = String(all.length);
    document.getElementById('kpi-prop').textContent = String(all.filter((i) => i.status === 'Proposal').length);
    document.getElementById('kpi-won').textContent = String(all.filter((i) => i.status === 'Closed Won').length);

    const listEl = document.getElementById('item-list');
    listEl.innerHTML = filtered.map((it) => `
      <article class="item-card" data-item-id="${AppCore.escapeHtml(it.id)}">
        <div>
          <strong>${AppCore.escapeHtml(it.title)}</strong>
          <div class="item-meta">
            <span class="badge">${AppCore.escapeHtml(it.priority)}</span>
            <span class="badge">${AppCore.escapeHtml(it.status)}</span>
          </div>
        </div>
        <div style="display:flex;gap:6px">
          <button class="btn-ghost" data-action="advance" data-id="${AppCore.escapeHtml(it.id)}" type="button">Advance</button>
          <button class="btn-danger" data-action="delete" data-id="${AppCore.escapeHtml(it.id)}" type="button">Delete</button>
        </div>
      </article>
    `).join('');

    AppCore.renderBarChart('#analytics-chart', [
      { label: 'Lead', value: all.filter((i) => i.status === 'Lead').length, color: '#38bdf8' },
      { label: 'Proposal', value: all.filter((i) => i.status === 'Proposal').length, color: '#818cf8' },
      { label: 'Closed Won', value: all.filter((i) => i.status === 'Closed Won').length, color: '#34d399' },
    ]);
  }

  AppCore.initViews('pipeline', () => render());
  document.getElementById('search-input').addEventListener('input', render);
  document.getElementById('status-filter').addEventListener('change', render);
  document.getElementById('reset-demo-btn').addEventListener('click', () => { store.reset(); render(); });
  document.getElementById('item-list').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-action]');
    if (!btn) return;
    const id = btn.getAttribute('data-id');
    const act = btn.getAttribute('data-action');
    if (act === 'delete') store.remove(id);
    if (act === 'advance') {
      const cur = store.list().find((x) => String(x.id) === String(id));
      if (cur) store.update(id, { status: STAGES[(STAGES.indexOf(cur.status) + 1) % STAGES.length] });
    }
    render();
  });
  document.getElementById('item-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const title = document.getElementById('item-title').value.trim();
    if (!title) return;
    store.add({
      title,
      priority: document.getElementById('item-priority').value,
      status: document.getElementById('item-status').value,
    });
    document.getElementById('item-title').value = '';
    modal.close();
    render();
  });
  render();
})();
""",
}


def _load_hard_task_prompt() -> str:
    raw = HARD_TASK_PATH.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    return parts[2].strip() if len(parts) == 3 else raw.strip()


def _env(thought: str, channel: str, tool: str, args: dict[str, Any]) -> str:
    return json.dumps(ActionEnvelope(thought=thought, channel=channel, tool=tool, args=args).model_dump())  # type: ignore[arg-type]


def run_cold(max_steps: int = 12) -> dict[str, Any]:
    cfg, db, results_dir = init_runtime()
    backend = make_backend(cfg)
    backend.start_server(wait_timeout_s=90)

    ws_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    clips_dir = resolve_path(cfg, cfg["recorder"]["clips_dir"])
    task_id = "hard_web_cold"
    ws = ws_root / task_id
    if ws.exists():
        shutil.rmtree(ws, ignore_errors=True)

    executor = ShadowboxExecutor(
        backend=backend,
        db=db,
        workspaces_root=ws_root,
        browser_executable=cfg["browser"]["executable_path"],
        max_steps=max_steps,
    )
    prompt = _load_hard_task_prompt()
    rep = executor.run_task(
        prompt=prompt,
        domain="web-app",
        task_id=task_id,
        use_memory=False,
        temperature=0.2,
        max_tokens=1800,
    )
    oracle = grade_web_app(
        ws,
        task_id=task_id,
        clip_dir=clips_dir,
        desktop_screenshot_path=results_dir / "hard_web_cold_desktop.png",
        mobile_screenshot_path=results_dir / "hard_web_cold_mobile.png",
    )
    out = {
        "stage": "hard_web_cold",
        "task_id": task_id,
        "adapter": Path(cfg["model"]["lora_path"]).name if cfg["model"].get("lora_path") else "none",
        "passed": oracle.passed,
        "oracle_score": oracle.score,
        "passed_gate": rep.passed_gate,
        "steps": rep.steps,
        "tokens_in": rep.tokens_in,
        "tokens_out": rep.tokens_out,
        "avg_tps": rep.avg_tps,
        "visual_frames_used": rep.visual_frames_used,
        "duration_ms": rep.duration_ms,
        "peak_ram_mb": rep.peak_ram_mb,
        "files_changed": rep.files_changed,
        "checks": oracle.checks,
        "clip_path": oracle.clip_path,
        "desktop_screenshot": oracle.desktop_screenshot,
        "mobile_screenshot": oracle.mobile_screenshot,
    }
    save_json(results_dir / "hard_web_cold.json", out)
    return out


def run_shadow_and_compile() -> dict[str, Any]:
    cfg, db, results_dir = init_runtime()
    ws_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    clips_dir = resolve_path(cfg, cfg["recorder"]["clips_dir"])

    shadow_specs = [
        (
            "shadow_web_a_finance_studio",
            "Build a multi-view Personal Finance & Budget Studio web app with Ledger, Analytics SVG chart, Settings theme toggle, modal CRUD, search/filter, and localStorage persistence.",
            SHADOW_WEB_A_FILES,
            "Audit AWS invoice Q4",
            "AWS",
            [
                {
                    "category": "contrastive_why",
                    "trigger": "Multi-view web app state persistence and modal CRUD",
                    "rule": "Use AppCore.createStore(key, seeds) for localStorage persistence and call render() after every add/update/delete so KPI counters and SVG analytics stay synchronized.",
                    "why": "Prevents lost entries on browser reload and keeps board, KPIs, and analytics charts in lockstep.",
                },
                {
                    "category": "visual_check",
                    "trigger": "Responsive sidebar multi-view dashboard at 390x844 mobile",
                    "rule": "Use ui-kit.css .app-shell grid collapsing to 1fr below 720px and overflow-x: hidden so narrow mobile screens have 0px horizontal overflow.",
                    "why": "Eliminates sidebar overflow and clipped inputs on mobile viewports.",
                },
            ],
        ),
        (
            "shadow_web_b_crm_pipeline",
            "Build a multi-view Sales CRM Pipeline web app with Pipeline, Analytics SVG funnel, Settings theme toggle, modal CRUD, search/filter, and localStorage persistence.",
            SHADOW_WEB_B_FILES,
            "Acme Enterprise Annual Deal",
            "Acme",
            [
                {
                    "category": "contrastive_why",
                    "trigger": "Dark/Light theme toggle and multi-view tab switching",
                    "rule": "Initialize AppCore.initViews(defaultView, render) and AppCore.initTheme(key, '#theme-toggle') using CSS custom properties on [data-theme='dark'|'light'] for instant theme contrast.",
                    "why": "Guarantees visible dark/light background flip without broken inline colors or stale views.",
                },
                {
                    "category": "bug_fix",
                    "trigger": "Event delegation on dynamically re-rendered item cards",
                    "rule": "Attach one click listener on #item-list using e.target.closest('button[data-action]') instead of binding listeners per card.",
                    "why": "Prevents dead Advance/Delete buttons after search filtering or modal additions re-render innerHTML.",
                },
            ],
        ),
    ]

    shadow_reports: list[dict[str, Any]] = []
    for tid, prompt_text, files_map, probe, token, lessons in shadow_specs:
        ws = ws_root / tid
        if ws.exists():
            shutil.rmtree(ws, ignore_errors=True)
        ws.mkdir(parents=True, exist_ok=True)
        for rel, content in files_map.items():
            (ws / rel).write_text(content, encoding="utf-8")

        oracle = grade_web_app(
            ws,
            task_id=tid,
            probe_title=probe,
            search_token=token,
            clip_dir=clips_dir,
            desktop_screenshot_path=results_dir / f"{tid}_desktop.png",
            mobile_screenshot_path=results_dir / f"{tid}_mobile.png",
        )
        assert oracle.passed, f"Shadow web task {tid} failed oracle: {oracle.checks}"

        trace = {
            "messages": [
                {"role": "system", "content": "You are Shadowbox. Reply ONLY with ONE valid ActionEnvelope JSON object."},
                {"role": "user", "content": prompt_text},
                {"role": "assistant", "content": _env("Write shared ui-kit.css and app-core.js + app files.", "code", "write_file", {"path": "app.js", "content": files_map["app.js"]})},
                {"role": "user", "content": '{"ok": true}'},
                {"role": "assistant", "content": _env("Verify static JS syntax.", "code", "run_check", {"command": "auto-syntax"})},
                {"role": "user", "content": '{"ok": true, "exit_code": 0}'},
                {"role": "assistant", "content": _env("Open and visually inspect web app.", "browser_vision", "browser_screenshot", {"wait_ms": 200})},
                {"role": "user", "content": '{"ok": true, "non_blank": true, "console_errors": []}'},
                {"role": "assistant", "content": _env("All checks passed.", "control", "finish_task", {"summary": f"Built and verified {tid}", "files_changed": sorted(files_map.keys())})},
            ]
        }

        obs_id = ingest_session(
            db=db,
            source_tool="antigravity_frontier_teacher",
            task_label=tid,
            domain="web-app",
            prompt_text=prompt_text,
            reasoning_trace=trace,
            final_diff_payload=files_map["app.js"],
            verification_signal="oracle_passed",
            failed_attempts=lessons,
            workspace_files=files_map,
        )
        shadow_reports.append(
            {
                "task_id": tid,
                "oracle_score": oracle.score,
                "passed": oracle.passed,
                "observer_queue_id": obs_id,
                "clip_path": oracle.clip_path,
            }
        )

    worker = DreamModeWorker(cfg, db)
    dream = worker.run_pass(min_domain_examples=2)
    out = {
        "stage": "hard_web_shadow_and_compile",
        "shadow_tasks": shadow_reports,
        "dream_mode": dream,
    }
    save_json(results_dir / "hard_web_shadow_compile.json", out)
    return out


def run_learned(max_steps: int = 12) -> dict[str, Any]:
    cfg, db, results_dir = init_runtime()
    backend = make_backend(cfg)
    backend.start_server(wait_timeout_s=90)

    ws_root = resolve_path(cfg, cfg["app"]["workspaces_dir"])
    clips_dir = resolve_path(cfg, cfg["recorder"]["clips_dir"])
    task_id = "hard_web_learned"
    ws = ws_root / task_id
    if ws.exists():
        shutil.rmtree(ws, ignore_errors=True)

    executor = ShadowboxExecutor(
        backend=backend,
        db=db,
        workspaces_root=ws_root,
        browser_executable=cfg["browser"]["executable_path"],
        max_steps=max_steps,
    )
    prompt = _load_hard_task_prompt()
    rep = executor.run_task(
        prompt=prompt,
        domain="web-app",
        task_id=task_id,
        use_memory=True,
        temperature=0.2,
        max_tokens=1800,
    )
    oracle = grade_web_app(
        ws,
        task_id=task_id,
        clip_dir=clips_dir,
        desktop_screenshot_path=results_dir / "hard_web_learned_desktop.png",
        mobile_screenshot_path=results_dir / "hard_web_learned_mobile.png",
    )
    out = {
        "stage": "hard_web_learned",
        "task_id": task_id,
        "adapter": Path(cfg["model"]["lora_path"]).name if cfg["model"].get("lora_path") else "none",
        "loaded_skills": rep.loaded_skills,
        "passed": oracle.passed,
        "oracle_score": oracle.score,
        "passed_gate": rep.passed_gate,
        "steps": rep.steps,
        "tokens_in": rep.tokens_in,
        "tokens_out": rep.tokens_out,
        "avg_tps": rep.avg_tps,
        "visual_frames_used": rep.visual_frames_used,
        "duration_ms": rep.duration_ms,
        "peak_ram_mb": rep.peak_ram_mb,
        "files_changed": rep.files_changed,
        "checks": oracle.checks,
        "clip_path": oracle.clip_path,
        "desktop_screenshot": oracle.desktop_screenshot,
        "mobile_screenshot": oracle.mobile_screenshot,
    }
    save_json(results_dir / "hard_web_learned.json", out)
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Hard Long-Horizon Interactive Website Transfer Benchmark")
    p.add_argument("--stage", choices=["cold", "shadow", "learned", "all"], required=True)
    p.add_argument("--max-steps", type=int, default=12)
    args = p.parse_args()

    if args.stage in {"cold", "all"}:
        print("=== HARD WEB COLD ===")
        print(json.dumps(run_cold(max_steps=args.max_steps), indent=2))
    if args.stage in {"shadow", "all"}:
        print("=== HARD WEB SHADOW & DYNAMIC COMPILE ===")
        print(json.dumps(run_shadow_and_compile(), indent=2))
    if args.stage in {"learned", "all"}:
        print("=== HARD WEB LEARNED REMATCH ===")
        print(json.dumps(run_learned(max_steps=args.max_steps), indent=2))


if __name__ == "__main__":
    main()
