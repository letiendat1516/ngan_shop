# start_bot.ps1 — Run this instead of main.py directly
# Kills any existing bot instances before starting

Write-Host "=== Bot Shop Startup ===" -ForegroundColor Cyan

# Kill any existing python processes running main.py
$existing = Get-WmiObject Win32_Process -Filter "CommandLine LIKE '%main.py%'" 2>$null
if ($existing) {
    $existing | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Host "Killed old instance PID $($_.ProcessId)" -ForegroundColor Yellow
    }
    Write-Host "Waiting for Telegram to release connection..." -ForegroundColor Yellow
    Start-Sleep -Seconds 5
}

# Run bot with venv python
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "ERROR: .venv not found! Run: python -m venv .venv && .venv\Scripts\pip install -r requirements.txt" -ForegroundColor Red
    exit 1
}

Set-Location $PSScriptRoot
Write-Host "Starting bot..." -ForegroundColor Green
& $venvPython -u main.py

