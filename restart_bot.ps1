# restart_bot.ps1 — Dành cho môi trường DEVELOPMENT trên Windows
# Trên VPS Linux dùng: sudo systemctl restart bot_shop
Set-Location $PSScriptRoot

Write-Host "⏹  Stopping old instances..." -ForegroundColor Yellow
taskkill /F /IM python.exe /T 2>$null | Out-Null
Stop-Job  * -ErrorAction SilentlyContinue
Remove-Job * -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2

Write-Host "▶  Starting BotShop..." -ForegroundColor Green
$job = Start-Job -Name "BotShop" -ScriptBlock {
    Set-Location "C:\Users\utube\IdeaProjects\bot_shop"
    & "C:\Users\utube\IdeaProjects\bot_shop\.venv\Scripts\python.exe" -u main.py 2>&1
}

Write-Host "✅ Bot started (Job ID: $($job.Id)). Waiting 8s for startup log..."
Start-Sleep -Seconds 8
Receive-Job -Name "BotShop" -Keep | Out-String
Write-Host ""
Write-Host "💡 Tip: run  Receive-Job -Name BotShop -Keep  to read logs anytime." -ForegroundColor Cyan

