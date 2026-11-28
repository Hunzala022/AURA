import os
import stat
import pytest
import pathlib
from agents.os_agent import (
    TOOL_REGISTRY,
    OSAgent,
    write_file,
    read_file,
    read_line,
    file_size,
    delete_file,
    create_folder,
    list_directory,
    copy_file,
    move_file,
    verify_file,
    open_application,
    _validate_path,
)


def test_os_agent_registry():
    """Ensure all 15 production tools are properly exposed in TOOL_REGISTRY."""
    expected_tools = [
        "list_directory", "read_file", "write_file", "delete_file",
        "create_folder", "move_file", "copy_file", "file_size",
        "read_line", "verify_file", "open_application", "type_in_window",
        "read_ui_tree", "click_ui_element", "verify_window"
    ]
    for tool_name in expected_tools:
        assert tool_name in TOOL_REGISTRY, f"Missing tool in registry: {tool_name}"
        assert callable(TOOL_REGISTRY[tool_name])


# ---------------------------------------------------------------------------
# read_ui_tree (P2): numbered actionable UI tree with rects + ids + pruning
# ---------------------------------------------------------------------------

class _FakeRect:
    def __init__(self, l, t, r, b):
        self.left, self.top, self.right, self.bottom = l, t, r, b


class _FakeCtl:
    def __init__(self, name, ctype, rect, offscreen=False, enabled=True, aid=""):
        self.Name = name
        self.ControlTypeName = ctype
        self.BoundingRectangle = rect
        self.IsOffscreen = offscreen
        self.IsEnabled = enabled
        self.AutomationId = aid
        self._clicked = False
        self._invoked = False

    def Exists(self, *a):
        return True

    def GetInvokePattern(self):
        class _Invoke:
            def Invoke(self):
                self.owner._invoked = True
        _Invoke.owner = self
        return _Invoke()

    def Click(self):
        self._clicked = True


class _FakeWin:
    def __init__(self, name="FakeWindow"):
        self.Name = name

    def Control(self, *a, **k):
        return _FakeCtl("post", "ButtonControl", _FakeRect(1, 1, 1, 1))


class _FakeAuto:
    def __init__(self, items):
        self._items = items  # list of (ctl, depth)

    def WalkControl(self, win, maxDepth=4):
        return iter([(c, d) for c, d in self._items if d <= maxDepth])


def _visible_ctl(name, ctype, rect, **kw):
    return _FakeCtl(name, ctype, rect, **kw)


def test_read_ui_tree_numbered_with_rects_and_ids(monkeypatch):
    items = [
        (_visible_ctl("Editor", "EditControl", _FakeRect(10, 20, 300, 400), aid="15"), 1),
        (_visible_ctl("", "ButtonControl", _FakeRect(350, 20, 400, 60), enabled=False, aid="5"), 2),
        (_visible_ctl("Hidden", "ButtonControl", _FakeRect(0, 0, 0, 0)), 2),   # zero-size pruned
        (_visible_ctl("Offscreen", "ButtonControl", _FakeRect(0, 0, 100, 100), offscreen=True), 3),
        (_visible_ctl("Save", "ButtonControl", _FakeRect(350, 80, 420, 120)), 3),
    ]
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: _FakeAuto(items))
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: _FakeWin("Notepad"))

    ok, res = TOOL_REGISTRY["read_ui_tree"]({"window_title": "Notepad"})
    assert ok is True
    assert "UI Tree for 'Notepad'" in res
    assert "#1 [EditControl] 'Editor' Id:15 rect:10,20,300,400 enabled" in res
    assert "#2 [ButtonControl] '<unnamed>' Id:5 rect:350,20,400,60 disabled" in res
    assert "#3 [ButtonControl] 'Save' rect:350,80,420,120 enabled" in res
    # Pruned (hidden/zero-size/offscreen) must not appear
    assert "Hidden" not in res
    assert "Offscreen" not in res
    assert "3 controls listed" in res


def test_read_ui_tree_truncation_respected(monkeypatch):
    items = [(_visible_ctl(f"C{i}", "ButtonControl", _FakeRect(1, 1, 20, 20)), 1) for i in range(250)]
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: _FakeAuto(items))
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: _FakeWin("App"))

    ok, res = TOOL_REGISTRY["read_ui_tree"]({"window_title": "App"})
    assert ok is True
    assert "truncated at 200" in res
    lines = [ln for ln in res.splitlines() if ln.startswith("#")]
    assert len(lines) == 200
    assert lines[-1].startswith("#200")


def test_read_ui_tree_all_offscreen(monkeypatch):
    items = [(_visible_ctl("X", "PaneControl", _FakeRect(0, 0, 50, 50), offscreen=True), 1)]
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: _FakeAuto(items))
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: _FakeWin("App"))

    ok, res = TOOL_REGISTRY["read_ui_tree"]({"window_title": "App"})
    assert ok is True
    assert "No children found" in res


def test_click_ui_element_by_index(monkeypatch):
    editor = _visible_ctl("Editor", "EditControl", _FakeRect(10, 20, 300, 400))
    save = _visible_ctl("Save", "ButtonControl", _FakeRect(350, 20, 400, 60))
    items = [(editor, 1), (save, 2)]
    win = _FakeWin("Notepad")
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: _FakeAuto(items))
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: win)

    # expected_element postcondition must be false initially, then become true
    class _SeqPost:
        def __init__(self):
            self._calls = 0
        def Exists(self, *a):
            self._calls += 1
            return self._calls >= 2  # first call (pre) False, later calls True
    win.Control = lambda *a, **k: _SeqPost()

    ok, res = TOOL_REGISTRY["click_ui_element"](
        {"window_title": "Notepad", "element_index": 1, "expected_element": "dialog"})
    assert ok is True
    assert editor._invoked is True


def test_click_ui_element_by_index_missing(monkeypatch):
    save = _visible_ctl("Save", "ButtonControl", _FakeRect(350, 20, 400, 60))
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: _FakeAuto([(save, 1)]))
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: _FakeWin("App"))

    ok, res = TOOL_REGISTRY["click_ui_element"](
        {"window_title": "App", "element_index": 7, "expected_element": "x"})
    assert ok is False
    assert "not found" in res


# ---------------------------------------------------------------------------
# type_in_window (P3): Unicode-safe clipboard-paste fallback
# ---------------------------------------------------------------------------

class _NoValuePatternCtl:
    """Editable control whose ValuePattern raises — forces the clipboard path."""
    def __init__(self):
        self.clicks = 0

    def Exists(self, *a):
        return True

    def Click(self):
        self.clicks += 1

    def SetFocus(self):
        pass

    def GetValuePattern(self):
        raise Exception("ValuePattern not supported")

    def GetTextPattern(self):
        raise Exception("TextPattern not supported")


class _FakePasteWin:
    def __init__(self, name="Chrome"):
        self.Name = name
        self.ctl = _NoValuePatternCtl()

    def DocumentControl(self):
        return self.ctl

    def EditControl(self):
        return self.ctl

    def Control(self, *a, **k):
        return _NoValuePatternCtl()


class _FakeAuto2:
    def __init__(self):
        self.sent_keys = []
        self.clip_sets = []
        self._walk = []

    def WalkControl(self, win, maxDepth=3):
        return iter([])

    def SetClipboardText(self, text):
        self.clip_sets.append(text)

    def SendKeys(self, keys):
        self.sent_keys.append(keys)

    def GetFocusedControl(self):
        return None


def test_type_in_window_clipboard_paste_fallback(monkeypatch):
    fake_auto = _FakeAuto2()
    win = _FakePasteWin("Chrome - New Tab")
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: fake_auto)
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: win)
    monkeypatch.setattr("agents.os_agent._clipboard_snapshot", lambda: (True, "user-clipboard-data"))

    calls = {"n": 0}
    def fake_read(target):
        # text lands on the 2nd poll
        calls["n"] += 1
        return "سلام رومن اردو" if calls["n"] >= 2 else ""
    monkeypatch.setattr("agents.os_agent._read_control_text", fake_read)

    ok, res = TOOL_REGISTRY["type_in_window"](
        {"window_title": "Chrome - New Tab", "text": "سلام رومن اردو"})
    assert ok is True
    assert "Clipboard-pasted text verified" in res
    assert fake_auto.clip_sets[0] == "سلام رومن اردو"      # our text was set
    assert "^v" in fake_auto.sent_keys                        # Ctrl+V sent
    assert fake_auto.clip_sets[-1] == "user-clipboard-data"   # user clipboard restored
    assert win.ctl.clicks == 1


def test_type_in_window_clipboard_paste_not_landed(monkeypatch):
    fake_auto = _FakeAuto2()
    win = _FakePasteWin("Chrome - New Tab")
    monkeypatch.setattr("agents.os_agent._get_uiautomation", lambda: fake_auto)
    monkeypatch.setattr("agents.os_agent._find_window", lambda t, timeout=3.0: win)
    monkeypatch.setattr("agents.os_agent._clipboard_snapshot", lambda: (True, "user-clipboard-data"))
    monkeypatch.setattr("agents.os_agent._read_control_text", lambda target: "")

    ok, res = TOOL_REGISTRY["type_in_window"](
        {"window_title": "Chrome - New Tab", "text": "never lands"})
    assert ok is False
    assert "Paste verification failed" in res
    # clipboard still restored even on failure
    assert fake_auto.clip_sets[-1] == "user-clipboard-data"


# ---------------------------------------------------------------------------
# click_at_coordinates (P4): coordinate-native SendInput actuator
# ---------------------------------------------------------------------------
import ctypes as _ctypes

from agents.os_agent import _send_mouse_click, _INPUT


def test_click_at_coordinates_validation():
    ok, msg = TOOL_REGISTRY["click_at_coordinates"]({})
    assert ok is False and "x/y" in msg
    ok, msg = TOOL_REGISTRY["click_at_coordinates"]({"x": "abc", "y": 10})
    assert ok is False
    ok, msg = TOOL_REGISTRY["click_at_coordinates"]({"x": 10, "y": 10, "button": "middle"})
    assert ok is False


def test_send_mouse_click_normalizes_absolute(monkeypatch):
    captured = []

    def fake_sendinput(n, p, sz):
        inp = _ctypes.cast(p, _ctypes.POINTER(_INPUT)).contents
        captured.append((inp.mi.dx, inp.mi.dy, inp.mi.dwFlags))
        return n  # all sent

    monkeypatch.setattr("agents.os_agent._virtual_screen_bounds", lambda: (0, 0, 1920, 1080))
    monkeypatch.setattr("agents.os_agent.ctypes.windll.user32.SendInput", fake_sendinput)

    ok, msg = _send_mouse_click(960, 540)
    assert ok is True
    assert len(captured) == 3
    # 960/1920*65535 = 32767.5 -> 32767; 540/1080*65535 = 32767.5 -> 32767
    dx, dy = captured[0][0], captured[0][1]
    assert dx == 32767 and dy == 32767
    # event order: move -> leftdown -> leftup (all absolute)
    from agents.os_agent import (_MOUSEEVENTF_ABSOLUTE, _MOUSEEVENTF_MOVE,
                                 _MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP)
    assert captured[0][2] == _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_MOVE
    assert captured[1][2] == _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_MOVE | _MOUSEEVENTF_LEFTDOWN
    assert captured[2][2] == _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_MOVE | _MOUSEEVENTF_LEFTUP


def test_send_mouse_click_virtual_origin_offset(monkeypatch):
    captured = []

    def fake_sendinput(n, p, sz):
        inp = _ctypes.cast(p, _ctypes.POINTER(_INPUT)).contents
        captured.append((inp.mi.dx, inp.mi.dy))
        return n

    # secondary monitor left of primary: origin (-1920, 0), width 3840 (two 1920 screens)
    monkeypatch.setattr("agents.os_agent._virtual_screen_bounds", lambda: (-1920, 0, 3840, 1080))
    monkeypatch.setattr("agents.os_agent.ctypes.windll.user32.SendInput", fake_sendinput)

    ok, _ = _send_mouse_click(0, 540)  # left edge of the right (primary) monitor
    assert ok is True
    dx, dy = captured[0]
    # (0 - (-1920)) / 3840 * 65535 = 32767.5 -> 32767
    assert dx == 32767 and dy == 32767


def test_click_at_coordinates_move_only(monkeypatch):
    captured = []

    def fake_sendinput(n, p, sz):
        inp = _ctypes.cast(p, _ctypes.POINTER(_INPUT)).contents
        captured.append(inp.mi.dwFlags)
        return n

    monkeypatch.setattr("agents.os_agent._virtual_screen_bounds", lambda: (0, 0, 1920, 1080))
    monkeypatch.setattr("agents.os_agent.ctypes.windll.user32.SendInput", fake_sendinput)

    from agents.os_agent import _MOUSEEVENTF_ABSOLUTE, _MOUSEEVENTF_MOVE
    ok, msg = _send_mouse_click(10, 10, move_only=True)
    assert ok is True
    assert "Moved" in msg
    assert len(captured) == 1
    assert captured[0] == _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_MOVE


def test_atomic_file_write_and_read(tmp_path):
    """Test atomic writing and multi-encoding reading."""
    test_file = str(tmp_path / "subfolder" / "sample.txt")
    content = "A.U.R.A. Production OS Agent Test Content\nLine 2 with Unicode: 🚀"

    # Write file (creates parent dirs automatically)
    ok, msg = write_file({"path": test_file, "content": content})
    assert ok is True
    assert "successfully wrote" in msg.lower()

    # Read back
    ok_read, read_content = read_file({"path": test_file})
    assert ok_read is True
    assert read_content == content


def test_file_size_and_read_line(tmp_path):
    """Test file size check and 1-based line reading."""
    test_file = str(tmp_path / "lines.txt")
    lines = ["First Line", "Second Line", "Third Line"]
    write_file({"path": test_file, "content": "\n".join(lines)})

    # File size
    ok_sz, sz_str = file_size({"path": test_file})
    assert ok_sz is True
    assert int(sz_str) == len("\n".join(lines).encode("utf-8"))

    # Line reading (1-based)
    ok_l1, l1 = read_line({"path": test_file, "number": 1})
    assert ok_l1 is True
    assert l1 == "First Line"

    ok_l2, l2 = read_line({"path": test_file, "number": 2})
    assert ok_l2 is True
    assert l2 == "Second Line"

    # Out of range
    ok_oor, msg_oor = read_line({"path": test_file, "number": 10})
    assert ok_oor is False
    assert "out of range" in msg_oor.lower()

    # 0 or negative
    ok_zero, msg_zero = read_line({"path": test_file, "number": 0})
    assert ok_zero is False
    assert "start at 1" in msg_zero.lower()


def test_encoding_resilience_bom_and_utf16(tmp_path):
    """Test automatic handling of UTF-8-SIG (BOM) and UTF-16 LE encoded files."""
    # 1. UTF-8 with BOM
    bom_file = str(tmp_path / "bom.txt")
    with open(bom_file, "wb") as f:
        f.write(b"\xef\xbb\xbfHello from UTF-8 BOM")
    ok, content = read_file({"path": bom_file})
    assert ok is True
    assert content == "Hello from UTF-8 BOM"

    # 2. UTF-16 LE with BOM (standard Windows PowerShell output)
    utf16_file = str(tmp_path / "utf16.txt")
    with open(utf16_file, "wb") as f:
        f.write("Hello from UTF-16".encode("utf-16"))
    ok, content = read_file({"path": utf16_file})
    assert ok is True
    assert content == "Hello from UTF-16"


def test_binary_file_detection(tmp_path):
    """Test that binary files are detected and rejected from raw text dumping."""
    bin_file = str(tmp_path / "sample.bin")
    with open(bin_file, "wb") as f:
        f.write(b"PNG_HEADER\x00\x01\x02\x03\x00DATA")
    ok, msg = read_file({"path": bin_file})
    assert ok is False
    assert "binary file detected" in msg.lower()


def test_copy_and_move_file(tmp_path):
    """Test copy and move operations with verified post-conditions."""
    src = str(tmp_path / "src.txt")
    dst_copy = str(tmp_path / "copy.txt")
    dst_move = str(tmp_path / "moved.txt")
    write_file({"path": src, "content": "Original Content"})

    # Copy
    ok_cp, msg_cp = copy_file({"source": src, "destination": dst_copy})
    assert ok_cp is True
    assert os.path.exists(src)
    assert os.path.exists(dst_copy)

    # Move
    ok_mv, msg_mv = move_file({"source": dst_copy, "destination": dst_move})
    assert ok_mv is True
    assert not os.path.exists(dst_copy)
    assert os.path.exists(dst_move)


def test_directory_creation_and_listing(tmp_path):
    """Test folder creation and structured listing."""
    folder = str(tmp_path / "new_dir")
    ok_create, _ = create_folder({"path": folder})
    assert ok_create is True
    assert os.path.isdir(folder)

    # Empty list
    ok_list, msg_list = list_directory({"path": folder})
    assert ok_list is True
    assert "empty directory" in msg_list.lower()

    # With files
    write_file({"path": os.path.join(folder, "f1.txt"), "content": "123"})
    create_folder({"path": os.path.join(folder, "sub")})

    ok_list2, msg_list2 = list_directory({"path": folder})
    assert ok_list2 is True
    assert "f1.txt" in msg_list2
    assert "[DIR] sub" in msg_list2


def test_delete_with_readonly_file(tmp_path):
    """Test deleting files even when Windows read-only flag is active."""
    ro_file = str(tmp_path / "readonly.txt")
    write_file({"path": ro_file, "content": "Locked Content"})

    # Set read-only attribute
    os.chmod(ro_file, stat.S_IREAD)

    # delete_file should clear read-only and remove file
    ok_del, _ = delete_file({"path": ro_file})
    assert ok_del is True
    assert not os.path.exists(ro_file)


def test_verify_file(tmp_path):
    """Test verification tool with matching and non-matching contents."""
    fpath = str(tmp_path / "verify.txt")
    write_file({"path": fpath, "content": "Match Me"})

    # Positive match
    ok_v1, msg_v1 = verify_file({"path": fpath, "expected_content": "Match Me"})
    assert ok_v1 is True
    assert "PASSED" in msg_v1

    # Negative match
    ok_v2, msg_v2 = verify_file({"path": fpath, "expected_content": "Wrong"})
    assert ok_v2 is False
    assert "FAILED" in msg_v2

    # Existence only
    ok_v3, msg_v3 = verify_file({"path": fpath})
    assert ok_v3 is True
    assert "PASSED" in msg_v3


def test_path_security_invariants():
    """Test security checks for alternate data streams, null bytes, and reserved device names."""
    # Null byte
    ok, err, _ = _validate_path("folder\0test.txt")
    assert ok is False
    assert "null byte" in err.lower()

    # Alternate Data Stream
    ok, err, _ = _validate_path("C:\\test.txt:hidden_stream")
    assert ok is False
    assert "alternate data stream" in err.lower()

    # Reserved device name
    ok, err, _ = _validate_path("C:\\temp\\NUL.txt")
    assert ok is False
    assert "reserved device name" in err.lower()


def test_open_application_security():
    """Test that open_application strictly rejects command injection metacharacters."""
    bad_commands = [
        "notepad.exe; calc.exe",
        "notepad.exe & whoami",
        "notepad.exe | powershell",
        "notepad.exe `dir`",
        "notepad.exe $ENV:USER",
    ]
    for bad in bad_commands:
        ok, msg = open_application({"app_name": bad})
        assert ok is False
        assert "metacharacters are forbidden" in msg


def test_live_notepad_ui_interaction():
    """Test full desktop interaction lifecycle: launch -> inspect tree -> type -> verify -> close."""
    import subprocess
    import time

    # Teardown any preexisting notepad instances
    subprocess.run(["taskkill", "/F", "/IM", "notepad.exe"], capture_output=True)
    time.sleep(0.5)

    try:
        ok_open, msg_open = open_application({"app_name": "notepad.exe", "window_title": "Notepad"})
        assert ok_open is True

        ok_tree, tree_res = TOOL_REGISTRY["read_ui_tree"]({"window_title": "Notepad"})
        assert ok_tree is True
        assert "UI Tree" in tree_res
        assert "#1 [" in tree_res  # P2: numbered actionable controls
        assert "rect:" in tree_res  # P2: physical rects present

        test_text = "AURA Production OS Specialist Verification"
        ok_type, msg_type = TOOL_REGISTRY["type_in_window"]({"window_title": "Notepad", "text": test_text})
        assert ok_type is True

        ok_ver, msg_ver = TOOL_REGISTRY["verify_window"]({"window_title": "Notepad", "expected_text": test_text})
        assert ok_ver is True
        assert "PASSED" in msg_ver
    finally:
        subprocess.run(["taskkill", "/F", "/IM", "notepad.exe"], capture_output=True)


def test_os_agent_protocol_conformance(tmp_path):
    """
    Formally verify that OSAgent conforms to IOSToolProvider Protocol (PEP 544),
    accepts explicit keyword arguments, and returns structured dictionaries.
    """
    try:
        from contracts.interfaces import IOSToolProvider
    except (ModuleNotFoundError, ImportError):
        import sys
        _root = str(pathlib.Path(__file__).resolve().parent.parent)
        if _root not in sys.path:
            sys.path.insert(0, _root)
        from contracts.interfaces import IOSToolProvider

    agent = OSAgent()
    assert isinstance(agent, IOSToolProvider), "OSAgent must satisfy IOSToolProvider Protocol runtime check"

    # Test explicit keyword arguments and dict returns
    fpath = str(tmp_path / "protocol_test.txt")
    write_res = agent.write_file(path=fpath, content="Contract Verification Line 1\nLine 2")
    assert isinstance(write_res, dict)
    assert write_res["success"] is True
    assert "successfully wrote" in write_res["message"].lower()

    # file_size
    size_res = agent.file_size(path=fpath)
    assert isinstance(size_res, dict)
    assert size_res["success"] is True
    assert size_res["size"] > 0

    # read_line
    line_res = agent.read_line(path=fpath, number=1)
    assert isinstance(line_res, dict)
    assert line_res["success"] is True
    assert line_res["line"] == "Contract Verification Line 1"

    # verify_file
    ver_res = agent.verify_file(path=fpath, expected_content="Contract Verification Line 1\nLine 2")
    assert isinstance(ver_res, dict)
    assert ver_res["success"] is True
    assert ver_res["verified"] is True

    # copy_file
    copy_path = str(tmp_path / "protocol_copy.txt")
    copy_res = agent.copy_file(source=fpath, destination=copy_path)
    assert isinstance(copy_res, dict)
    assert copy_res["success"] is True
    assert os.path.exists(copy_path)

    # move_file
    move_path = str(tmp_path / "protocol_moved.txt")
    move_res = agent.move_file(source=copy_path, destination=move_path)
    assert isinstance(move_res, dict)
    assert move_res["success"] is True
    assert os.path.exists(move_path)
    assert not os.path.exists(copy_path)


