# Launch the user's normal Chrome (with your logged-in socials) with the remote
# debugging port AURA attaches to (browser_agent Tier 3). While this Chrome stays
# open with :9222, AURA reuses it instead of launching its own automation Chrome -
# so no login walls. Socials are YOUR normal profile (nothing is altered).
#
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\launch_chrome_with_cdp.ps1
$port = 9222
$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $chrome) { Write-Error "Chrome not found. Install Chrome or set the path."; exit 1 }

# If a Chrome already owns :9222, we are good - just report.
$busy = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
if ($busy) { Write-Output "Chrome CDP already listening on :$port (pid $($busy.OwningProcess)). AURA will attach."; exit 0 }

Write-Output "Starting your Chrome with remote debugging on :$port ..."
Start-Process $chrome -ArgumentList "--remote-debugging-port=$port", "--user-data-dir=$env:LOCALAPPDATA\Google\Chrome\User Data"
Start-Sleep -Seconds 4
$busy = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
if ($busy) { Write-Output "Ready: Chrome CDP on :$port. AURA will now reuse this browser (no login walls)." }
else { Write-Output "Chrome started but :$port is not listening yet - close all Chrome windows except this one and re-run." }
