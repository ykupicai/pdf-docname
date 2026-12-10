$ErrorActionPreference = "SilentlyContinue"

$lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "CopyOfficialDocNumberHotkey.lnk"
Remove-Item -LiteralPath $lnk -Force

Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*hotkey_daemon.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

Write-Host "Removed F8 hotkey (startup shortcut and running daemon)."
