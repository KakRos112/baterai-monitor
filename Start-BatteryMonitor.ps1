# Battery Monitor Startup Script
# PowerShell script untuk menjalankan sistem monitoring baterai

Write-Host "🔋 Starting Battery Monitor System..." -ForegroundColor Green
Write-Host ""

# Change to script directory
Set-Location $PSScriptRoot

# Check if Docker is running
Write-Host "Checking Docker status..." -ForegroundColor Yellow
try {
    docker version | Out-Null
    Write-Host "✓ Docker is running" -ForegroundColor Green
} catch {
    Write-Host "✗ Docker is not running. Please start Docker Desktop first." -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

# Stop any existing containers
Write-Host "Stopping existing containers..." -ForegroundColor Yellow
docker-compose down | Out-Null

# Build and start containers
Write-Host "Building and starting containers..." -ForegroundColor Yellow
docker-compose up -d --build

if ($LASTEXITCODE -eq 0) {
    Write-Host ""
    Write-Host "✓ Battery Monitor System started successfully!" -ForegroundColor Green
    Write-Host ""
    Write-Host "📊 Services available:" -ForegroundColor Cyan
    Write-Host "  Dashboard: http://localhost:5000" -ForegroundColor White
    Write-Host "  API Endpoint: http://20.20.200.3:5000/data" -ForegroundColor White
    Write-Host ""
    Write-Host "🔧 ESP32 Configuration:" -ForegroundColor Cyan
    Write-Host "  Server URL: http://20.20.200.3:5000/data" -ForegroundColor White
    Write-Host "  Send Interval: 30 seconds" -ForegroundColor White
    Write-Host ""
    Write-Host "📝 Useful commands:" -ForegroundColor Yellow
    Write-Host "  Check status: docker-compose ps" -ForegroundColor Gray
    Write-Host "  View logs:    docker-compose logs -f" -ForegroundColor Gray
    Write-Host "  Stop system:  docker-compose down" -ForegroundColor Gray
} else {
    Write-Host ""
    Write-Host "✗ Failed to start Battery Monitor System" -ForegroundColor Red
    Write-Host "Check the logs with: docker-compose logs" -ForegroundColor Yellow
}

Write-Host ""
Read-Host "Press Enter to continue"