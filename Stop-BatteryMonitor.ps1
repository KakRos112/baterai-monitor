# Battery Monitor Stop Script
# PowerShell script untuk menghentikan sistem monitoring baterai

Write-Host "🔋 Stopping Battery Monitor System..." -ForegroundColor Yellow

# Change to script directory
Set-Location $PSScriptRoot

# Stop containers
docker-compose down

if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ Battery Monitor System stopped successfully!" -ForegroundColor Green
} else {
    Write-Host "✗ Failed to stop Battery Monitor System" -ForegroundColor Red
}

Write-Host ""
Read-Host "Press Enter to continue"