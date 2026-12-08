# Rebuilds every deliverable from project_info.json and the captured run outputs.
#   powershell -ExecutionPolicy Bypass -File deliverables\build\build_all.ps1
# Needs: a Python with matplotlib, pillow, pymupdf (fitz); Microsoft Edge; Node with pptxgenjs,
# react-icons, react, react-dom and sharp (installed in deliverables\build\node_modules).
param(
    [string]$Python = "$env:USERPROFILE\anaconda3\python.exe"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path $Python)) { $Python = "python" }

Write-Host "[1/3] Screenshots, diagrams and charts" -ForegroundColor Cyan
& $Python build_assets.py
if ($LASTEXITCODE -ne 0) { throw "build_assets.py failed" }

Write-Host "[2/3] Report PDF" -ForegroundColor Cyan
& $Python build_report.py
if ($LASTEXITCODE -ne 0) { throw "build_report.py failed" }

Write-Host "[3/3] Presentation PPTX" -ForegroundColor Cyan
node build_deck.js
if ($LASTEXITCODE -ne 0) { throw "build_deck.js failed" }

Write-Host "Done:" -ForegroundColor Green
Get-ChildItem .. -Filter "PLC_FIM_Watchdog_*" | Format-Table Name, Length, LastWriteTime
