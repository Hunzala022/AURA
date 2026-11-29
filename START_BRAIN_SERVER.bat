@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0bin;%PATH%"

echo ========================================================
echo   Starting A.U.R.A. Permanent 4B AI Brain (llama-server)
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

pause
