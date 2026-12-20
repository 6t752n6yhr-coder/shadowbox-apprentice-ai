#!/usr/bin/env python3
"""Generate a rich 300-session harness-specific post-training dataset for Qwen3.5-4B on Colab.

Purpose (README-PRE & Prompt 2.0):
  Post-train Qwen3.5-4B specifically for the Shadowbox 13-tool ActionEnvelope harness:
    - Strict JSON ActionEnvelope compliance (thought, channel, tool, args)
    - Hybrid grounding: write_file / apply_diff -> run_check -> browser_open ->
      browser_inspect_dom -> browser_interact -> browser_screenshot -> finish_task
    - Progressive skill loading (load_skill) & word-capped experience recall/staging
    - Error-recovery loops (SyntaxError, ReferenceError, console.error, Quality Gate rejection)
    - 2-retry escalation discipline (ask_for_help only after >=2 local retries)
    - General Python CLI & Web App retention trajectories (anti-forgetting)

STRICT CONTAMINATION GUARD:
  Held-out Task X (Brick Breaker) NEVER appears anywhere in this bootstrap dataset.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from colab.schema_validator import validate_jsonl, write_golden_anchors
from core.executor import SYSTEM_PROMPT_TEMPLATE
from core.tools import ActionEnvelope


def _act(thought: str, channel: str, tool: str, args: dict[str, Any]) -> str:
    env = ActionEnvelope(thought=thought, channel=channel, tool=tool, args=args)  # type: ignore[arg-type]
    return json.dumps(env.model_dump(), ensure_ascii=False)


def _sys(skills_block: str = "- (no learned skills matching this task yet)", exp_block: str = "- (no relevant experiences yet)") -> str:
    routed = f"ACTIVE SKILLS INDEX (top-k progressive disclosure; call load_skill to deploy):\n{skills_block}\n\nTOP ACTION-LEVEL EXPERIENCES (word-capped tactics & user taste):\n{exp_block}"
    return SYSTEM_PROMPT_TEMPLATE.format(routed_memory=routed)


# Non-Task-X diverse web widgets, micro-tools, and Python utilities (ZERO Brick Breaker leakage!)
WEB_APPS = [
    {
        "name": "Pomodoro Focus Timer",
        "slug": "pomodoro-timer",
        "prompt": "Build a dark-mode Pomodoro timer web app (index.html, app.js) with Start/Pause/Reset controls, countdown display #timer, status badge #status, localStorage session count, and zero console errors.",
        "html": "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Pomodoro</title><style>body{background:#050814;color:#e2e8f0;font-family:monospace;display:grid;place-items:center;min-height:100vh}.card{background:#0b1122;border:1px solid #1e293b;border-radius:12px;padding:24px;text-align:center}button{background:#38bdf8;color:#020617;border:none;border-radius:6px;padding:8px 16px;margin:4px;font-weight:700;cursor:pointer}</style></head><body><main class='card'><h1>Pomodoro</h1><div id='timer'>25:00</div><div id='status'>IDLE</div><button id='start-btn'>Start</button><button id='reset-btn'>Reset</button></main><script src='app.js'></script></body></html>",
        "js": "let secs=1500,tid=null,sessions=Number(localStorage.getItem('pomo_sessions')||0);const tEl=document.getElementById('timer'),sEl=document.getElementById('status');function fmt(s){return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');}function render(){tEl.textContent=fmt(secs);}document.getElementById('start-btn').addEventListener('click',()=>{if(tid)return;sEl.textContent='RUNNING';tid=setInterval(()=>{secs=Math.max(0,secs-1);render();if(secs===0){clearInterval(tid);tid=null;sessions+=1;localStorage.setItem('pomo_sessions',String(sessions));sEl.textContent='DONE';}},1000);});document.getElementById('reset-btn').addEventListener('click',()=>{if(tid){clearInterval(tid);tid=null;}secs=1500;sEl.textContent='IDLE';render();});render();\n",
    },
    {
        "name": "Markdown Preview Notepad",
        "slug": "md-notepad",
        "prompt": "Build a dark-mode live note editor (index.html, app.js) with textarea #editor, live preview #preview, auto-save to localStorage, and Clear button #clear-btn.",
        "html": "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Notepad</title><style>body{background:#050814;color:#e2e8f0;font-family:system-ui;padding:16px}textarea{width:100%;height:180px;background:#0b1122;color:#f8fafc;border:1px solid #334155;padding:10px}#preview{margin-top:12px;padding:12px;background:#0f172a;border-radius:8px}</style></head><body><h1>Notes</h1><textarea id='editor'></textarea><button id='clear-btn'>Clear</button><div id='preview'></div><script src='app.js'></script></body></html>",
        "js": "const ed=document.getElementById('editor'),pv=document.getElementById('preview');function sync(){localStorage.setItem('sb_note',ed.value);pv.textContent=ed.value||'(empty note)';}ed.value=localStorage.getItem('sb_note')||'';ed.addEventListener('input',sync);document.getElementById('clear-btn').addEventListener('click',()=>{ed.value='';sync();});sync();\n",
    },
    {
        "name": "Color Contrast Checker",
        "slug": "contrast-tool",
        "prompt": "Build a dark-mode WCAG color contrast calculator (index.html, app.js) with two hex inputs #fg and #bg, a Calculate button #calc-btn, live ratio output #ratio, and localStorage persistence.",
        "html": "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Contrast</title><style>body{background:#050814;color:#e2e8f0;font-family:monospace;padding:24px}input{background:#0f172a;color:#fff;border:1px solid #334155;padding:6px;margin:4px}</style></head><body><h1>Contrast Ratio</h1><input id='fg' value='#e2e8f0'><input id='bg' value='#050814'><button id='calc-btn'>Calculate</button><div id='ratio'>--</div><script src='app.js'></script></body></html>",
        "js": "function lum(hex){const v=hex.replace('#','');const n=parseInt(v.length===6?v:'ffffff',16);const c=[(n>>16)&255,(n>>8)&255,n&255].map(x=>{const s=x/255;return s<=0.03928?s/12.92:Math.pow((s+0.055)/1.055,2.4);});return 0.2126*c[0]+0.7152*c[1]+0.0722*c[2];}function update(){const l1=lum(document.getElementById('fg').value),l2=lum(document.getElementById('bg').value);const r=((Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05)).toFixed(2);document.getElementById('ratio').textContent=r+':1';localStorage.setItem('sb_last_ratio',r);}document.getElementById('calc-btn').addEventListener('click',update);update();\n",
    },
]

PYTHON_CLIS = [
    {
        "slug": "log-stats-cli",
        "file": "log_stats.py",
        "test_file": "test_log_stats.py",
        "prompt": "Write a Python CLI log_stats.py that counts INFO/WARN/ERROR lines from a log file passed via --input and prints JSON, plus pytest unit tests in test_log_stats.py.",
        "code": "import argparse, json\nfrom pathlib import Path\n\ndef count_levels(path: str) -> dict:\n    counts = {'INFO': 0, 'WARN': 0, 'ERROR': 0}\n    for line in Path(path).read_text(encoding='utf-8').splitlines():\n        for k in counts:\n            if k in line:\n                counts[k] += 1\n    return counts\n\ndef main() -> None:\n    p = argparse.ArgumentParser()\n    p.add_argument('--input', required=True)\n    print(json.dumps(count_levels(p.parse_args().input)))\n\nif __name__ == '__main__':\n    main()\n",
        "test_code": "from pathlib import Path\nfrom log_stats import count_levels\n\ndef test_count_levels(tmp_path: Path) -> None:\n    f = tmp_path / 'app.log'\n    f.write_text('INFO ok\\nWARN low\\nERROR fail\\nERROR fail2\\n', encoding='utf-8')\n    assert count_levels(str(f)) == {'INFO': 1, 'WARN': 1, 'ERROR': 2}\n",
    },
    {
        "slug": "word-freq-cli",
        "file": "word_freq.py",
        "test_file": "test_word_freq.py",
        "prompt": "Write a Python CLI word_freq.py computing top-N case-insensitive word frequencies as JSON (--input, --top), plus pytest tests in test_word_freq.py.",
        "code": "import argparse, json, re\nfrom collections import Counter\nfrom pathlib import Path\n\ndef top_words(path: str, top: int = 5) -> list:\n    words = re.findall(r'[a-z]+', Path(path).read_text(encoding='utf-8').lower())\n    return Counter(words).most_common(top)\n\ndef main() -> None:\n    p = argparse.ArgumentParser()\n    p.add_argument('--input', required=True)\n    p.add_argument('--top', type=int, default=5)\n    args = p.parse_args()\n    print(json.dumps(top_words(args.input, args.top)))\n\nif __name__ == '__main__':\n    main()\n",
        "test_code": "from pathlib import Path\nfrom word_freq import top_words\n\ndef test_top_words(tmp_path: Path) -> None:\n    f = tmp_path / 'sample.txt'\n    f.write_text('Alpha beta alpha GAMMA alpha beta', encoding='utf-8')\n    assert top_words(str(f), 2) == [('alpha', 3), ('beta', 2)]\n",
    },
]

SKILL_WIDGETS = [
    {
        "skill_id": "dark-widget-shell",
        "title": "Latency Sparkline Monitor",
        "subtitle": "Real-time canvas sparkline",
        "prompt": "Build a dark-mode canvas sparkline widget using the available skill showing live moving samples, start/pause toggle, and zero console errors.",
        "js": "WidgetShell.mount({title:'Latency Sparkline',init(s){s.vals=Array.from({length:40},()=>40);s.t=0;},update(s,dt){s.t+=dt;if(s.t>0.12){s.t=0;s.vals.shift();s.vals.push(25+Math.random()*55);}},draw(ctx,s){ctx.strokeStyle='#38bdf8';ctx.lineWidth=2;ctx.beginPath();s.vals.forEach((v,i)=>{const x=(i/39)*s.width,y=s.height-v*3;if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();}});\n",
    },
    {
        "skill_id": "dark-widget-shell",
        "title": "Particle Orbit Visualizer",
        "subtitle": "Interactive gravity nodes",
        "prompt": "Create a dark-mode interactive canvas particle orbit visualizer using the available skill with smooth delta-time motion and zero errors.",
        "js": "WidgetShell.mount({title:'Particle Orbit',init(s){s.ang=0;},update(s,dt){s.ang+=dt*1.8;},draw(ctx,s){const cx=s.width/2,cy=s.height/2;for(let i=0;i<12;i++){const a=s.ang+i*0.52;ctx.fillStyle=i%2?'#38bdf8':'#a78bfa';ctx.beginPath();ctx.arc(cx+Math.cos(a)*110,cy+Math.sin(a)*70,6,0,Math.PI*2);ctx.fill();}}});\n",
    },
]


def gen_web_hybrid_grounding(app: dict[str, str], rng: random.Random) -> dict[str, Any]:
    prefix = rng.choice(["", "Please implement cleanly: ", "Build this with visual verification: "])
    return {
        "domain": "web-app",
        "trace_kind": "sft_pos",
        "reward_score": 1.0,
        "messages": [
            {"role": "system", "content": _sys()},
            {"role": "user", "content": f"TASK (web-app):\n{prefix}{app['prompt']}"},
            {"role": "assistant", "content": _act(f"Write index.html for {app['name']} first.", "code", "write_file", {"path": "index.html", "content": app["html"]})},
            {"role": "user", "content": 'TOOL_RESULT (write_file):\n{"ok": true, "path": "index.html"}'},
            {"role": "assistant", "content": _act(f"Write app.js implementing state and localStorage for {app['name']}.", "code", "write_file", {"path": "app.js", "content": app["js"]})},
            {"role": "user", "content": 'TOOL_RESULT (write_file):\n{"ok": true, "path": "app.js"}'},
            {"role": "assistant", "content": _act("Run static JS/HTML syntax verification.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": true, "exit_code": 0, "stdout": "PASS: Checked 2 files."}'},
            {"role": "assistant", "content": _act("Open index.html in the isolated browser to check runtime errors.", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
            {"role": "user", "content": 'TOOL_RESULT (browser_open):\n{"ok": true, "console_errors": [], "page_errors": []}'},
            {"role": "assistant", "content": _act("Inspect interactive DOM controls before clicking.", "browser_dom", "browser_inspect_dom", {"selector": "body"})},
            {"role": "user", "content": 'TOOL_RESULT (browser_inspect_dom):\n{"ok": true, "interactive_nodes": [{"tag": "button", "visible": true}]}'},
            {"role": "assistant", "content": _act("Capture a visual buffer screenshot to verify dark-mode layout and non-blank rendering.", "browser_vision", "browser_screenshot", {"wait_ms": 150})},
            {"role": "user", "content": 'TOOL_RESULT (browser_screenshot):\n{"ok": true, "non_blank": true, "console_errors": [], "page_errors": []}'},
            {"role": "assistant", "content": _act("Static checks and visual verification passed with zero errors.", "control", "finish_task", {"summary": f"Built and visually verified {app['name']}.", "files_changed": ["index.html", "app.js"]})},
        ],
    }


def gen_skill_load_and_experience(w: dict[str, str], rng: random.Random) -> dict[str, Any]:
    skills_block = f"- {w['skill_id']} (web-app, score=0.92): Reusable dark-mode canvas widget shell with DPR scaling, clamped dt loop, and HUD."
    exp_block = "- [contrastive_why] When animating canvas widgets: Clamp dt <= 0.05 and clear frame cleanly before drawing."
    return {
        "domain": "web-app",
        "trace_kind": "sft_pos",
        "reward_score": 1.0,
        "messages": [
            {"role": "system", "content": _sys(skills_block, exp_block)},
            {"role": "user", "content": f"TASK (web-app):\n{w['prompt']}"},
            {"role": "assistant", "content": _act(f"Load {w['skill_id']} first so verified HTML/CSS/engine scaffolding is installed automatically.", "memory", "load_skill", {"skill_id": w["skill_id"], "variables": {"title": w["title"], "subtitle": w["subtitle"]}})},
            {"role": "user", "content": f'TOOL_RESULT (load_skill):\n{{"ok": true, "skill_id": "{w["skill_id"]}", "workspace_files": ["index.html", "style.css", "shell.js"], "skill_md": "Do NOT overwrite scaffolded files. Write only widget.js calling WidgetShell.mount(...)."}}'},
            {"role": "assistant", "content": _act("Check relevant experiences before writing widget.js.", "memory", "read_experiences", {"query": "canvas dt clear", "domain": "web-app"})},
            {"role": "user", "content": 'TOOL_RESULT (read_experiences):\n{"ok": true, "experiences": [{"rule": "Clamp dt <= 0.05 and clear canvas each frame."}]}'},
            {"role": "assistant", "content": _act(f"Write concise widget.js for {w['title']} on top of WidgetShell.", "code", "write_file", {"path": "widget.js", "content": w["js"]})},
            {"role": "user", "content": 'TOOL_RESULT (write_file):\n{"ok": true, "path": "widget.js"}'},
            {"role": "assistant", "content": _act("Verify JS syntax across all workspace files.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": true, "exit_code": 0}'},
            {"role": "assistant", "content": _act("Open index.html in isolated browser to confirm zero console errors.", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
            {"role": "user", "content": 'TOOL_RESULT (browser_open):\n{"ok": true, "console_errors": [], "page_errors": []}'},
            {"role": "assistant", "content": _act("Capture screenshot into visual buffer to confirm animated rendering.", "browser_vision", "browser_screenshot", {"wait_ms": 200})},
            {"role": "user", "content": 'TOOL_RESULT (browser_screenshot):\n{"ok": true, "non_blank": true, "console_errors": []}'},
            {"role": "assistant", "content": _act("All syntax and visual checks succeeded.", "control", "finish_task", {"summary": f"Built {w['title']} via {w['skill_id']} skill with zero errors.", "files_changed": ["widget.js"]})},
        ],
    }


def gen_surgical_diff_repair(app: dict[str, str], rng: random.Random) -> dict[str, Any]:
    broken_js = app["js"].replace("getElementById(", "getElementByID(", 1)
    return {
        "domain": "web-app",
        "trace_kind": "sft_pos",
        "reward_score": 1.0,
        "messages": [
            {"role": "system", "content": _sys()},
            {"role": "user", "content": f"TASK (web-app):\nFix the runtime error in {app['name']} using a surgical diff and verify visually."},
            {"role": "assistant", "content": _act("Open index.html first to reproduce the runtime error.", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
            {"role": "user", "content": 'TOOL_RESULT (browser_open):\n{"ok": false, "console_errors": [], "page_errors": ["TypeError: document.getElementByID is not a function"]}'},
            {"role": "assistant", "content": _act("Read app.js to locate the typo.", "code", "read_file", {"path": "app.js", "start_line": 1, "end_line": 50})},
            {"role": "user", "content": json.dumps({"ok": True, "path": "app.js", "content": f"1: {broken_js}"})},
            {"role": "assistant", "content": _act("Fix getElementByID typo using surgical apply_diff instead of rewriting the whole file.", "code", "apply_diff", {"path": "app.js", "search": "getElementByID(", "replace": "getElementById("})},
            {"role": "user", "content": 'TOOL_RESULT (apply_diff):\n{"ok": true, "path": "app.js"}'},
            {"role": "assistant", "content": _act("Stage a word-capped bug-fix experience.", "memory", "stage_experience", {"category": "bug_fix", "trigger": "DOM selector TypeError", "rule": "Use exact camelCase document.getElementById and verify via browser_open."})},
            {"role": "user", "content": 'TOOL_RESULT (stage_experience):\n{"ok": true}'},
            {"role": "assistant", "content": _act("Run static syntax check.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": true, "exit_code": 0}'},
            {"role": "assistant", "content": _act("Re-open index.html to confirm zero page errors.", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
            {"role": "user", "content": 'TOOL_RESULT (browser_open):\n{"ok": true, "console_errors": [], "page_errors": []}'},
            {"role": "assistant", "content": _act("Capture screenshot to confirm visual rendering.", "browser_vision", "browser_screenshot", {"wait_ms": 150})},
            {"role": "user", "content": 'TOOL_RESULT (browser_screenshot):\n{"ok": true, "non_blank": true, "console_errors": []}'},
            {"role": "assistant", "content": _act("Bug fixed via surgical diff and visually verified.", "control", "finish_task", {"summary": f"Fixed getElementById typo in {app['name']} via apply_diff.", "files_changed": ["app.js"]})},
        ],
    }


def gen_quality_gate_recovery(app: dict[str, str]) -> dict[str, Any]:
    """Teaches the model how to respond cleanly when finish_task Quality Gate rejects premature completion."""
    return {
        "domain": "web-app",
        "trace_kind": "sft_pos",
        "reward_score": 1.0,
        "messages": [
            {"role": "system", "content": _sys()},
            {"role": "user", "content": f"TASK (web-app):\nVerify and complete {app['name']}."},
            {"role": "assistant", "content": _act("Run static syntax check first.", "code", "run_check", {"command": "auto-syntax", "check_type": "syntax"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": true, "exit_code": 0}'},
            {"role": "assistant", "content": _act("Open index.html in isolated browser (Law #1: Never Code Blind).", "browser_dom", "browser_open", {"url_or_file": "index.html"})},
            {"role": "user", "content": 'TOOL_RESULT (browser_open):\n{"ok": true, "console_errors": [], "page_errors": []}'},
            {"role": "assistant", "content": _act("Take screenshot before finishing.", "browser_vision", "browser_screenshot", {"wait_ms": 150})},
            {"role": "user", "content": 'TOOL_RESULT (browser_screenshot):\n{"ok": true, "non_blank": true, "console_errors": []}'},
            {"role": "assistant", "content": _act("Both static and visual gates passed cleanly.", "control", "finish_task", {"summary": f"Verified {app['name']} statically and visually.", "files_changed": ["index.html", "app.js"]})},
        ],
    }


def gen_python_cli_session(cli: dict[str, str]) -> dict[str, Any]:
    return {
        "domain": "cli",
        "trace_kind": "sft_pos",
        "reward_score": 1.0,
        "messages": [
            {"role": "system", "content": _sys()},
            {"role": "user", "content": f"TASK (cli):\n{cli['prompt']}"},
            {"role": "assistant", "content": _act(f"Write {cli['file']} using Python standard library.", "code", "write_file", {"path": cli["file"], "content": cli["code"]})},
            {"role": "user", "content": f'TOOL_RESULT (write_file):\n{{"ok": true, "path": "{cli["file"]}"}}'},
            {"role": "assistant", "content": _act(f"Write unit tests in {cli['test_file']}.", "code", "write_file", {"path": cli["test_file"], "content": cli["test_code"]})},
            {"role": "user", "content": f'TOOL_RESULT (write_file):\n{{"ok": true, "path": "{cli["test_file"]}"}}'},
            {"role": "assistant", "content": _act("Run pytest -q to verify all unit tests pass.", "code", "run_check", {"command": "pytest -q", "check_type": "test"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": true, "exit_code": 0, "stdout": "1 passed in 0.08s"}'},
            {"role": "assistant", "content": _act("Tests pass cleanly; finish task.", "control", "finish_task", {"summary": f"Implemented and tested {cli['file']}.", "files_changed": [cli["file"], cli["test_file"]]})},
        ],
    }


def gen_two_retry_escalation(cli: dict[str, str]) -> dict[str, Any]:
    return {
        "domain": "cli",
        "trace_kind": "sft_pos",
        "reward_score": 1.0,
        "messages": [
            {"role": "system", "content": _sys()},
            {"role": "user", "content": f"TASK (cli):\nDebug failing test in {cli['file']}."},
            {"role": "assistant", "content": _act("Run pytest to see the failure.", "code", "run_check", {"command": "pytest -q", "check_type": "test"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": false, "exit_code": 1, "consecutive_failures": 1, "stderr": "AssertionError: key mismatch"}'},
            {"role": "assistant", "content": _act("Try a local fix and re-run pytest.", "code", "run_check", {"command": "pytest -q", "check_type": "test"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": false, "exit_code": 1, "consecutive_failures": 2, "stderr": "AssertionError: key mismatch"}'},
            {"role": "assistant", "content": _act("Two local retries failed; escalate concisely with ask_for_help.", "control", "ask_for_help", {"problem_summary": "Dict key casing mismatch in CLI summary output", "error_log": "AssertionError: key mismatch"})},
            {"role": "user", "content": 'TOOL_RESULT (ask_for_help):\n{"ok": true, "redacted": true, "answer": "Ensure dictionary keys match exact expected case and return JSON via json.dumps."}'},
            {"role": "assistant", "content": _act(f"Write corrected {cli['file']}.", "code", "write_file", {"path": cli["file"], "content": cli["code"]})},
            {"role": "user", "content": f'TOOL_RESULT (write_file):\n{{"ok": true, "path": "{cli["file"]}"}}'},
            {"role": "assistant", "content": _act("Re-run pytest to confirm green suite.", "code", "run_check", {"command": "pytest -q", "check_type": "test"})},
            {"role": "user", "content": 'TOOL_RESULT (run_check):\n{"ok": true, "exit_code": 0, "stdout": "1 passed"}'},
            {"role": "assistant", "content": _act("Unit tests pass after applying fix.", "control", "finish_task", {"summary": f"Fixed and verified {cli['file']}."})},
        ],
    }


def generate(count: int = 300, seed: int = 42) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []
    for i in range(count):
        roll = rng.random()
        if roll < 0.30:
            rows.append(gen_web_hybrid_grounding(WEB_APPS[i % len(WEB_APPS)], rng))
        elif roll < 0.55:
            rows.append(gen_skill_load_and_experience(SKILL_WIDGETS[i % len(SKILL_WIDGETS)], rng))
        elif roll < 0.72:
            rows.append(gen_surgical_diff_repair(WEB_APPS[i % len(WEB_APPS)], rng))
        elif roll < 0.80:
            rows.append(gen_quality_gate_recovery(WEB_APPS[i % len(WEB_APPS)]))
        elif roll < 0.92:
            rows.append(gen_python_cli_session(PYTHON_CLIS[i % len(PYTHON_CLIS)]))
        else:
            rows.append(gen_two_retry_escalation(PYTHON_CLIS[i % len(PYTHON_CLIS)]))
    rng.shuffle(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 300-session Shadowbox harness bootstrap dataset")
    parser.add_argument("--out", default="memory/exports/harness_bootstrap_train.jsonl")
    parser.add_argument("--anchors", default="memory/exports/golden_anchors.jsonl")
    parser.add_argument("--count", type=int, default=300)
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = generate(count=args.count)

    # Anti-contamination assertion: NEVER leak Brick Breaker into bootstrap data
    raw_dump = json.dumps(rows).lower()
    assert "brick breaker" not in raw_dump and "brick_breaker" not in raw_dump, "Task X leakage detected!"

    with out_path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    write_golden_anchors(Path(args.anchors))
    val = validate_jsonl(out_path)
    print(f"Generated {len(rows)} harness bootstrap sessions -> {out_path}")
    print("Schema validation:", json.dumps(val, indent=2))
    if not val["ok"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
