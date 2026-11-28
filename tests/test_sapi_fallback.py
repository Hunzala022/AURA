import os
import subprocess
import sys

import pytest

from core import sapi_fallback


def _fake_riff():
    header = bytearray(46)
    header[0:4] = b"RIFF"
    header[8:12] = b"WAVE"
    header[20:22] = b"\x01\x00"  # PCM
    header[22:24] = b"\x01\x00"  # mono
    header[24:28] = (22050).to_bytes(4, "little")
    header[34:36] = (16).to_bytes(2, "little")
    return bytes(header)


def test_synthesize_returns_wav(monkeypatch, tmp_path):
    captured = {}

    def fake_run(cmd, **kw):
        captured["cmd"] = cmd
        captured["env"] = kw.get("env", {})
        captured["text"] = open(captured["env"]["AURA_SAPI_TEXT"], encoding="utf-8").read()
        out = _fake_riff()
        with open(captured["env"]["AURA_SAPI_OUT"], "wb") as f:
            f.write(out)
        class _R:
            returncode = 0
        return _R()

    monkeypatch.setattr(sapi_fallback.subprocess, "run", fake_run)
    monkeypatch.setattr(sapi_fallback.sys, "platform", "win32")

    data = sapi_fallback.synthesize("Aura is awake & listening, 'quotes' \"too\"", voice="male")
    assert data == _fake_riff()
    # encoded command (never the raw text) + UTF-8 temp text file
    assert "-EncodedCommand" in captured["cmd"]
    assert "Aura is awake" not in " ".join(captured["cmd"])
    assert captured["text"] == "Aura is awake & listening, 'quotes' \"too\""


def test_synthesize_non_windows_returns_none(monkeypatch):
    monkeypatch.setattr(sapi_fallback.sys, "platform", "linux")
    assert sapi_fallback.synthesize("hello") is None


def test_synthesize_empty_returns_none(monkeypatch):
    monkeypatch.setattr(sapi_fallback.sys, "platform", "win32")
    assert sapi_fallback.synthesize("") is None
    assert sapi_fallback.synthesize("   ") is None
