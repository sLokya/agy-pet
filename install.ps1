<#
.SYNOPSIS
    One-click installer for Agy-Pet (Antigravity Pixel Desktop Companion) on Windows.
.DESCRIPTION
    Installs Agy-Pet into ~/.gemini/config/plugins/agy-pet, creates a local .venv
    with PySide6 & Pillow, and launches the desktop companion immediately.
#>
param(
    [switch]$SkipLaunch
)

$ErrorActionPreference = 'Stop'

$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$TargetDir = Join-Path $env:USERPROFILE '.gemini\config\plugins\agy-pet'

Write-Host '=== Agy-Pet Installer ===' -ForegroundColor Cyan

$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    throw 'Python 3.10+ not found on PATH. Please install Python 3 from https://www.python.org/downloads/ first.'
}

if ($SourceDir.TrimEnd('\') -ne $TargetDir.TrimEnd('\')) {
    Write-Host "Installing plugin files to $TargetDir ..." -ForegroundColor Gray
    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    $excludeDirs = @('.git', '.venv', '__pycache__')
    Get-ChildItem -Path $SourceDir -Force | Where-Object {
        $excludeDirs -notcontains $_.Name -and $_.Name -notlike 'raw_*'
    } | ForEach-Object {
        Copy-Item -Path $_.FullName -Destination $TargetDir -Recurse -Force
    }
}

$VenvDir = Join-Path $TargetDir '.venv'
$VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
$VenvPythonw = Join-Path $VenvDir 'Scripts\pythonw.exe'

if (-not (Test-Path $VenvPython)) {
    Write-Host 'Creating isolated Python virtual environment (.venv)...' -ForegroundColor Gray
    & python -m venv $VenvDir
}

Write-Host 'Installing PySide6 and Pillow...' -ForegroundColor Gray
& $VenvPython -m pip install --upgrade --quiet -r (Join-Path $TargetDir 'requirements.txt')

Write-Host 'Installation complete! Restart Antigravity once to enable automatic startup.' -ForegroundColor Green

if (-not $SkipLaunch) {
    Write-Host 'Launching Agy-Pet on your desktop...' -ForegroundColor Cyan
    Start-Process -FilePath $VenvPythonw -ArgumentList (Join-Path $TargetDir 'main.py') -WorkingDirectory $TargetDir
}
