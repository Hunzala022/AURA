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


