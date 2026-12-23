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
    Write-Host "  Python fehlt / Python missing – installing via winget …" -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    $py = @("py", "-3.12")
}
Write-Host "  ✓ Python gefunden / found"

# 2) Virtuelle Umgebung + Pakete
if (-not (Test-Path ".venv")) { & $py[0] $py[1] -m venv .venv }
$pip = ".venv\Scripts\python.exe"
& $pip -m pip install --upgrade pip -q
Write-Host "  Installiere Vision / Installing Vision (1–3 min) …"
& $pip -m pip install -e ".[all]" -q
Write-Host "  ✓ Pakete installiert / packages installed" -ForegroundColor Green

# 3) Einrichtung (API-Keys, Name, Autostart)
& $pip -m vision setup

# 3b) Telefon eingerichtet? Dann cloudflared holen (damit man Vision anrufen kann)
$envFile = Join-Path $env:USERPROFILE ".vision\.env"
if ((Test-Path $envFile) -and (Select-String -Path $envFile -Pattern "^TWILIO_ACCOUNT_SID=" -Quiet) -and -not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
    Write-Host "  Installiere cloudflared (für Anrufe / for phone calls) …"
    try { winget install -e --id Cloudflare.cloudflared --accept-source-agreements --accept-package-agreements | Out-Null
          Write-Host "  ✓ cloudflared" -ForegroundColor Green } catch { Write-Host "  ! cloudflared: winget install Cloudflare.cloudflared" -ForegroundColor Yellow }
}

# 4) Desktop-Verknüpfung
$desktop = [Environment]::GetFolderPath("Desktop")
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$desktop\Vision.lnk")
$lnk.TargetPath = "$root\.venv\Scripts\pythonw.exe"
$lnk.Arguments = "-m vision desktop"
$lnk.WorkingDirectory = $root
$lnk.Description = "Vision – AI assistant"
$lnk.Save()
Write-Host "  ✓ Desktop-Verknüpfung / desktop shortcut 'Vision'" -ForegroundColor Green

Write-Host "`n  Fertig! / Done! Vision startet / is starting …`n" -ForegroundColor Cyan
Start-Process "$root\.venv\Scripts\pythonw.exe" -ArgumentList "-m vision desktop" -WorkingDirectory $root
