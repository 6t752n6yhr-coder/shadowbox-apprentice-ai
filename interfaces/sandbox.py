"""SandboxBackend ABC — isolated temp subprocess now, embedded Wasmtime in v1.0."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CheckResult:
    command: str
    check_type: str
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


class SandboxBackend(ABC):
    """Abstract confined workspace filesystem & allowlisted command runner."""

    @property
    @abstractmethod
    def workspace_dir(self) -> Path:
        """Absolute path of the confined task workspace."""

    @abstractmethod
    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> str:
        """Read a workspace-confined file safely."""

    @abstractmethod
    def write_file(self, path: str, content: str) -> dict[str, int | str]:
        """Create or overwrite a workspace-confined file."""

    @abstractmethod
    def apply_diff(self, path: str, search: str, replace: str) -> dict[str, bool | str]:
        """Apply a surgical search/replace edit to a workspace-confined file."""

    @abstractmethod
    def run_check(self, command: str, check_type: str = "syntax") -> CheckResult:
        """Run an allowlisted static/test check with hard timeout & compressed logs."""
