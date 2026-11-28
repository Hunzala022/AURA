import pytest

from core import deep_tier


@pytest.fixture(autouse=True)
def _quiet_trace(monkeypatch):
    monkeypatch.setattr("core.deep_tier.record_decision", lambda *a, **k: None)


class TestRouteTier:
    def test_simple_stays_hot(self):
        assert deep_tier.route_tier("open notepad") == "hot"
        assert deep_tier.route_tier("type hello in notepad") == "hot"

    def test_brief_knowledge_question_stays_hot(self):
        assert deep_tier.route_tier("research the market for smart home devices") == "hot"

    def test_complex_multi_step_escalates(self):
        prompt = ("Research the smart home market, then compare the top 5 options, "
                  "write a summary report, and send it to John before 5pm")
        assert deep_tier.route_tier(prompt) == "deep"

    def test_urdu_staged_task_escalates(self):
        prompt = ("pehle market research karo, phir top options compare karo, "
                  "uske baad report likho, se phir John ko message bhejo")
        assert deep_tier.route_tier(prompt) == "deep"


class TestPlanWithDeep:
    def test_disabled_returns_none(self, monkeypatch):
        monkeypatch.setattr(deep_tier, "DEEP_ENABLED", False)
        assert deep_tier.plan_with_deep([], None, "open notepad", "") is None

    def test_hot_route_returns_none(self, monkeypatch):
        monkeypatch.setattr(deep_tier, "DEEP_ENABLED", True)
        monkeypatch.setattr(deep_tier, "route_tier", lambda *a, **k: "hot")
        assert deep_tier.plan_with_deep([], None, "anything", "") is None

    def test_deep_route_delegates(self, monkeypatch):
        monkeypatch.setattr(deep_tier, "DEEP_ENABLED", True)
        monkeypatch.setattr(deep_tier, "route_tier", lambda *a, **k: "deep")
        monkeypatch.setattr(deep_tier, "deep_infer", lambda messages, schema=None: {"decision": "EXECUTE"})
        result = deep_tier.plan_with_deep([{"role": "user", "content": "x"}], {"t": "o"}, "big task", "")
        assert result == {"decision": "EXECUTE"}

    def test_deep_failure_falls_back_to_none(self, monkeypatch):
        monkeypatch.setattr(deep_tier, "DEEP_ENABLED", True)
        monkeypatch.setattr(deep_tier, "route_tier", lambda *a, **k: "deep")
        def boom(messages, schema=None):
            raise RuntimeError("deep tier down")
        monkeypatch.setattr(deep_tier, "deep_infer", boom)
        assert deep_tier.plan_with_deep([], None, "big task", "") is None


class TestSerialization:
    def test_deep_infer_never_overlaps_hot(self, monkeypatch):
        deep_tier._HOT_ACTIVE[0] = 1
        try:
            with pytest.raises(RuntimeError):
                deep_tier.deep_infer([], None)
        finally:
            deep_tier._HOT_ACTIVE[0] = 0

    def test_set_hot_active_counter(self):
        deep_tier.set_hot_active(True)
        assert deep_tier._HOT_ACTIVE[0] == 1
        deep_tier.set_hot_active(False)
        assert deep_tier._HOT_ACTIVE[0] == 0

    def test_deep_available_false_without_server(self):
        assert deep_tier.deep_available(0.2) is False

    def test_status_shape(self):
        s = deep_tier.status()
        assert s["enabled"] in (True, False)
        assert "available" in s and "model_ok" in s and "reason" in s


class TestEnsureServer:
    def test_refuses_when_ram_low(self, monkeypatch):
        monkeypatch.setattr(deep_tier, "DEEP_MIN_RAM_GB", 6)
        monkeypatch.setattr(deep_tier, "_free_ram_gb", lambda: 3.0)
        monkeypatch.setattr(deep_tier, "deep_available", lambda t=0.4: False)
        assert deep_tier.ensure_deep_server() is False
        assert "low-ram" in deep_tier._state["reason"]

    def test_refuses_when_binary_missing(self, monkeypatch):
        monkeypatch.setattr(deep_tier, "DEEP_MIN_RAM_GB", 1)
        monkeypatch.setattr(deep_tier, "_free_ram_gb", lambda: 12.0)
        monkeypatch.setattr(deep_tier, "deep_available", lambda t=0.4: False)
        monkeypatch.setattr(deep_tier, "_wait_healthy", lambda s: False)
        monkeypatch.setattr(deep_tier, "_process", {"popen": None, "since": None})
        monkeypatch.setattr(deep_tier, "_last_used", {"t": 0.0})
        # Nonexistent binary path
        monkeypatch.setattr(deep_tier, "REPO_ROOT", __import__("pathlib").Path("Z:\\definitely_missing"))
        assert deep_tier.ensure_deep_server() is False
        assert "missing" in deep_tier._state["reason"]

    def test_launch_command_builds_correct_flags(self, monkeypatch):
        """The :8081 deep server must be CPU-only, small-context, serialized."""
        from pathlib import Path
        import tempfile
        root = Path(tempfile.mkdtemp())
        (root / "bin").mkdir()
        (root / "bin" / "llama-server.exe").write_bytes(b"MZ")
        (root / "models").mkdir()
        fake_model = root / "models" / "deep.gguf"
        fake_model.write_bytes(b"x")
        monkeypatch.setattr(deep_tier, "REPO_ROOT", root)
        monkeypatch.setattr(deep_tier, "DEEP_MODEL", str(fake_model))
        monkeypatch.setattr(deep_tier, "DEEP_MIN_RAM_GB", 1)
        monkeypatch.setattr(deep_tier, "_free_ram_gb", lambda: 20.0)
        monkeypatch.setattr(deep_tier, "deep_available", lambda t=0.4: False)
        monkeypatch.setattr(deep_tier, "_last_used", {"t": 0.0})
        calls = {}
        def fake_popen(cmd, **kw):
            calls["cmd"] = cmd
            class _P:
                def poll(self): return None
            return _P()
        monkeypatch.setattr(deep_tier.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(deep_tier, "_wait_healthy", lambda s: True)
        assert deep_tier.ensure_deep_server() is True
        cmd = calls["cmd"]
        assert "-ngl" in cmd and "0" == cmd[cmd.index("-ngl") + 1]
        assert "-c" in cmd and "4096" == cmd[cmd.index("-c") + 1]
        assert fake_model.name in " ".join(cmd)
        assert "8081" in " ".join(cmd) or "8081" in deep_tier.DEEP_URL
        deep_tier.stop_deep_server()
