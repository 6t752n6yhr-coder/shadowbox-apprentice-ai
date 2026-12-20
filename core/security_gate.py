"""Static AST/regex/linter Security Gate blocking poisoned or malicious skills (Law #4)."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DANGEROUS_JS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("js_eval", re.compile(r"\beval\s*\(")),
    ("js_new_function", re.compile(r"\bnew\s+Function\s*\(")),
    ("js_child_process", re.compile(r"\bchild_process\b")),
    ("js_external_fetch", re.compile(r"\bfetch\s*\(\s*['\"]https?://", re.I)),
    ("js_external_script", re.compile(r"<script[^>]+src\s*=\s*['\"]https?://", re.I)),
    ("js_document_write", re.compile(r"\bdocument\.write\s*\(")),
    ("js_obfuscated_atob_eval", re.compile(r"atob\s*\([^)]+\).*?(?:eval|Function)", re.S)),
]

DANGEROUS_PY_CALLS = {
    "eval",
    "exec",
    "__import__",
    "compile",
}

DANGEROUS_PY_ATTRS = {
    ("os", "system"),
    ("os", "popen"),
    ("subprocess", "Popen"),
    ("subprocess", "call"),
    ("subprocess", "run"),
    ("urllib.request", "urlopen"),
    ("requests", "get"),
    ("requests", "post"),
    ("httpx", "get"),
    ("httpx", "post"),
}


@dataclass
class SecurityReport:
    passed: bool
    violations: list[str] = field(default_factory=list)
    files_scanned: int = 0
    scaffold_tested: bool = False


def _scan_python_ast(py_file: Path) -> list[str]:
    violations: list[str] = []
    source = py_file.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(source, filename=str(py_file))
    except SyntaxError as exc:
        return [f"{py_file.name}: Python SyntaxError: {exc}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in DANGEROUS_PY_CALLS:
                violations.append(f"{py_file.name}: Forbidden Python call '{node.func.id}()'")
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                pair = (node.func.value.id, node.func.attr)
                if pair in DANGEROUS_PY_ATTRS:
                    violations.append(f"{py_file.name}: Forbidden call '{pair[0]}.{pair[1]}()'")
            # Block shell=True anywhere
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    violations.append(f"{py_file.name}: Forbidden shell=True invocation")
    return violations


def scan_skill_folder(skill_dir: str | Path, test_scaffold: bool = True) -> SecurityReport:
    """Scan every file in a skill folder and test-instantiate scaffold.py in a clean temp dir."""
    root = Path(skill_dir).resolve()
    violations: list[str] = []
    scanned = 0

    for fp in sorted(root.rglob("*")):
        if not fp.is_file() or ".git" in fp.parts:
            continue
        scanned += 1
        rel = str(fp.relative_to(root))
        ext = fp.suffix.lower()

        if ext in {".js", ".html", ".htm", ".mjs"}:
            text = fp.read_text(encoding="utf-8", errors="replace")
            for name, pat in DANGEROUS_JS_PATTERNS:
                if pat.search(text):
                    violations.append(f"{rel}: Blocked pattern '{name}'")
            if ext in {".js", ".mjs"}:
                res = subprocess.run(["node", "--check", str(fp)], capture_output=True, text=True, timeout=15)
                if res.returncode != 0:
                    violations.append(f"{rel}: JS syntax error: {res.stderr.strip()[:200]}")

        elif ext == ".py":
            violations.extend(_scan_python_ast(fp))

    scaffold_tested = False
    scaffold_py = root / "scaffold.py"
    if test_scaffold and scaffold_py.exists() and not violations:
        with tempfile.TemporaryDirectory(prefix="sb_sec_test_") as td:
            res = subprocess.run(
                [sys.executable, str(scaffold_py), "--dest", td, "--vars", '{"title": "Security Smoke"}'],
                capture_output=True,
                text=True,
                timeout=15,
            )
            scaffold_tested = True
            if res.returncode != 0:
                violations.append(f"scaffold.py test failed: {res.stderr.strip()[:250]}")
            else:
                # Syntax-check all generated JS files in temp workspace
                for gen_js in Path(td).rglob("*.js"):
                    chk = subprocess.run(["node", "--check", str(gen_js)], capture_output=True, text=True, timeout=10)
                    if chk.returncode != 0:
                        violations.append(f"Generated {gen_js.name} failed node --check: {chk.stderr.strip()[:200]}")

    return SecurityReport(
        passed=(len(violations) == 0 and scanned > 0),
        violations=violations,
        files_scanned=scanned,
        scaffold_tested=scaffold_tested,
    )
