$ErrorActionPreference = "Stop"

$toolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$runner = Join-Path $toolDir "run_copy_doc_number.ps1"

if (-not (Test-Path $runner)) {
    throw "Runner script was not found: $runner"
}

$menuText = -join ([int[]](35079,35069,20844,25991,27284,21517) | ForEach-Object { [char]$_ })
$command = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$runner`" `"%1`""

foreach ($ext in ".pdf", ".jpg", ".jpeg", ".png") {
    $key = "HKCU:\Software\Classes\SystemFileAssociations\$ext\shell\CopyOfficialDocNumber"
    $cmdKey = Join-Path $key "command"

    New-Item -Path $key -Force | Out-Null
    New-ItemProperty -Path $key -Name "MUIVerb" -Value $menuText -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $key -Name "Icon" -Value "shell32.dll,134" -PropertyType String -Force | Out-Null
    New-Item -Path $cmdKey -Force | Out-Null
    Set-Item -Path $cmdKey -Value $command
    Write-Host "Installed context menu item for $ext"
}

Write-Host "If it does not appear immediately, restart File Explorer or sign in again."
