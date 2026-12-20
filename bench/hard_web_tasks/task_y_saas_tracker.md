---
task_id: hard_web_saas_tracker
domain: web-app
role: held_out_hard_long_horizon
---
Build a polished, zero-dependency, dark-mode-default multi-view Interactive SaaS Issue & Sprint Tracker website (`index.html`, CSS, JS — NO external CDN scripts/fonts) with all of the following interactive features:

1. **3 Switchable Views** controlled by navigation buttons (`[data-view="board"]`, `[data-view="analytics"]`, `[data-view="settings"]`) that switch visible panels (`#view-board`, `#view-analytics`, `#view-settings`):
   - **Board View (`#view-board`):** Live KPI summary cards (Total / Todo / In Progress / Done), live search bar (`#search-input`), status filter (`#status-filter`), priority filter (`#priority-filter`), "New Issue" button (`#new-item-btn`), and interactive issue cards/rows (`[data-item-id]`). Pre-seed at least 4 realistic engineering sprint issues on first load.
   - **Analytics View (`#view-analytics`):** Real-time pure `<svg>` (or `<canvas>`) bar chart visualizing live issue counts by status (`Todo`, `In Progress`, `Done`) and priority breakdown, updating automatically whenever issues are added, advanced, or deleted.
   - **Settings View (`#view-settings`):** Working Dark/Light Theme Toggle button (`#theme-toggle`) that toggles `data-theme="light"` vs `data-theme="dark"` with a clear visible background/surface contrast change and persists the theme to `localStorage`, plus a Reset Demo Data button.
2. **Modal CRUD Workflow:**
   - Clicking `#new-item-btn` opens a visible modal (`#item-modal`) containing `#item-title` (text input), `#item-priority` (`select`: High / Medium / Low), `#item-status` (`select`: Todo / In Progress / Done), `#save-item-btn` (submit button), and `#close-modal-btn`.
   - Submitting creates the issue, renders it immediately in the list, closes the modal, and updates KPI counters + analytics.
   - Each issue card has an Advance Status button (`[data-action="advance"]`) cycling `Todo -> In Progress -> Done` and a Delete button (`[data-action="delete"]`).
3. **Full `localStorage` Persistence:** All created, updated, or deleted issues and theme preference MUST persist across a full browser page reload.
4. **Keyboard Shortcuts & Responsive Polish:**
   - Pressing `/` focuses `#search-input` (when not typing in an input); pressing `Escape` closes `#item-modal`.
   - Dark-mode default (`#0b1120` / `#0f172a` surfaces), crisp modern SaaS typography, zero horizontal overflow at `390x844` mobile and `1280x720` desktop, and zero `console.error` or uncaught `pageerror`.
