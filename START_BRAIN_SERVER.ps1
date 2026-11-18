# A.U.R.A. Permanent 4B AI Brain Launcher (PowerShell)
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir
$env:PATH = "$ScriptDir\bin;" + $env:PATH

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "  Starting A.U.R.A. Permanent 4B AI Brain (llama-server)" -ForegroundColor Cyan
Write-Host "  Model:       Qwen3.5-4B-UD-Q4_K_XL.gguf" -ForegroundColor Green
Write-Host "  Drafter:     Qwen3.5-4B-DFlash-Q8_0.gguf" -ForegroundColor Green
Write-Host "  Compute:     100% GPU Offload (-ngl 99)" -ForegroundColor Yellow
Write-Host "  Context:     32K (-c 32768, -b 1024, -ub 512, -ctk q4_0, -ctv q4_0)" -ForegroundColor Magenta
Write-Host "  Speculative: DFlash + Ngram-Mod (Draft-N-Max: 8)" -ForegroundColor Cyan
Write-Host "  Reasoning:   Zero Thinking Budget (--reasoning-budget 0)" -ForegroundColor Yellow
Write-Host "  Port:        8080" -ForegroundColor Yellow
Write-Host "========================================================" -ForegroundColor Cyan

& llama-server.exe `
  -m .\models\Qwen3.5-4B-UD-Q4_K_XL.gguf `
  -md .\models\Qwen3.5-4B-DFlash-Q8_0.gguf `
  -ngl 99 -fa on -c 32768 --parallel 1 --cache-reuse 256 `
  -ctk q4_0 -ctv q4_0 -b 1024 -ub 512 `
  --spec-type draft-dflash,ngram-mod --spec-draft-n-max 8 `
  --reasoning-budget 0 `
  --port 8080 --jinja
