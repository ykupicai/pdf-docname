param(
    [Parameter(Mandatory = $true)]
    [string]$Url,
    [string]$Token = ""
)

$ErrorActionPreference = "Stop"
$Url = $Url.TrimEnd("/")

# 先確認連得到中繼服務
try {
    $health = Invoke-RestMethod -Uri "$Url/health" -TimeoutSec 10
} catch {
    throw "連不到中繼服務：$Url（請確認位址，以及已連上公司網路或 VPN）。$($_.Exception.Message)"
}
if (-not $health.key_configured) { Write-Warning "中繼服務尚未設定 ANTHROPIC_API_KEY，辨識會失敗。" }
if ($health.token_required -and -not $Token) { Write-Warning "此中繼服務要求存取碼，請加上 -Token。" }

$dir = Join-Path $env:LOCALAPPDATA "RightClickDocNumber"
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$cfgPath = Join-Path $dir "config.json"
$cfg = [ordered]@{ relay_url = $Url }
if ($Token) { $cfg["relay_token"] = $Token }
[IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))

Write-Host "已設定辨識中繼服務：$Url"
Write-Host "設定檔：$cfgPath"
Write-Host "之後辨識會走公司中繼服務，不需要在本機設定 ANTHROPIC_API_KEY。"
