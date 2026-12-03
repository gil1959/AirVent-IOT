$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
}

$env:SERIAL_PORT = "rfc2217://localhost:4000"
$env:SERIAL_BAUD = "115200"

# Cek apakah broker Mosquitto (port 1883) aktif
$mqttUp = (Test-NetConnection -ComputerName "localhost" -Port 1883 -WarningAction SilentlyContinue).TcpTestSucceeded

Write-Host "==============================================" -ForegroundColor Cyan
Write-Host " Edge Gateway <- Wokwi VS Code (RFC2217:4000) " -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan

if ($mqttUp) {
    Write-Host "[OK] Broker Mosquitto terdeteksi di localhost:1883 (mode MQTT aktif)." -ForegroundColor Green
    & $py "gateway_service.py"
} else {
    Write-Host "[INFO] Broker port 1883 belum aktif, menjalankan mode --no-mqtt (arsip CBOR + SQLite)." -ForegroundColor Yellow
    & $py "gateway_service.py" "--no-mqtt"
}
