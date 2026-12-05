# AURA CDP helper (Chrome 136+ scoped, honest).
#
# IMPORTANT (Chrome 136+): Chrome now IGNORES --remote-debugging-port on the
# DEFAULT user-data-dir to protect your real logged-in sessions/cookies. That
# means AURA can no longer attach CDP to YOUR normal Chrome profile.
#
# To operate your already-open, logged-in Chrome, the supported path is the
# AURA Chrome MV3 Extension + Native Messaging Host (Phase 2):
#   extensions/aura-chrome-bridge/  +  scripts/install_chrome_bridge.ps1
#
# This script is therefore only an OPTIONAL ISOLATED-PROFILE developer mode:
# it launches a DEDICATED Chrome profile (data\aura_chrome_cdp) with CDP :9222.
# Sign in to your socials ONCE inside that profile (it is separate from your
# normal profile); AURA then reuses this browser instead of its automation one.
#
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\launch_chrome_with_cdp.ps1
$port = 9222
$profileDir = Join-Path $PSScriptRoot '..\data\aura_chrome_cdp'

$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $chrome) { Write-Error "Chrome not found. Install Chrome or set the path."; exit 1 }

# If something already owns :9222, it is ready to attach (verify it is our dedicated profile).
$busy = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
if ($busy) {
    Write-Output "CDP already listening on :$port (pid $($busy.OwningProcess)). AURA will attach (isolated-profile developer mode)."
    exit 0
}

Write-Output "Starting dedicated CDP profile at $profileDir with remote debugging on :$port ..."
New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
Start-Process $chrome -ArgumentList "--remote-debugging-port=$port", "--user-data-dir=$profileDir"
Start-Sleep -Seconds 4

$busy = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
if ($busy) {
    Write-Output "Ready: CDP on :$port (dedicated profile). Sign in to your socials ONCE in this Chrome window."
    Write-Output "Note: to use your NORMAL logged-in Chrome, install the AURA bridge extension instead."
} else {
    Write-Output "Chrome started but :$port is not listening yet - close the new Chrome and re-run, or use the extension bridge."
}
