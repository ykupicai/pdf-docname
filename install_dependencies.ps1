$ErrorActionPreference = "Stop"

$toolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$requirements = Join-Path $toolDir "requirements.txt"

$python = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $python) {
    throw "Python was not found. Please install Python or add python.exe to PATH."
}

& $python.Source -m pip install -r $requirements
