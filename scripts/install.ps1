# Vision – Installation für Windows
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
Write-Host "`n  VISION – Installation`n" -ForegroundColor Cyan

# 1) Python finden (3.10 – 3.13)
$py = $null
foreach ($v in @("3.13", "3.12", "3.11", "3.10")) {
    try { & py "-$v" -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { $py = @("py", "-$v"); break } } catch {}
}
if (-not $py) {
    Write-Host "  Python fehlt – wird über winget installiert …" -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    $py = @("py", "-3.12")
}
Write-Host "  ✓ Python gefunden"

# 2) Virtuelle Umgebung + Pakete
if (-not (Test-Path ".venv")) { & $py[0] $py[1] -m venv .venv }
$pip = ".venv\Scripts\python.exe"
& $pip -m pip install --upgrade pip -q
Write-Host "  Installiere Vision (das dauert 1–3 Minuten) …"
& $pip -m pip install -e ".[all]" -q
Write-Host "  ✓ Pakete installiert" -ForegroundColor Green

# 3) Einrichtung (API-Keys, Name, Autostart)
& $pip -m vision setup

# 4) Desktop-Verknüpfung
$desktop = [Environment]::GetFolderPath("Desktop")
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$desktop\Vision.lnk")
$lnk.TargetPath = "$root\.venv\Scripts\pythonw.exe"
$lnk.Arguments = "-m vision desktop"
$lnk.WorkingDirectory = $root
$lnk.Description = "Vision – persönlicher KI-Assistent"
$lnk.Save()
Write-Host "  ✓ Verknüpfung 'Vision' auf dem Desktop" -ForegroundColor Green

Write-Host "`n  Fertig! Vision startet jetzt …`n" -ForegroundColor Cyan
Start-Process "$root\.venv\Scripts\pythonw.exe" -ArgumentList "-m vision desktop" -WorkingDirectory $root
