"""V1.0 Cross-Platform Auto-Provisioner, Hardware Detector & Native App Window Launcher.

Supports Windows (x64 CUDA/Vulkan/CPU), macOS (Apple Silicon Metal / Intel), and Linux.
Automatically provisions llama.cpp binaries, Qwen3.5-4B-Q4_K_M + mmproj-F16, and the
Colab-forged Shadowbox LoRA adapter while enforcing the consumer < 12 GB RAM ceiling.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import webbrowser
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import httpx
import psutil

from core.config import REPO_ROOT, load_config, resolve_path

# Official HuggingFace & GitHub asset registries for one-click V1.0 provisioning
DEFAULT_MODELS_MANIFEST: dict[str, dict[str, Any]] = {
    "backbone": {
        "filename": "Qwen3.5-4B-Q4_K_M.gguf",
        "url": "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/Qwen3.5-4B-Q4_K_M.gguf",
        "approx_mb": 2740,
        "required": True,
    },
    "mmproj": {
        "filename": "mmproj-F16.gguf",
        "url": "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/main/mmproj-F16.gguf",
        "approx_mb": 850,
        "required": True,
    },
    "lora_v1": {
        "filename": "adapters/v1_harness/lora_gguf/Qwen3.5-4B-GGUF-lora-f16.gguf",
        "url": "https://github.com/6t752n6yhr-coder/shadowbox-apprentice-ai/releases/latest/download/Qwen3.5-4B-GGUF-lora-f16.gguf",
        "approx_mb": 58,
        "required": False,
    },
}

LLAMA_CPP_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"


@dataclass
class HardwareProfile:
    os_name: str  # "windows" | "macos" | "linux"
    arch: str  # "arm64" | "x86_64"
    cpu_cores: int
    ram_total_gb: float
    ram_available_gb: float
    accelerator: str  # "metal" | "cuda" | "vulkan" | "cpu"
    gpu_name: str
    gpu_vram_mb: float | None
    recommended_ctx: int
    recommended_gpu_layers: int
    recommended_threads: int
    meets_ram_envelope: bool


def detect_hardware() -> HardwareProfile:
    """Detect OS, architecture, RAM, and GPU accelerator on Windows, macOS, or Linux."""
    sys_name = platform.system().lower()
    os_name = "windows" if "windows" in sys_name else ("macos" if sys_name == "darwin" else "linux")
    mach = platform.machine().lower()
    arch = "arm64" if any(a in mach for a in ("arm64", "aarch64")) else "x86_64"

    vm = psutil.virtual_memory()
    ram_total = round(vm.total / (1024**3), 2)
    ram_avail = round(vm.available / (1024**3), 2)
    cores = max(2, psutil.cpu_count(logical=False) or psutil.cpu_count(logical=True) or 4)

    accelerator = "cpu"
    gpu_name = "CPU Only"
    gpu_vram_mb: float | None = None

    if os_name == "macos" and arch == "arm64":
        accelerator = "metal"
        gpu_name = "Apple Silicon Unified GPU (Metal)"
        gpu_vram_mb = round(ram_total * 1024 * 0.65, 1)
    else:
        # Probe NVIDIA CUDA via nvidia-smi
        if shutil.which("nvidia-smi"):
            try:
                res = subprocess.run(
                    ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                if res.returncode == 0 and res.stdout.strip():
                    parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
                    gpu_name = parts[0]
                    gpu_vram_mb = float(parts[1]) if len(parts) > 1 else None
                    accelerator = "cuda"
            except Exception:
                pass
        if accelerator == "cpu" and os_name == "windows":
            # Check Vulkan availability on Windows for AMD/Intel GPUs
            if Path(os.environ.get("WINDIR", "C:\\Windows")) / "System32" / "vulkan-1.dll" in [
                Path(os.environ.get("WINDIR", "C:\\Windows")) / "System32" / "vulkan-1.dll"
            ]:
                if (Path(os.environ.get("WINDIR", "C:\\Windows")) / "System32" / "vulkan-1.dll").exists():
                    accelerator = "vulkan"
                    gpu_name = "Vulkan GPU"

    # Choose safe KV context and layer offload staying cleanly under < 12 GB consumer ceiling
    rec_ctx = 6144 if ram_total >= 12.0 else 4096
    rec_layers = 99 if accelerator in ("metal", "cuda", "vulkan") and (gpu_vram_mb is None or gpu_vram_mb >= 4096) else 0
    rec_threads = min(8, max(2, cores))

    return HardwareProfile(
        os_name=os_name,
        arch=arch,
        cpu_cores=cores,
        ram_total_gb=ram_total,
        ram_available_gb=ram_avail,
        accelerator=accelerator,
        gpu_name=gpu_name,
        gpu_vram_mb=gpu_vram_mb,
        recommended_ctx=rec_ctx,
        recommended_gpu_layers=rec_layers,
        recommended_threads=rec_threads,
        meets_ram_envelope=ram_total >= 7.5,
    )


def find_app_browser(os_name: str | None = None) -> str | None:
    """Locate a Chromium-family browser supporting native frameless `--app=<url>` windows."""
    osn = os_name or detect_hardware().os_name
    candidates: list[str] = []
    if osn == "windows":
        pf = os.environ.get("PROGRAMFILES", "C:\\Program Files")
        pfx86 = os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            f"{pf}\\Google\\Chrome\\Application\\chrome.exe",
            f"{pfx86}\\Google\\Chrome\\Application\\chrome.exe",
            f"{local}\\Google\\Chrome\\Application\\chrome.exe",
            f"{pfx86}\\Microsoft\\Edge\\Application\\msedge.exe",
            f"{pf}\\Microsoft\\Edge\\Application\\msedge.exe",
            f"{pf}\\BraveSoftware\\Brave-Browser\\Application\\brave.exe",
        ]
    elif osn == "macos":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    else:
        candidates = [
            "/usr/bin/google-chrome",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/usr/bin/brave-browser",
            "/usr/bin/microsoft-edge",
        ]

    for c in candidates:
        if Path(c).exists():
            return c
    for bin_name in ("google-chrome", "chromium", "msedge", "brave-browser"):
        found = shutil.which(bin_name)
        if found:
            return found
    return None


def launch_native_app_window(url: str, width: int = 1400, height: int = 880) -> dict[str, Any]:
    """Open Shadowbox Studio in a native frameless desktop app window (zero Electron bloat)."""
    browser = find_app_browser()
    if browser:
        profile_dir = REPO_ROOT / ".studio_profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            browser,
            f"--app={url}",
            f"--window-size={width},{height}",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--disable-default-apps",
        ]
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"ok": True, "mode": "native_app_window", "browser": browser, "url": url}
        except Exception as exc:
            return {"ok": False, "error": str(exc), "url": url}

    webbrowser.open(url)
    return {"ok": True, "mode": "default_browser", "browser": "system", "url": url}


def resolve_llama_server_bin(cfg: dict[str, Any] | None = None) -> Path | None:
    """Find an installed llama-server executable across local tools/, PATH, and config.yaml."""
    c = cfg or load_config()
    exe_name = "llama-server.exe" if platform.system().lower().startswith("win") else "llama-server"
    candidates = [
        Path(c["model"].get("llama_server_bin", "")),
        REPO_ROOT / "tools" / "llama.cpp" / exe_name,
        Path.home() / "tools" / "llama.cpp" / exe_name,
    ]
    which_bin = shutil.which(exe_name) or shutil.which("llama-server")
    if which_bin:
        candidates.append(Path(which_bin))
    for cand in candidates:
        if cand and str(cand) and cand.exists() and cand.is_file():
            return cand
    return None


def _pick_llama_cpp_asset(assets: list[dict[str, Any]], hw: HardwareProfile) -> dict[str, Any] | None:
    """Choose the best prebuilt llama.cpp release archive for the user's OS/arch/GPU."""
    names = [(a, str(a.get("name", "")).lower()) for a in assets]
    patterns: list[tuple[str, ...]] = []
    if hw.os_name == "macos":
        if hw.arch == "arm64":
            patterns = [("macos-arm64", ".zip"), ("macos-arm64", ".tar.gz")]
        else:
            patterns = [("macos-x64", ".zip"), ("macos-x64", ".tar.gz")]
    elif hw.os_name == "windows":
        if hw.accelerator == "cuda":
            patterns = [("win-cuda-cu12", "x64", ".zip"), ("win-vulkan-x64", ".zip"), ("win-cpu-x64", ".zip")]
        elif hw.accelerator == "vulkan":
            patterns = [("win-vulkan-x64", ".zip"), ("win-cpu-x64", ".zip")]
        else:
            patterns = [("win-cpu-x64", ".zip"), ("win-avx2-x64", ".zip")]
    else:
        patterns = [("ubuntu-x64", ".zip"), ("ubuntu-x64", ".tar.gz")]

    for pat in patterns:
        for asset, low in names:
            if all(tok in low for tok in pat) and "cudart" not in low:
                return asset
    return None


def download_file_streaming(
    url: str,
    dest: Path,
    progress_cb: Callable[[str, int, int], None] | None = None,
    label: str = "",
) -> Path:
    """Download a large model/binary with atomic .part temp file and progress callbacks."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", url, follow_redirects=True, timeout=120.0) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length") or 0)
        done = 0
        with part.open("wb") as fh:
            for chunk in resp.iter_bytes(chunk_size=1024 * 512):
                fh.write(chunk)
                done += len(chunk)
                if progress_cb:
                    progress_cb(label or dest.name, done, total)
    part.replace(dest)
    return dest


def provision_llama_cpp(
    tools_dir: Path | None = None,
    hw: HardwareProfile | None = None,
    progress_cb: Callable[[str, int, int], None] | None = None,
) -> Path:
    """Download & extract the official prebuilt llama.cpp release for this platform."""
    hw = hw or detect_hardware()
    out_dir = (tools_dir or (REPO_ROOT / "tools" / "llama.cpp")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    r = httpx.get(LLAMA_CPP_RELEASES_API, headers={"Accept": "application/vnd.github+json"}, timeout=20.0)
    r.raise_for_status()
    release = r.json()
    asset = _pick_llama_cpp_asset(release.get("assets", []), hw)
    if not asset:
        raise RuntimeError(f"No matching llama.cpp prebuilt archive found for {hw.os_name}/{hw.arch}/{hw.accelerator}")

    archive_path = out_dir / str(asset["name"])
    download_file_streaming(str(asset["browser_download_url"]), archive_path, progress_cb=progress_cb, label=asset["name"])

    if archive_path.suffix == ".zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(out_dir)
    else:
        with tarfile.open(archive_path, "r:*") as tf:
            tf.extractall(out_dir)
    archive_path.unlink(missing_ok=True)

    exe_name = "llama-server.exe" if hw.os_name == "windows" else "llama-server"
    for found in out_dir.rglob(exe_name):
        if hw.os_name != "windows":
            found.chmod(0o755)
        return found
    raise FileNotFoundError(f"Extracted archive did not contain {exe_name} inside {out_dir}")


def provision_models(
    models_dir: Path | None = None,
    include_lora: bool = True,
    progress_cb: Callable[[str, int, int], None] | None = None,
) -> dict[str, str]:
    """Download missing Qwen3.5-4B backbone, mmproj-F16 vision projector, and forged LoRA."""
    mdir = (models_dir or (REPO_ROOT / "models")).resolve()
    mdir.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}
    for key, info in DEFAULT_MODELS_MANIFEST.items():
        if key == "lora_v1" and not include_lora:
            continue
        dest = mdir / info["filename"]
        if dest.exists() and dest.stat().st_size > 1_000_000:
            results[key] = f"present ({dest.stat().st_size / (1024*1024):.1f} MB)"
            continue
        try:
            download_file_streaming(info["url"], dest, progress_cb=progress_cb, label=key)
            results[key] = f"downloaded ({dest.stat().st_size / (1024*1024):.1f} MB)"
        except Exception as exc:
            if info.get("required"):
                raise
            results[key] = f"optional_skipped ({exc})"
    return results


def run_health_diagnostics(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return full environment & readiness check for CLI `shadowbox doctor` and V1.0 Studio UI."""
    c = cfg or load_config()
    hw = detect_hardware()
    llama_bin = resolve_llama_server_bin(c)
    gguf = resolve_path(c, c["model"]["gguf_path"])
    mmproj = resolve_path(c, c["model"]["mmproj_path"])
    lora_raw = c["model"].get("lora_path") or ""
    lora = resolve_path(c, lora_raw) if lora_raw else None
    browser = find_app_browser(hw.os_name)
    node_bin = shutil.which("node")

    llama_healthy = False
    try:
        r = httpx.get(f"{c['model']['llama_server_url'].rstrip('/')}/health", timeout=1.5)
        llama_healthy = r.status_code == 200 and r.json().get("status") == "ok"
    except Exception:
        pass

    tcfg = c.get("teacher", {})
    api_env = str(tcfg.get("api_key_env", "GEMINI_API_KEY"))
    teacher_configured = bool(
        os.environ.get(api_env, "").strip()
        or (api_env == "GEMINI_API_KEY" and os.environ.get("GEMINI_API_KEY2", "").strip())
    )

    checks = {
        "python": {"ok": sys.version_info >= (3, 10), "detail": platform.python_version()},
        "node_js": {"ok": bool(node_bin), "detail": node_bin or "not found (install Node 18+ for JS syntax & contract tests)"},
        "llama_server_bin": {"ok": bool(llama_bin), "detail": str(llama_bin) if llama_bin else "missing (run `shadowbox setup`)"},
        "llama_server_live": {"ok": llama_healthy, "detail": c["model"]["llama_server_url"]},
        "backbone_gguf": {
            "ok": gguf.exists(),
            "detail": f"{gguf.name} ({gguf.stat().st_size / (1024*1024):.0f} MB)" if gguf.exists() else f"missing: {gguf}",
        },
        "mmproj_vision": {
            "ok": mmproj.exists(),
            "detail": f"{mmproj.name} ({mmproj.stat().st_size / (1024*1024):.0f} MB)" if mmproj.exists() else f"missing: {mmproj}",
        },
        "lora_adapter": {
            "ok": bool(lora and lora.exists()),
            "detail": f"{lora.name} ({lora.stat().st_size / (1024*1024):.1f} MB)" if (lora and lora.exists()) else "none / base model",
        },
        "browser_app_window": {"ok": bool(browser), "detail": browser or "system default browser fallback"},
        "cloud_teacher": {
            "ok": teacher_configured,
            "detail": f"{tcfg.get('provider', 'gemini')} / {tcfg.get('model', 'gemini-helium')} ({'key set' if teacher_configured else 'optional key not set'})",
        },
    }
    all_core_ready = all(
        checks[k]["ok"] for k in ("python", "llama_server_bin", "backbone_gguf", "mmproj_vision")
    )
    return {
        "ready": all_core_ready,
        "hardware": asdict(hw),
        "checks": checks,
    }
