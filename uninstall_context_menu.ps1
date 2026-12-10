$ErrorActionPreference = "SilentlyContinue"

foreach ($ext in ".pdf", ".jpg", ".jpeg", ".png") {
    $key = "HKCU:\Software\Classes\SystemFileAssociations\$ext\shell\CopyOfficialDocNumber"
    Remove-Item -Path $key -Recurse -Force
}

Write-Host "Removed context menu items."
