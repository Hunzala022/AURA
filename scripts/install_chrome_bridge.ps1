# Installs the AURA Chrome Bridge native-messaging host for the current user.
# Run as the same user that runs Chrome:
#   pwsh -ExecutionPolicy Bypass -File scripts\install_chrome_bridge.ps1
#
# Then load the extension once manually:
#   chrome://extensions -> enable "Developer mode" -> "Load unpacked" ->
#   select the  extensions\aura-chrome-bridge  folder.
$ErrorActionPreference = 'Stop'

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$manifestDir = Join-Path $root 'extensions\aura-chrome-bridge\host'
$hostManifest = Join-Path $manifestDir 'com.aura.chrome_bridge.json'

if (-not (Test-Path $hostManifest)) {
    throw "Native host manifest not found: $hostManifest"
}

$regPath = 'HKCU:\Software\Google\Chrome\NativeMessagingHosts\com.aura.chrome_bridge'
if (Test-Path $regPath) {
    Remove-Item -Path $regPath -Force
}
New-Item -Path $regPath -Force | Out-Null
Set-ItemProperty -Path $regPath -Name '(Default)' -Value $hostManifest

Write-Host "[OK] Native host registered:"
Write-Host "     $regPath -> $hostManifest"
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1) Load the extension once:" 
Write-Host "     chrome://extensions  -> Developer mode ON -> Load unpacked ->"
Write-Host "     $($manifestDir | Split-Path -Parent)"
Write-Host "     Fixed extension id:  dfjmggagaphfohhclcdlenlcjfgnobla"
Write-Host "  2) Verify the host via the health endpoint (daemon must not be running):"
Write-Host "     Invoke-RestMethod http://127.0.0.1:8766/health"
Write-Host ""
Write-Host "If enterprise policy blocks native messaging, add 'com.aura.chrome_bridge'"
Write-Host "to the 'NativeMessagingHosts' allowlist in your Chrome policy."
