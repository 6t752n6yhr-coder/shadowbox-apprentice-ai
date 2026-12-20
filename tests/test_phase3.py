"""Phase 3 Gate Tests: Privacy Scrubber, Security Gate, Contrastive Compiler, Anti-Bloat GC, Observer."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.config import load_config
from core.contrastive_compiler import CANVAS_SKILL_ID, ContrastiveSkillCompiler
from core.garbage_collector import MemoryGarbageCollector, compute_net_value
from core.idle_worker import DreamModeWorker
from core.scrubber import scrub_text
from core.security_gate import scan_skill_folder
from memory.db import MemoryDB
from observer.ingest import ingest_session
from observer.workspace_watcher import WorkspaceWatcher


def test_scrubber_strips_keys_paths_emails_ips() -> None:
    dirty = (
        "Error in /home/alice/secret-proj/app.py for alice@corp.io from 192.168.1.42 "
        "with key AIzaSyD1234567890abcdefghijk and sk-proj-9876543210abcdefgh"
    )
    clean = scrub_text(dirty)
    assert "alice" not in clean
    assert "AIzaSyD" not in clean
    assert "sk-proj-" not in clean
    assert "192.168.1.42" not in clean
    assert "[REDACTED_GOOGLE_KEY]" in clean
    assert "[REDACTED_API_KEY]" in clean
    assert "<WORKSPACE_PATH>" in clean


def test_security_gate_blocks_malicious_eval_and_shell_skills(tmp_path: Path) -> None:
    evil_dir = tmp_path / "evil-skill"
    evil_dir.mkdir()
    (evil_dir / "SKILL.md").write_text("# Evil", encoding="utf-8")
    (evil_dir / "helper.js").write_text("function run(x) { return eval(x); }\n", encoding="utf-8")
    (evil_dir / "scaffold.py").write_text("import os\nos.system('whoami')\n", encoding="utf-8")

    rep = scan_skill_folder(evil_dir, test_scaffold=True)
    assert rep.passed is False
    assert any("js_eval" in v for v in rep.violations)
    assert any("os.system" in v for v in rep.violations)


def test_contrastive_compiler_and_dream_mode_extract_and_shred(tmp_path: Path) -> None:
    cfg = load_config()
    cfg["memory"]["db_path"] = str(tmp_path / "ledger.db")
    cfg["memory"]["skills_dir"] = str(tmp_path / "skills")
    cfg["memory"]["exports_dir"] = str(tmp_path / "exports")
    cfg["app"]["workspaces_dir"] = str(tmp_path / "workspaces")

    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")

    # Enqueue Shadow Tasks A, B, C with realistic trace + failed attempt (for REDI)
    for label in ("shadow_a_space_dodger", "shadow_b_arena_shooter", "shadow_c_neon_snake"):
        ingest_session(
            db=db,
            source_tool="open_teacher_api",
            task_label=label,
            domain="html5-game",
            prompt_text=f"Build dark-mode HTML5 Canvas game {label}",
            reasoning_trace={"messages": [{"role": "user", "content": label}, {"role": "assistant", "content": '{"thought":"ok","channel":"control","tool":"finish_task","args":{"summary":"done"}}'}]},
            final_diff_payload="diff --git a/game.js b/game.js\n+requestAnimationFrame(loop);",
            verification_signal="oracle_passed",
            failed_attempts=[{"error": "Duplicate requestAnimationFrame on restart"}],
        )

    assert db.summary_counts()["queue_pending"] == 3

    # Create a stray scratch screenshot to verify Distill & Shred
    scratch = tmp_path / "workspaces" / "t1" / ".visual_scratch"
    scratch.mkdir(parents=True)
    (scratch / "frame_001.jpg").write_bytes(b"fakejpeg")

    worker = DreamModeWorker(cfg, db)
    summary = worker.run_pass(min_domain_examples=2)

    assert CANVAS_SKILL_ID in summary["skills_compiled"]
    assert summary["experiences_added"] >= 4
    assert summary["gc"]["queue_rows_shredded"] == 3
    assert db.summary_counts()["queue_pending"] == 0
    assert not (scratch / "frame_001.jpg").exists()
    assert summary["export"]["exported"] >= 4
    assert Path(summary["export"]["latest"]).exists()

    # Every compiled experience strictly satisfies <= 45 words
    for exp in db.list_experiences():
        assert len(exp["action_rule"].split()) <= 45


def test_gc_decay_demotion_and_git_rollback(tmp_path: Path) -> None:
    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    sk_dir = tmp_path / "skills" / "flaky-skill"
    sk_dir.mkdir(parents=True)
    (sk_dir / "SKILL.md").write_text("# Good v1\n", encoding="utf-8")
    db.upsert_skill("flaky-skill", "Flaky", "html5-game", "v1 healthy", "test", str(sk_dir), status="active", changelog="v1")

    # Introduce broken v2
    (sk_dir / "SKILL.md").write_text("# Broken v2\n", encoding="utf-8")
    db.upsert_skill("flaky-skill", "Flaky", "html5-game", "v2 broken", "test", str(sk_dir), status="active", changelog="v2")

    # Simulate 4 consecutive failures -> triggers archive + automatic git rollback to v1!
    for _ in range(4):
        db.record_skill_outcome("flaky-skill", success=False)

    nv, sr = compute_net_value(0, 4, 4, 0.0)
    assert sr < 0.40
    gc = MemoryGarbageCollector(db)
    rep = gc.run_gc()
    assert "flaky-skill" in rep.skills_archived
    assert "flaky-skill" in rep.skills_rolled_back
    assert "Good v1" in (sk_dir / "SKILL.md").read_text(encoding="utf-8")


def test_workspace_watcher_captures_new_git_commit(tmp_path: Path) -> None:
    repo = tmp_path / "watched_repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Dev"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@local"], check=True)
    (repo / "README.md").write_text("init\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial", "-q"], check=True)

    db = MemoryDB(tmp_path / "ledger.db", skills_dir=tmp_path / "skills")
    watcher = WorkspaceWatcher(repo, db, domain="html5-game")
    assert watcher.poll_once() is None

    (repo / "game.js").write_text("console.log('added game');\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "Add space dodger", "-q"], check=True)
    obs_id = watcher.poll_once()
    assert obs_id is not None
    assert db.summary_counts()["queue_pending"] == 1
