param(
    [Parameter(Mandatory = $true)]
    [string]$Path   # relay.env 的完整路徑（可為網路磁碟或 UNC 路徑）
)

$ErrorActionPreference = "Stop"

# 金鑰以隱藏方式輸入，不會顯示在畫面或留在指令歷史
$s = Read-Host "貼上 Anthropic 金鑰後按 Enter（畫面不會顯示）" -AsSecureString
$k = [Net.NetworkCredential]::new("", $s).Password

if ($k.Length -lt 40 -or -not $k.StartsWith("sk-ant-")) {
    throw "輸入的內容不像 Anthropic 金鑰（長度 $($k.Length)），沒有寫入任何東西。"
}

[IO.File]::WriteAllText($Path, "ANTHROPIC_API_KEY=$k`n", (New-Object Text.UTF8Encoding $false))
Write-Host "已寫入 $Path（金鑰長度 $($k.Length)）"
Write-Host "注意：Docker 只在建立容器時讀取 relay.env，請重建容器（docker rm -f 後再 docker run）才會生效。"
$k = $null
$s = $null
