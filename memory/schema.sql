PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- 1. Tasks & Execution Telemetry
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    prompt TEXT NOT NULL,
    domain TEXT NOT NULL DEFAULT 'general',       -- 'html5-game' | 'web-app' | 'cli'
    status TEXT NOT NULL DEFAULT 'pending',       -- pending | running | paused | passed | failed
    workspace_path TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    escalated INTEGER NOT NULL DEFAULT 0,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    visual_frames_used INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    peak_ram_mb REAL DEFAULT 0.0,
    oracle_score REAL,                            -- 0.0 to 1.0 automated oracle score
    user_rating INTEGER,                          -- -1, 0, 1
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Resumable Long-Horizon Checkpoints
CREATE TABLE IF NOT EXISTS checkpoints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    step_index INTEGER NOT NULL,
    plan_json TEXT NOT NULL,
    compacted_history_json TEXT NOT NULL,         -- Text-only compacted history (no raw base64 images)
    workspace_git_sha TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. STREAM A: Visually-Grounded Procedural Skills (Progressive Disclosure Index)
CREATE TABLE IF NOT EXISTS skills (
    skill_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    trigger_summary TEXT NOT NULL CHECK(length(trigger_summary) <= 180),
    visual_check_hint TEXT,                       -- What to verify visually after deploying this skill
    tags TEXT NOT NULL,
    active_version INTEGER NOT NULL DEFAULT 1,
    folder_path TEXT NOT NULL,
    security_scan_passed INTEGER NOT NULL DEFAULT 1,
    validation_delta REAL DEFAULT 0.0,            -- Measured pass-rate gain during SKILL-KD validation
    usage_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    net_value_score REAL NOT NULL DEFAULT 0.70,
    status TEXT NOT NULL DEFAULT 'probation',     -- probation | active | demoted | archived
    last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Skill Git Version History (For Automated Rollback)
CREATE TABLE IF NOT EXISTS skill_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_id TEXT NOT NULL REFERENCES skills(skill_id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    git_commit_sha TEXT NOT NULL,
    changelog TEXT,
    regression_pass_rate REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. STREAM B: Word-Capped Action-Level Experiences (Tactics, Contrastive "Why", Scar Tissue)
CREATE TABLE IF NOT EXISTS experiences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,                       -- 'contrastive_why' | 'bug_fix' | 'visual_check' | 'preference'
    domain TEXT NOT NULL DEFAULT 'general',
    trigger_context TEXT NOT NULL CHECK(length(trigger_context) <= 160),
    action_rule TEXT NOT NULL CHECK(length(action_rule) <= 320),   -- Strict ~45-word cap prevents prompt bloat
    why_rationale TEXT CHECK(length(why_rationale) <= 240),
    source TEXT NOT NULL,                         -- 'contrastive_kd' | 'local_verified' | 'shadow_observer'
    usage_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    net_value_score REAL NOT NULL DEFAULT 0.75,
    status TEXT NOT NULL DEFAULT 'active',        -- active | demoted | pruned
    last_used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. Shadow Observer Queue (Temporary Staging — Shredded After Distillation)
CREATE TABLE IF NOT EXISTS observer_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_tool TEXT NOT NULL,                    -- 'open_teacher_api' | 'antigravity' | 'claude_code'
    task_label TEXT NOT NULL,
    domain TEXT NOT NULL,
    prompt_text TEXT NOT NULL,
    reasoning_trace_json TEXT NOT NULL,           -- Full decision + tool + error-recovery trajectory
    final_diff_payload TEXT NOT NULL,
    failed_attempts_json TEXT,                    -- Teacher/student mistakes kept for REDI negative distillation
    verification_signal TEXT NOT NULL,            -- 'oracle_passed' | 'tests_passed' | 'git_commit'
    processed INTEGER NOT NULL DEFAULT 0,         -- 0 = queued, 1 = distilled, -1 = rejected/shredded
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 7. Curated Training Traces (Mixed With Golden Anchors for Colab / Overnight Updates)
CREATE TABLE IF NOT EXISTS training_traces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    trace_kind TEXT NOT NULL,                     -- 'sft_pos' | 'redi_pair' | 'self_distill' | 'grpo_seed' | 'golden_anchor'
    payload_jsonl TEXT NOT NULL,
    reward_score REAL NOT NULL DEFAULT 1.0,
    exported_batch TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 8. Benchmark & Release-Gate History
CREATE TABLE IF NOT EXISTS benchmark_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_label TEXT NOT NULL,                      -- 'act1_cold' | 'act4_learned' | 'release_gate_v2'
    model_name TEXT NOT NULL,
    adapter_name TEXT,
    trials_total INTEGER NOT NULL,
    trials_passed INTEGER NOT NULL,
    avg_oracle_score REAL NOT NULL,
    avg_tokens_out REAL NOT NULL,
    avg_duration_ms REAL NOT NULL,
    peak_ram_mb REAL NOT NULL,
    retention_pass_rate REAL,                     -- Score on unrelated baseline sanity checks
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 9. Deterministic Stage-1 FTS5 Search Indexes (Zero Extra RAM)
CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
    skill_id, name, domain, trigger_summary, tags,
    content='skills', content_rowid='rowid'
);

CREATE VIRTUAL TABLE IF NOT EXISTS experiences_fts USING fts5(
    trigger_context, action_rule, why_rationale, domain, category,
    content='experiences', content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS skills_ai AFTER INSERT ON skills BEGIN
    INSERT INTO skills_fts(rowid, skill_id, name, domain, trigger_summary, tags)
    VALUES (new.rowid, new.skill_id, new.name, new.domain, new.trigger_summary, new.tags);
END;
CREATE TRIGGER IF NOT EXISTS skills_ad AFTER DELETE ON skills BEGIN
    INSERT INTO skills_fts(skills_fts, rowid, skill_id, name, domain, trigger_summary, tags)
    VALUES('delete', old.rowid, old.skill_id, old.name, old.domain, old.trigger_summary, old.tags);
END;
CREATE TRIGGER IF NOT EXISTS skills_au AFTER UPDATE ON skills BEGIN
    INSERT INTO skills_fts(skills_fts, rowid, skill_id, name, domain, trigger_summary, tags)
    VALUES('delete', old.rowid, old.skill_id, old.name, old.domain, old.trigger_summary, old.tags);
    INSERT INTO skills_fts(rowid, skill_id, name, domain, trigger_summary, tags)
    VALUES (new.rowid, new.skill_id, new.name, new.domain, new.trigger_summary, new.tags);
END;

CREATE TRIGGER IF NOT EXISTS exp_ai AFTER INSERT ON experiences BEGIN
    INSERT INTO experiences_fts(rowid, trigger_context, action_rule, why_rationale, domain, category)
    VALUES (new.rowid, new.trigger_context, new.action_rule, new.why_rationale, new.domain, new.category);
END;
CREATE TRIGGER IF NOT EXISTS exp_ad AFTER DELETE ON experiences BEGIN
    INSERT INTO experiences_fts(experiences_fts, rowid, trigger_context, action_rule, why_rationale, domain, category)
    VALUES('delete', old.rowid, old.trigger_context, old.action_rule, old.why_rationale, old.domain, old.category);
END;
CREATE TRIGGER IF NOT EXISTS exp_au AFTER UPDATE ON experiences BEGIN
    INSERT INTO experiences_fts(experiences_fts, rowid, trigger_context, action_rule, why_rationale, domain, category)
    VALUES('delete', old.rowid, old.trigger_context, old.action_rule, old.why_rationale, old.domain, old.category);
    INSERT INTO experiences_fts(rowid, trigger_context, action_rule, why_rationale, domain, category)
    VALUES (new.rowid, new.trigger_context, new.action_rule, new.why_rationale, new.domain, new.category);
END;
