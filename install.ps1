# Pasang dependensi kapa-qqe (ambil subtitle) di Windows.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
  Write-Host "ffmpeg belum ada, memasang via winget..."
  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
  Write-Host "Tutup terminal dan buka lagi agar PATH ffmpeg terbaca."
}
if (-not (Test-Path .venv\Scripts\python.exe)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Write-Host "Selesai. Pakai: .\.venv\Scripts\python.exe ambil-subtitle.py '<url>' --style=roblox"
