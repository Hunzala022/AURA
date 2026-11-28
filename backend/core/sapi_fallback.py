"""Windows system-voice (SAPI) fallback synthesis.

Zero new dependencies: short PowerShell script driven through -EncodedCommand so
text of any script (Roman-Urdu, quotes, newlines) is passed via a temp file and
never through shell quoting. Used when the neural Kokoro/Piper path is
unavailable so /api/tts and the awake cue never hard-fail.
"""
import base64
import os
import subprocess
import sys
import tempfile

_FEMALE_VOICES = ("Microsoft Zira Desktop", "Microsoft David Desktop")
_MALE_VOICES = ("Microsoft David Desktop", "Microsoft Zira Desktop")

_SCRIPT = r'''
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Speech
$text = [System.IO.File]::ReadAllText($env:AURA_SAPI_TEXT, [System.Text.Encoding]::UTF8)
$names = @($env:AURA_SAPI_VOICES -split ';')
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
foreach ($v in $names) {
  if ([string]::IsNullOrWhiteSpace($v)) { continue }
  try { $s.SelectVoice($v); break } catch {}
}
$s.SetOutputToWaveFile($env:AURA_SAPI_OUT)
$s.Speak($text)
$s.Dispose()
'''


def synthesize(text: str, voice: str = "female", timeout: float = 60.0):
    """Speak `text` through a Windows system voice; return WAV bytes or None."""
    if sys.platform != "win32" or not text or not str(text).strip():
        return None
    names = _MALE_VOICES if str(voice).lower() == "male" else _FEMALE_VOICES
    tmpdir = tempfile.mkdtemp(prefix="aura_sapi_")
    text_path = os.path.join(tmpdir, "text.txt")
    out_path = os.path.join(tmpdir, "out.wav")
    try:
        with open(text_path, "w", encoding="utf-8") as handle:
            handle.write(str(text))
        env = os.environ.copy()
        env["AURA_SAPI_TEXT"] = text_path
        env["AURA_SAPI_OUT"] = out_path
        env["AURA_SAPI_VOICES"] = ";".join(names)
        encoded = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            env=env, timeout=timeout, capture_output=True, creationflags=flags,
        )
        if result.returncode not in (0, 1):
            return None
        if not os.path.exists(out_path):
            return None
        with open(out_path, "rb") as handle:
            data = handle.read()
        if len(data) > 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
            return data
        return None
    except Exception:
        return None
    finally:
        try:
            for p in (text_path, out_path):
                if os.path.exists(p):
                    os.remove(p)
            os.rmdir(tmpdir)
        except Exception:
            pass
