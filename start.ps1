<#
  start.ps1 - run Negotix (backend + frontend) with one command.

  Usage:  .\start.ps1
  Stop:   Ctrl+C  (stops both servers)

  The first run also sets everything up: creates backend\venv, installs the
  Python and npm dependencies, and copies backend\.env.example to backend\.env.
#>
$ErrorActionPreference = 'Stop'

$root     = $PSScriptRoot
$backend  = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python   = Join-Path $backend 'venv\Scripts\python.exe'

function Write-Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" } }

# -- First-run setup -----------------------------------------------------------
if (-not (Test-Path $python)) {
    Write-Step 'Creating Python virtual environment (first run only)'
    python -m venv (Join-Path $backend 'venv');                                   Assert-Ok 'Creating the venv'
    & $python -m pip install -r (Join-Path $backend 'requirements.txt');         Assert-Ok 'pip install'
}
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Step 'Installing frontend dependencies (first run only)'
    npm --prefix $frontend install;                                              Assert-Ok 'npm install'
}
if (-not (Test-Path (Join-Path $backend '.env'))) {
    Write-Step 'Creating backend\.env from .env.example (add an LLM key there if you have one)'
    Copy-Item (Join-Path $backend '.env.example') (Join-Path $backend '.env')
}

# -- The backend must own port 8000 (the frontend proxies /api to it) ----------
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    Write-Host 'Port 8000 is already in use. Stop the other backend (Ctrl+C in its terminal) and run this again.' -ForegroundColor Red
    exit 1
}

# -- Start ---------------------------------------------------------------------
Write-Step 'Starting backend on http://localhost:8000'
$api = Start-Process -FilePath $python -WorkingDirectory $backend -NoNewWindow -PassThru `
       -ArgumentList '-m', 'uvicorn', 'main:app', '--reload', '--port', '8000'

try {
    # Wait until the API answers, so the page doesn't load before the backend is up
    $ready = $false
    foreach ($i in 1..40) {
        if ($api.HasExited) { throw 'The backend stopped during startup - see the errors above.' }
        try {
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:8000/health' | Out-Null
            $ready = $true; break
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw 'The backend did not become ready within 20 seconds.' }

    Write-Step 'Starting frontend - your browser will open the Engine Inspector (/demo)'
    Write-Host '    Press Ctrl+C to stop both servers.' -ForegroundColor DarkGray
    Push-Location $frontend
    npm run dev -- --open /demo
}
finally {
    Pop-Location -ErrorAction SilentlyContinue
    if (-not $api.HasExited) {
        Write-Step 'Stopping backend'
        # /T kills the whole tree: uvicorn --reload runs the server in a child process
        taskkill /PID $api.Id /T /F | Out-Null
    }
}
