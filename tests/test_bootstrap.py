"""Unit tests for V1.0 cross-platform auto-provisioner & hardware diagnostics (core/bootstrap.py)."""

from __future__ import annotations

from core.bootstrap import HardwareProfile, _pick_llama_cpp_asset, detect_hardware, run_health_diagnostics


def test_detect_hardware_and_diagnostics() -> None:
    hw = detect_hardware()
    assert hw.os_name in ("windows", "macos", "linux")
    assert hw.arch in ("arm64", "x86_64")
    assert hw.ram_total_gb > 1.0
    assert hw.recommended_ctx in (4096, 6144)

    diag = run_health_diagnostics()
    assert "hardware" in diag and "checks" in diag
    assert diag["checks"]["python"]["ok"] is True


def test_pick_llama_cpp_asset_cross_platform() -> None:
    fake_assets = [
        {"name": "llama-b5000-bin-macos-arm64.zip", "browser_download_url": "https://ex/mac-arm.zip"},
        {"name": "llama-b5000-bin-win-cuda-cu12.4-x64.zip", "browser_download_url": "https://ex/win-cuda.zip"},
        {"name": "llama-b5000-bin-win-vulkan-x64.zip", "browser_download_url": "https://ex/win-vk.zip"},
        {"name": "llama-b5000-bin-win-cpu-x64.zip", "browser_download_url": "https://ex/win-cpu.zip"},
        {"name": "llama-b5000-bin-ubuntu-x64.zip", "browser_download_url": "https://ex/linux.zip"},
    ]
    mac = HardwareProfile("macos", "arm64", 8, 16.0, 10.0, "metal", "Apple M3", 10240.0, 6144, 99, 8, True)
    win_cuda = HardwareProfile("windows", "x86_64", 8, 32.0, 20.0, "cuda", "RTX 4070", 12288.0, 6144, 99, 8, True)
    win_cpu = HardwareProfile("windows", "x86_64", 4, 16.0, 8.0, "cpu", "CPU", None, 6144, 0, 4, True)

    assert _pick_llama_cpp_asset(fake_assets, mac)["name"].endswith("macos-arm64.zip")
    assert _pick_llama_cpp_asset(fake_assets, win_cuda)["name"].endswith("win-cuda-cu12.4-x64.zip")
    assert _pick_llama_cpp_asset(fake_assets, win_cpu)["name"].endswith("win-cpu-x64.zip")
