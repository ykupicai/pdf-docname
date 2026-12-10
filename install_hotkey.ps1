$ErrorActionPreference = "Stop"

$toolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$daemon = Join-Path $toolDir "hotkey_daemon.py"
$pythonw = (Get-Command pythonw.exe -ErrorAction Stop).Source
$startup = [Environment]::GetFolderPath("Startup")
$lnk = Join-Path $startup "CopyOfficialDocNumberHotkey.lnk"

$shell = New-Object -ComObject WScript.Shell
$sc = $shell.CreateShortcut($lnk)
$sc.TargetPath = $pythonw
$sc.Arguments = "`"$daemon`""
$sc.WorkingDirectory = $toolDir
$sc.Description = "F8 copy official document file name"
$sc.Save()
Write-Host "Startup shortcut: $lnk"

# 立即啟動（已在執行時，程式會因 mutex 自行結束）
Start-Process -FilePath $pythonw -ArgumentList "`"$daemon`"" -WorkingDirectory $toolDir
Write-Host "Hotkey daemon started. Select a PDF/JPG/PNG in File Explorer and press F8."
