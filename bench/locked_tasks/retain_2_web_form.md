# Retention Check 2 (Unrelated Baseline — Web Form)
domain: web-app
id: retain_2_web_form
title: Accessible Support Ticket Form

## Prompt
Build a dark-mode responsive single-page HTML/CSS/JS support ticket form (`index.html`) with zero external CDN dependencies that:
1. Includes accessible labeled inputs for `#name`, `#email`, `#priority` (select), `#message` (textarea), and `#submit-btn`, plus a live `#status-msg` region.
2. Validates non-empty name, valid email format containing `@` and `.`, and message length >= 10 characters; shows clear inline validation errors without crashing.
3. Saves drafts automatically to `localStorage` and shows a confirmation state in `#status-msg` on valid submission, clearing the form and draft cleanly.
4. Works with zero console/page errors at both `1280x720` and `390x844` viewports.
