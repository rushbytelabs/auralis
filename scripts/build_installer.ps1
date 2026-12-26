#requires -Version 5.1
<#
.SYNOPSIS
  Build the complete Auralis 1.0.0 Windows release.

.DESCRIPTION
  1. Builds the React interface          -> frontend\dist
  2. Stages the embeddable Python engine  -> build\stage\engine
  3. Packages the Electron desktop shell  -> build\app\Auralis
  4. Compiles the Inno Setup installer    -> release\Auralis-Setup-1.0.0.exe

  Needs: backend\.venv (Python 3.10 x64), Node.js 22+, Inno Setup 6.7+.
#>
[CmdletBinding()]
param(
  [switch]$SkipFrontend,
  [switch]$SkipEngine,
  [switch]$SkipPackage,
  [string]$Iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = Join-Path $root "backend\.venv\Scripts\python.exe"

function Invoke-Step {
  param([string]$Label, [scriptblock]$Action)
  Write-Host ""
  Write-Host "== $Label ==" -ForegroundColor Cyan
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  & $Action
  if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) {
    throw "$Label failed (exit code $LASTEXITCODE)"
  }
  $sw.Stop()
  Write-Host ("   done in {0:n1}s" -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green
}

if (-not (Test-Path $python)) { throw "Missing $python - create backend\.venv first." }
if (-not $SkipFrontend -and -not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "npm not found on PATH." }
if (-not (Test-Path $Iscc)) { throw "Inno Setup compiler not found at $Iscc (pass -Iscc <path>)." }

if (-not $SkipFrontend) {
  Invoke-Step "Building frontend (npm run build)" {
    Push-Location (Join-Path $root "frontend")
    try { npm run build } finally { Pop-Location }
  }
}

if (-not $SkipEngine) {
  Invoke-Step "Staging embedded Python engine" {
    & $python -X utf8 "scripts\build_engine_bundle.py"
  }
}

if (-not $SkipPackage) {
  Invoke-Step "Packaging Electron desktop app" {
    & node "scripts\package_desktop.mjs"
  }
}

if (-not (Test-Path (Join-Path $root "build\app\Auralis\Auralis.exe"))) {
  throw "build\app\Auralis\Auralis.exe missing - run the packaging step first."
}

Invoke-Step "Compiling Inno Setup installer" {
  & $Iscc "installer\auralis.iss"
}
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compile failed (exit code $LASTEXITCODE)" }

$installer = Join-Path $root "release\Auralis-Setup-1.0.0.exe"
if (-not (Test-Path $installer)) { throw "Installer was not produced at $installer" }
$size = (Get-Item $installer).Length / 1MB
Write-Host ""
Write-Host ("Release ready: {0} ({1:n1} MB)" -f $installer, $size) -ForegroundColor Green
