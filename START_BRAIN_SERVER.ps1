<#
.SYNOPSIS
  A.U.R.A. Permanent 4B AI Brain Launcher (PowerShell)
.DESCRIPTION
  Hardware-scoped for RTX 3060 Laptop GPU (6,144 MiB total / ~5,995 MiB WDDM usable VRAM):
    - Profile 1 (Text High-Speed): Qwen3.5-4B-UD-Q4_K_XL (2,777.20 MiB) + DFlash-Q8_0 (653.39 MiB)
      at -c 12288 (~5,755 MiB total desktop+model VRAM, ~240 MiB free; ~139 t/s eval).
    - Profile 2 (VLM Multimodal): Drops DFlash-Q8_0 & --spec-draft-n-max 8 (-700..750 MiB VRAM) and
      lowers -c 12288 -> -c 8192 (-100..200 MiB VRAM), freeing ~1,040-1,190 MiB VRAM so
      mmproj-Qwen3.5-4B-Q8_0.gguf (349.90 MiB + ~150-350 MiB ViT buffers = ~500-700 MiB) fits
      within 6,144 MiB using zero-VRAM --spec-type ngram-mod and --image-max-tokens 1024.
      Use -CpuVision or AURA_MMPROJ_CPU=1 to add --no-mmproj-offload (0 MiB extra VRAM).
#>
param(
    [string]$EnableVision = $(if ($env:AURA_ENABLE_VISION) { $env:AURA_ENABLE_VISION } else { "auto" }),
    [switch]$CpuVision
)

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir
$env:PATH = "$ScriptDir\bin;" + $env:PATH

$VisionMode = ($EnableVision | Out-String).Trim().ToLower()
if (-not $VisionMode) { $VisionMode = "auto" }
$UseCpuMmproj = $CpuVision.IsPresent -or ($env:AURA_MMPROJ_CPU -eq "1")

function Find-MmprojFile {
    param([string]$ModelsDir)
    if (-not (Test-Path $ModelsDir)) { return $null }
    $patterns = @("*mmproj*Q8_0*.gguf", "*mmproj*F16*.gguf", "*mmproj*BF16*.gguf", "*mmproj*.gguf")
    foreach ($pat in $patterns) {
        $match = Get-ChildItem -Path $ModelsDir -Filter $pat -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notlike "*F32*" } |
            Select-Object -First 1
        if ($match) { return ".\models\" + $match.Name }
    }
    return $null
}

$MmprojFile = $null
if ($VisionMode -notin @("0", "false", "off", "no")) {
    $MmprojFile = Find-MmprojFile -ModelsDir (Join-Path $ScriptDir "models")
    if (-not $MmprojFile -and $VisionMode -in @("1", "true", "on", "yes")) {
        Write-Warning "AURA_ENABLE_VISION=1 requested, but no compatible *mmproj*.gguf was found in .\models\. Falling back to Profile 1 (text-only)."
    }
}

$UseVisionProfile = [bool]$MmprojFile

Write-Host "========================================================" -ForegroundColor Cyan
Write-Host "  Starting A.U.R.A. Permanent 4B AI Brain (llama-server)" -ForegroundColor Cyan
Write-Host "  Model:       Qwen3.5-4B-UD-Q4_K_XL.gguf" -ForegroundColor Green

if ($UseVisionProfile) {
    Write-Host "  Profile:     Profile 2 — Multimodal VLM (6 GB VRAM-Safe)" -ForegroundColor Green
    Write-Host "  Vision:      $MmprojFile (--image-max-tokens 1024)" -ForegroundColor Green
    if ($UseCpuMmproj) {
        Write-Host "  Projector:   CPU Offload Disabled (--no-mmproj-offload)" -ForegroundColor Yellow
    } else {
        Write-Host "  Projector:   GPU Offloaded (DFlash dropped to fit 6 GB VRAM)" -ForegroundColor Yellow
    }
    Write-Host "  Context:     8K (-c 8192, -b 1024, -ub 512, -ctk q4_0, -ctv q4_0)" -ForegroundColor Magenta
    Write-Host "  Speculative: Ngram-Mod (zero-VRAM)" -ForegroundColor Cyan
} else {
    Write-Host "  Profile:     Profile 1 — Text High-Speed" -ForegroundColor Green
    Write-Host "  Drafter:     Qwen3.5-4B-DFlash-Q8_0.gguf" -ForegroundColor Green
    Write-Host "  Compute:     100% GPU Offload (-ngl 99)" -ForegroundColor Yellow
    Write-Host "  Context:     12K (-c 12288, -b 1024, -ub 512, -ctk q4_0, -ctv q4_0)" -ForegroundColor Magenta
    Write-Host "  Speculative: DFlash + Ngram-Mod (Draft-N-Max: 8)" -ForegroundColor Cyan
}

Write-Host "  Reasoning:   Zero Thinking Budget (--reasoning-budget 0)" -ForegroundColor Yellow
Write-Host "  Port:        8080" -ForegroundColor Yellow
Write-Host "========================================================" -ForegroundColor Cyan

if ($UseVisionProfile) {
    $ArgsList = @(
        "-m", ".\models\Qwen3.5-4B-UD-Q4_K_XL.gguf",
        "--mmproj", $MmprojFile,
        "-ngl", "99", "-fa", "on", "-c", "8192", "--parallel", "1", "--cache-reuse", "256",
        "-ctk", "q4_0", "-ctv", "q4_0", "-b", "1024", "-ub", "512",
        "--spec-type", "ngram-mod",
        "--image-max-tokens", "1024",
        "--reasoning-budget", "0",
        "--port", "8080", "--jinja"
    )
    if ($UseCpuMmproj) {
        $ArgsList += "--no-mmproj-offload"
    }
    & llama-server.exe @ArgsList
} else {
    & llama-server.exe `
      -m .\models\Qwen3.5-4B-UD-Q4_K_XL.gguf `
      -md .\models\Qwen3.5-4B-DFlash-Q8_0.gguf `
      -ngl 99 -fa on -c 12288 --parallel 1 --cache-reuse 256 `
      -ctk q4_0 -ctv q4_0 -b 1024 -ub 512 `
      --spec-type draft-dflash,ngram-mod --spec-draft-n-max 8 `
      --reasoning-budget 0 `
      --port 8080 --jinja
}
