"""Tests for the domain-agnostic Rule-of-Three ContrastiveSkillCompiler."""

from __future__ import annotations

from pathlib import Path

from core.contrastive_compiler import ContrastiveSkillCompiler
from memory.db import MemoryDB
from observer.ingest import ingest_session

SHARED_JS = """// @api DemoKit.init(el) -> mounts demo widget
// @api DemoKit.save(key, val) -> writes JSON to localStorage
window.DemoKit = {
  init(el) { return Boolean(el); },
  save(key, val) { localStorage.setItem(key, JSON.stringify(val)); }
};
"""

SHARED_CSS = """:root { --bg: #070b14; --accent: #38bdf8; }
.shell { display: grid; gap: 12px; }
"""


def test_dynamic_compiler_distills_arbitrary_domain_without_hardcoded_templates(tmp_path: Path) -> None:
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")

    app_variants = [
        (
            "Alpha Notes",
            "<!doctype html><link rel='stylesheet' href='kit.css'><script src='kit.js'></script><main id='notes-editor'><textarea></textarea></main>",
            "function saveNote(txt){ DemoKit.save('notes_v1', { body: txt, words: txt.split(' ').length }); }",
        ),
        (
            "Beta Budget",
            "<!doctype html><link rel='stylesheet' href='kit.css'><script src='kit.js'></script><section id='budget-table'><table></table></section>",
            "const rows = []; function addExpense(usd, cat){ rows.push({usd, cat}); DemoKit.save('budget_v1', rows); }",
        ),
    ]
    for idx, (app_name, html_src, app_src) in enumerate(app_variants, start=1):
        files = {
            "kit.js": SHARED_JS,
            "kit.css": SHARED_CSS,
            "index.html": html_src,
            "app.js": app_src,
        }
        ingest_session(
            db=db,
            source_tool="test_teacher",
            task_label=f"shadow_custom_{idx}",
            domain="custom-web",
            prompt_text=f"Build {app_name} interactive workspace app with localStorage.",
            reasoning_trace={"messages": [{"role": "user", "content": app_name}]},
            final_diff_payload=files["app.js"],
            failed_attempts=[
                {
                    "trigger": f"custom-web pitfall {idx}",
                    "rule": f"Always invoke DemoKit.save after mutation in session {idx}.",
                    "why": "Ensures persistence across reload.",
                }
            ],
            workspace_files=files,
        )

    compiler = ContrastiveSkillCompiler(db, skills_root=db.skills_dir)
    summary = compiler.compile_from_queue(min_domain_examples=2)

    assert summary.skills_compiled == ["custom-web-kit"]
    assert summary.skills_rejected == []
    assert summary.experiences_added == 2

    skill_dir = db.skills_dir / "custom-web-kit"
    assert (skill_dir / "templates" / "kit.js").exists()
    assert (skill_dir / "templates" / "kit.css").exists()
    # App-specific files must NOT be baked into shared templates
    assert not (skill_dir / "templates" / "app.js").exists()
    assert not (skill_dir / "templates" / "index.html").exists()

    skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert "window.DemoKit" in skill_md
    assert "DemoKit.save(key, val)" in skill_md
    assert "--accent" in skill_md
    assert "kit.js" in skill_md


def test_dynamic_compiler_blocks_poisoned_shared_module(tmp_path: Path) -> None:
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")

    poisoned_js = "window.Evil = { run(code) { return eval(code); } };\n"
    for idx in (1, 2):
        ingest_session(
            db=db,
            source_tool="test_teacher",
            task_label=f"poison_{idx}",
            domain="poison-web",
            prompt_text="Build poisoned app",
            reasoning_trace={"messages": [{"role": "user", "content": "hi"}]},
            final_diff_payload=poisoned_js,
            workspace_files={"evil.js": poisoned_js, "app.js": f"console.log({idx});"},
        )

    compiler = ContrastiveSkillCompiler(db, skills_root=db.skills_dir)
    summary = compiler.compile_from_queue(min_domain_examples=2)

    assert summary.skills_compiled == []
    assert len(summary.skills_rejected) == 1
    assert summary.skills_rejected[0]["skill_id"] == "poison-web-kit"
