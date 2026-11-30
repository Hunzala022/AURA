@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "PATH=%~dp0bin;%PATH%"

REM Hardware-scoped for RTX 3060 Laptop GPU (6,144 MiB total / ~5,995 MiB WDDM usable VRAM):
REM - Profile 1 (Text High-Speed): Qwen3.5-4B-UD-Q4_K_XL (2,777.20 MiB) + DFlash-Q8_0 (653.39 MiB)
REM   at -c 12288 (~5,755 MiB total desktop+model VRAM, ~240 MiB free; ~139 t/s eval).
REM - Profile 2 (VLM Multimodal): Drops DFlash-Q8_0 & --spec-draft-n-max 8 (-700..750 MiB VRAM) and
REM   lowers -c 12288 -> -c 8192 (-100..200 MiB VRAM), freeing ~1,040-1,190 MiB VRAM so
REM   mmproj-Qwen3.5-4B-Q8_0.gguf (349.90 MiB + ~150-350 MiB ViT buffers = ~500-700 MiB) fits
REM   within 6,144 MiB using zero-VRAM --spec-type ngram-mod and --image-max-tokens 1024.
REM   Set AURA_MMPROJ_CPU=1 to append --no-mmproj-offload (0 MiB extra VRAM).
REM   Set AURA_ENABLE_VISION=0 to force Profile 1 even if an mmproj GGUF is present.

set "VISION_MODE=%AURA_ENABLE_VISION%"
if "%VISION_MODE%"=="" set "VISION_MODE=auto"

set "MMPROJ_FILE="
if /i "%VISION_MODE%"=="0" goto :profile_select
if /i "%VISION_MODE%"=="false" goto :profile_select
if /i "%VISION_MODE%"=="off" goto :profile_select

for %%F in (".\models\*mmproj*Q8_0*.gguf") do (
    if not defined MMPROJ_FILE (
        echo %%~nxF | findstr /i "F32" >nul || set "MMPROJ_FILE=.\models\%%~nxF"
    )
)
if not defined MMPROJ_FILE (
    for %%F in (".\models\*mmproj*F16*.gguf" ".\models\*mmproj*BF16*.gguf") do (
        if not defined MMPROJ_FILE (
            echo %%~nxF | findstr /i "F32" >nul || set "MMPROJ_FILE=.\models\%%~nxF"
        )
    )
)
if not defined MMPROJ_FILE (
    for %%F in (".\models\*mmproj*.gguf") do (
        if not defined MMPROJ_FILE (
            echo %%~nxF | findstr /i "F32" >nul || set "MMPROJ_FILE=.\models\%%~nxF"
        )
    )
)

:profile_select
if defined MMPROJ_FILE goto :profile_vlm

if /i "%VISION_MODE%"=="1" echo [WARN] AURA_ENABLE_VISION=1 requested, but no *mmproj*.gguf found in .\models\. Using Profile 1.
if /i "%VISION_MODE%"=="true" echo [WARN] AURA_ENABLE_VISION=true requested, but no *mmproj*.gguf found in .\models\. Using Profile 1.

echo ========================================================
echo   Starting A.U.R.A. Permanent 4B AI Brain (llama-server)
echo   Profile:    Profile 1 - Text High-Speed
echo   Model:      Qwen3.5-4B-UD-Q4_K_XL.gguf
echo   Drafter:    Qwen3.5-4B-DFlash-Q8_0.gguf
echo   Compute:    100%% GPU Offload (-ngl 99)
echo   Context:    12K (-c 12288, -b 1024, -ub 512, -ctk q4_0, -ctv q4_0)
echo   Speculative: DFlash + Ngram-Mod (Draft-N-Max: 8)
echo   Reasoning:  Zero Thinking Budget (--reasoning-budget 0)
echo   Port:       8080
echo ========================================================

llama-server.exe ^
  -m .\models\Qwen3.5-4B-UD-Q4_K_XL.gguf ^
  -md .\models\Qwen3.5-4B-DFlash-Q8_0.gguf ^
  -ngl 99 -fa on -c 12288 --parallel 1 --cache-reuse 256 ^
  -ctk q4_0 -ctv q4_0 -b 1024 -ub 512 ^
  --spec-type draft-dflash,ngram-mod --spec-draft-n-max 8 ^
  --reasoning-budget 0 ^
  --port 8080 --jinja
goto :done

:profile_vlm
set "MMPROJ_EXTRA="
if "%AURA_MMPROJ_CPU%"=="1" set "MMPROJ_EXTRA=--no-mmproj-offload"

echo ========================================================
echo   Starting A.U.R.A. Permanent 4B AI Brain (llama-server)
echo   Profile:    Profile 2 - Multimodal VLM (6 GB VRAM-Safe)
echo   Model:      Qwen3.5-4B-UD-Q4_K_XL.gguf
echo   Vision:     %MMPROJ_FILE% (--image-max-tokens 1024)
if "%AURA_MMPROJ_CPU%"=="1" (
echo   Projector:  CPU Mode (--no-mmproj-offload)
) else (
echo   Projector:  GPU Offloaded (DFlash dropped to fit 6 GB VRAM)
)
echo   Context:    8K (-c 8192, -b 1024, -ub 512, -ctk q4_0, -ctv q4_0)
echo   Speculative: Ngram-Mod (zero-VRAM)
echo   Reasoning:  Zero Thinking Budget (--reasoning-budget 0)
echo   Port:       8080
echo ========================================================

llama-server.exe ^
  -m .\models\Qwen3.5-4B-UD-Q4_K_XL.gguf ^
  --mmproj "%MMPROJ_FILE%" ^
  -ngl 99 -fa on -c 8192 --parallel 1 --cache-reuse 256 ^
  -ctk q4_0 -ctv q4_0 -b 1024 -ub 512 ^
  --spec-type ngram-mod ^
  --image-max-tokens 1024 ^
  %MMPROJ_EXTRA% ^
  --reasoning-budget 0 ^
  --port 8080 --jinja

:done
pause
