<#
.SYNOPSIS
  Shadowbox Studio V1.0 — One-Command Windows Installer & Desktop Shortcut Builder.
.DESCRIPTION
  Installs Python venv dependencies, provisions prebuilt llama.cpp (CUDA/Vulkan/CPU),
  downloads Qwen3.5-4B-Q4_K_M + mmproj-F16 + forged LoRA, and creates a Desktop shortcut.
#>
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

Write-Host "=== Shadowbox Studio V1.0 Windows Installer ===" -ForegroundColor Cyan
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.10+ not found on PATH. Install Python from https://www.python.org/downloads/ and re-run."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[1/4] Creating Python virtual environment..."
    python -m venv .venv
}

Write-Host "[2/4] Installing requirements..."
& ".venv\Scripts\python.exe" -m pip install --upgrade pip | Out-Null
& ".venv\Scripts\pip.exe" install -r requirements.txt

Write-Host "[3/4] Auto-provisioning llama.cpp + Qwen3.5-4B + mmproj + LoRA..."
& ".venv\Scripts\python.exe" shadowbox_cli.py setup

Write-Host "[4/4] Creating Desktop shortcut (Shadowbox Studio.lnk)..."
$WshShell = New-Object -ComObject WScript.Shell
$Desktop = [Environment]::GetFolderPath("Desktop")
$Shortcut = $WshShell.CreateShortcut((Join-Path $Desktop "Shadowbox Studio.lnk"))
$Shortcut.TargetPath = Join-Path $RepoRoot "launchers\windows\Shadowbox.bat"
$Shortcut.WorkingDirectory = $RepoRoot
$Shortcut.Description = "Shadowbox Studio V1.0 — Local Multimodal Apprentice AI"
$Shortcut.Save()

Write-Host "`nDone! Double-click 'Shadowbox Studio' on your Desktop to launch." -ForegroundColor Green
