"""Isolated Workspace Sandbox (path-confined FS, surgical apply_diff, allowlisted checks)."""

from __future__ import annotations

import re
import shlex
import subprocess
import time
from pathlib import Path

from interfaces.sandbox import CheckResult, SandboxBackend

FORBIDDEN_SHELL_TOKENS = (";", "&&", "||", "|", "`", "$(", ">", "<", "\n", "\r")
DEFAULT_ALLOWLIST = {"ruff", "python", "python3", "pytest", "node", "npm"}


def compress_log(text: str, max_chars: int = 2400) -> str:
    """Trim repetitive blank/stack lines so noisy errors lose 60-90% bloat."""
    if not text:
        return ""
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    deduped: list[str] = []
    prev = None
    repeat_count = 0
    for ln in lines:
        if ln == prev:
            repeat_count += 1
            continue
        if repeat_count > 0:
            deduped.append(f"... ({repeat_count} identical lines omitted)")
            repeat_count = 0
        deduped.append(ln)
        prev = ln
    if repeat_count > 0:
        deduped.append(f"... ({repeat_count} identical lines omitted)")
    joined = "\n".join(deduped)
    if len(joined) <= max_chars:
        return joined
    head = joined[: int(max_chars * 0.65)]
    tail = joined[-int(max_chars * 0.30) :]
    omitted = len(joined) - len(head) - len(tail)
    return f"{head}\n... [{omitted} chars truncated] ...\n{tail}"


class SandboxEnv(SandboxBackend):
    """Confined per-task workspace directory with allowlisted command verification."""

    def __init__(
        self,
        workspace_dir: str | Path,
        command_timeout_s: int = 30,
        max_output_chars: int = 2400,
        allowlisted_commands: set[str] | list[str] | None = None,
    ):
        self._root = Path(workspace_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self.command_timeout_s = command_timeout_s
        self.max_output_chars = max_output_chars
        self.allowlist = set(allowlisted_commands) if allowlisted_commands else set(DEFAULT_ALLOWLIST)

    @property
    def workspace_dir(self) -> Path:
        return self._root

    def _resolve_safe_path(self, rel_path: str) -> Path:
        if not rel_path or rel_path.startswith("/") or "\x00" in rel_path:
            raise ValueError(f"Path must be relative inside workspace: {rel_path!r}")
        candidate = (self._root / rel_path).resolve()
        try:
            candidate.relative_to(self._root)
        except ValueError as exc:
            raise PermissionError(f"Path traversal blocked: {rel_path!r}") from exc
        return candidate

    def list_files(self) -> list[str]:
        files: list[str] = []
        for p in sorted(self._root.rglob("*")):
            if p.is_file() and ".git" not in p.parts:
                files.append(str(p.relative_to(self._root)))
        return files

    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> str:
        target = self._resolve_safe_path(path)
        if not target.exists():
            raise FileNotFoundError(f"File not found in workspace: {path}")
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        s = max(1, start_line) - 1
        e = len(lines) if end_line is None else min(len(lines), end_line)
        numbered = [f"{i + 1}: {lines[i]}" for i in range(s, e)]
        return "\n".join(numbered)

    def write_file(self, path: str, content: str) -> dict[str, int | str]:
        target = self._resolve_safe_path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {
            "path": path,
            "bytes": len(content.encode("utf-8")),
            "lines": len(content.splitlines()),
        }

    def apply_diff(self, path: str, search: str, replace: str) -> dict[str, bool | str]:
        target = self._resolve_safe_path(path)
        if not target.exists():
            return {"ok": False, "error": f"File not found: {path}"}
        original = target.read_text(encoding="utf-8")
        count = original.count(search)
        if count == 0:
            return {"ok": False, "error": "Search block not found in target file."}
        if count > 1:
            return {
                "ok": False,
                "error": f"Search block matched {count} times; provide more surrounding context.",
            }
        updated = original.replace(search, replace, 1)
        target.write_text(updated, encoding="utf-8")
        return {"ok": True, "path": path, "delta_chars": len(updated) - len(original)}

    @staticmethod
    def _format_node_error(raw_err: str) -> str:
        """Preserve the SyntaxError message and a focused +-70 char caret snippet even on 1-line JS files."""
        lines = [ln for ln in raw_err.splitlines() if ln.strip()]
        if not lines:
            return "Unknown JS syntax error"
        header = lines[0][:160]
        err_msg = next((ln for ln in reversed(lines) if "Error:" in ln), lines[-1])[:220]
        # Find caret line ('   ^') and slice +-70 chars of the preceding source line around it
        snippet = ""
        raw_lines = raw_err.splitlines()
        for idx, ln in enumerate(raw_lines):
            if ln.strip() == "^" and idx >= 1:
                col = ln.find("^")
                src = raw_lines[idx - 1]
                lo = max(0, col - 70)
                hi = min(len(src), col + 70)
                window = src[lo:hi]
                caret = " " * (col - lo) + "^"
                snippet = f"\n  near col {col}: {window}\n               {caret}"
                break
        return f"{header}\n{err_msg}{snippet}"

    def _run_builtin_web_syntax(self) -> CheckResult:
        """Validate all workspace JS files via `node --check` and HTML scripts."""
        t0 = time.monotonic()
        errors: list[str] = []
        checked: list[str] = []

        for js_file in sorted(self._root.rglob("*.js")):
            rel = str(js_file.relative_to(self._root))
            res = subprocess.run(
                ["node", "--check", str(js_file)],
                cwd=str(self._root),
                capture_output=True,
                text=True,
                timeout=self.command_timeout_s,
            )
            checked.append(rel)
            if res.returncode != 0:
                errors.append(f"[{rel}] {self._format_node_error(res.stderr or res.stdout)}")

        for html_file in sorted(self._root.rglob("*.html")):
            rel = str(html_file.relative_to(self._root))
            text = html_file.read_text(encoding="utf-8", errors="replace")
            checked.append(rel)
            if "<html" not in text.lower() and "<!doctype" not in text.lower():
                errors.append(f"[{rel}] Missing HTML document root")
            # Check inline <script> blocks with node --check
            inline_blocks = re.findall(
                r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, flags=re.I | re.S
            )
            for idx, block in enumerate(inline_blocks):
                if not block.strip():
                    continue
                tmp_js = self._root / f".__inline_check_{idx}.js"
                try:
                    tmp_js.write_text(block, encoding="utf-8")
                    res = subprocess.run(
                        ["node", "--check", str(tmp_js)],
                        cwd=str(self._root),
                        capture_output=True,
                        text=True,
                        timeout=self.command_timeout_s,
                    )
                    if res.returncode != 0:
                        errors.append(f"[{rel}#inline-{idx}] {res.stderr.strip()}")
                finally:
                    tmp_js.unlink(missing_ok=True)

        for py_file in sorted(self._root.rglob("*.py")):
            rel = str(py_file.relative_to(self._root))
            res = subprocess.run(
                ["python3", "-m", "py_compile", str(py_file)],
                cwd=str(self._root),
                capture_output=True,
                text=True,
                timeout=self.command_timeout_s,
            )
            checked.append(rel)
            if res.returncode != 0:
                errors.append(f"[{rel}] {res.stderr.strip()}")

        dt = int((time.monotonic() - t0) * 1000)
        if not checked:
            return CheckResult(
                command="auto-syntax",
                check_type="syntax",
                exit_code=1,
                stdout="",
                stderr="No JS, HTML, or Python files found in workspace yet.",
                duration_ms=dt,
            )
        if errors:
            return CheckResult(
                command="auto-syntax",
                check_type="syntax",
                exit_code=1,
                stdout=f"Checked {len(checked)} files.",
                stderr=compress_log("\n".join(errors), self.max_output_chars),
                duration_ms=dt,
            )
        return CheckResult(
            command="auto-syntax",
            check_type="syntax",
            exit_code=0,
            stdout=f"PASS: Checked {len(checked)} files ({', '.join(checked)}).",
            stderr="",
            duration_ms=dt,
        )

    def run_check(self, command: str, check_type: str = "syntax") -> CheckResult:
        cmd_str = (command or "").strip()
        if not cmd_str or cmd_str in {"auto", "syntax", "auto-syntax"}:
            return self._run_builtin_web_syntax()

        for bad in FORBIDDEN_SHELL_TOKENS:
            if bad in cmd_str:
                raise PermissionError(f"Disallowed shell token {bad!r} in command: {cmd_str!r}")

        parts = shlex.split(cmd_str)
        if not parts:
            return self._run_builtin_web_syntax()
        exe = Path(parts[0]).name
        if exe not in self.allowlist:
            raise PermissionError(
                f"Command {exe!r} not in allowlist ({sorted(self.allowlist)})"
            )
        # Prevent reading/executing arbitrary files outside workspace via path args
        for arg in parts[1:]:
            if arg.startswith("/") or ".." in Path(arg).parts:
                raise PermissionError(f"Disallowed path argument outside workspace: {arg!r}")

        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                parts,
                cwd=str(self._root),
                capture_output=True,
                text=True,
                timeout=self.command_timeout_s,
                shell=False,
            )
            dt = int((time.monotonic() - t0) * 1000)
            return CheckResult(
                command=cmd_str,
                check_type=check_type,
                exit_code=proc.returncode,
                stdout=compress_log(proc.stdout, self.max_output_chars),
                stderr=compress_log(proc.stderr, self.max_output_chars),
                duration_ms=dt,
            )
        except subprocess.TimeoutExpired as exc:
            dt = int((time.monotonic() - t0) * 1000)
            return CheckResult(
                command=cmd_str,
                check_type=check_type,
                exit_code=124,
                stdout=compress_log(str(exc.stdout or ""), self.max_output_chars),
                stderr=f"Timed out after {self.command_timeout_s}s.",
                duration_ms=dt,
                timed_out=True,
            )
