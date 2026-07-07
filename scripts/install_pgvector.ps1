<#
    Installs pgvector into a local PostgreSQL 18 on Windows.

    What it does (elevated):
      1. Self-elevates (you approve one UAC prompt).
      2. Installs Visual Studio 2022 Build Tools (C++ workload) via winget if MSVC
         is not already present. (Large download, one-time.)
      3. Clones the latest pgvector release and builds it with MSVC (nmake).
      4. Installs the extension files into your PostgreSQL 18 directory.

    After it finishes, enable the extension by running (from dental-scribe-be):
        .\.venv\Scripts\python.exe scripts\check_db.py
    which will run `CREATE EXTENSION IF NOT EXISTS vector` against your DB.

    Usage (from a normal PowerShell window):
        powershell -ExecutionPolicy Bypass -File scripts\install_pgvector.ps1
#>

$ErrorActionPreference = 'Stop'

# ---- Configurable ----
$PGROOT = 'C:\Program Files\PostgreSQL\18'

# ---- Self-elevate ----
$principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent()
)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host 'Requesting administrator privileges (approve the UAC prompt)...'
    Start-Process powershell -Verb RunAs -ArgumentList @(
        '-ExecutionPolicy', 'Bypass', '-NoExit', '-File', "`"$PSCommandPath`""
    )
    exit
}

Write-Host "== pgvector installer (elevated) ==" -ForegroundColor Cyan
if (-not (Test-Path $PGROOT)) { throw "PostgreSQL not found at $PGROOT. Edit `$PGROOT in this script." }

$vswhere = 'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'

function Get-VcVars {
    if (Test-Path $vswhere) {
        $inst = & $vswhere -latest -products * `
            -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
            -property installationPath
        if ($inst) {
            $vc = Join-Path $inst 'VC\Auxiliary\Build\vcvars64.bat'
            if (Test-Path $vc) { return $vc }
        }
    }
    return $null
}

# ---- 1. Ensure MSVC Build Tools ----
$vcvars = Get-VcVars
if (-not $vcvars) {
    Write-Host 'MSVC C++ Build Tools not found. Installing via winget (large, one-time)...' -ForegroundColor Yellow
    winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-source-agreements --accept-package-agreements --override "--quiet --wait --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
    $vcvars = Get-VcVars
}
if (-not $vcvars) { throw 'Could not locate vcvars64.bat after installing Build Tools.' }
Write-Host "Using MSVC env: $vcvars"

# ---- 2. Clone latest pgvector release ----
$tag = 'v0.8.0'
try {
    $tag = (Invoke-RestMethod 'https://api.github.com/repos/pgvector/pgvector/releases/latest' -UseBasicParsing).tag_name
} catch { Write-Host "Could not query latest release; using $tag" }
Write-Host "pgvector version: $tag"

$work = Join-Path $env:TEMP 'pgvector_build'
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
git clone --branch $tag --depth 1 https://github.com/pgvector/pgvector.git $work

# ---- 3. Build + install with MSVC ----
$bat = Join-Path $env:TEMP 'pgvector_build.bat'
@"
@echo on
call "$vcvars"
set "PGROOT=$PGROOT"
cd /d "$work"
nmake /F Makefile.win
if errorlevel 1 exit /b 1
nmake /F Makefile.win install
if errorlevel 1 exit /b 1
"@ | Set-Content -Path $bat -Encoding Ascii

cmd /c "`"$bat`""
if ($LASTEXITCODE -ne 0) { throw "pgvector build/install failed (exit $LASTEXITCODE)." }

Write-Host ''
Write-Host 'pgvector built and installed into PostgreSQL 18.' -ForegroundColor Green
Write-Host 'Next: from dental-scribe-be run  .\.venv\Scripts\python.exe scripts\check_db.py' -ForegroundColor Green
Write-Host '(that enables the extension: CREATE EXTENSION IF NOT EXISTS vector)'
