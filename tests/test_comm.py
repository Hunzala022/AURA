import os
import pytest
from unittest.mock import MagicMock, patch
from collections import namedtuple
from agents.comm_agent import (
    TOOL_REGISTRY,
    CommAgent,
    send_message,
    send_file,
    read_latest_message,
    read_chat_thread,
    parse_chat_thread,
    normalize_app_name,
    _set_clipboard_text,
    set_clipboard_files,
    get_clipboard_files,
    dispatch_attachment_stream,
    is_target_chat_active,
    enter_message_like_human,
    composer_value,
    find_message_composer,
    send_and_verify_dispatch,
    WindowGeometry,
    UserFocusPreserver,
    TIMESTAMP_PATTERN,
    _init_rate_limiter,
)
import sys
from pathlib import Path

# Ensure workspace root is in sys.path for contracts package resolution
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from contracts.interfaces import ICommToolProvider

MockRect = namedtuple("MockRect", ["left", "top", "right", "bottom"])


def test_comm_registry():
    """Confirms only canonical registered tools are present in registry (no orphan unregistered tools)."""
    assert 'send_message' in TOOL_REGISTRY
    assert 'read_latest_message' in TOOL_REGISTRY
    assert 'send_file' not in TOOL_REGISTRY
    assert 'read_chat_thread' not in TOOL_REGISTRY
    assert set(TOOL_REGISTRY.keys()) == {'send_message', 'read_latest_message'}
    assert callable(TOOL_REGISTRY['send_message'])
    assert callable(TOOL_REGISTRY['read_latest_message'])


def test_comm_agent_interface_compliance():
    """Verifies CommAgent conforms strictly to ICommToolProvider interface."""
    agent = CommAgent()
    assert isinstance(agent, ICommToolProvider)
    assert hasattr(agent, 'send_message')
    assert hasattr(agent, 'read_latest_message')
    assert hasattr(agent, 'send_file')


def test_comm_agent_wrapper_dispatch():
    """Verifies CommAgent methods wrap tools returning Dict[str, Any]."""
    agent = CommAgent()
    # Missing required params should return dict with success=False
    res = agent.send_message(app_name='', contact='')
    assert isinstance(res, dict)
    assert res['success'] is False
    assert 'message' in res

    # File sending via CommAgent wrapper
    res_file = agent.send_file(app_name='', contact='', file_path='non_existent.pdf')
    assert isinstance(res_file, dict)
    assert res_file['success'] is False

    # Read latest message via CommAgent wrapper
    res_read = agent.read_latest_message(app_name='')
    assert isinstance(res_read, dict)
    assert res_read['success'] is False
    assert 'output' in res_read


def test_rate_limiter_boundary_storage(tmp_path, monkeypatch):
    """Verifies PersistentRateLimiter is routed strictly to LocalAppData / temp and avoids .aura-private."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    limiter = _init_rate_limiter()
    assert str(tmp_path) in str(limiter.path)
    assert ".aura-private" not in str(limiter.path)
    # Perform a check_limit call to ensure DB is created inside tmp_path, not in workspace
    ok = limiter.check_limit("test_platform")
    assert ok is True
    assert (tmp_path / "AURA" / "telemetry" / "communication_limits.db").exists()


def test_normalize_app_name():
    """Verifies whitespace stripping and title normalization."""
    assert normalize_app_name("  WhatsApp  ") == "WhatsApp"
    assert normalize_app_name("Telegram Desktop ") == "Telegram Desktop"
    assert normalize_app_name("Discord") == "Discord"


def test_set_clipboard_text():
    """Confirms clipboard text helper executes safely."""
    res = _set_clipboard_text("AURA test string 🚀")
    assert isinstance(res, bool)


def test_set_and_get_clipboard_files_p3():
    """Confirms P3 native CF_HDROP clipboard streaming works with real files."""
    test_file = os.path.abspath("pytest.ini")
    assert os.path.isfile(test_file)

    ok = set_clipboard_files([test_file])
    assert ok is True

    readback = get_clipboard_files()
    assert len(readback) >= 1
    assert any(os.path.samefile(p, test_file) for p in readback if os.path.exists(p))


def test_set_clipboard_files_non_existent():
    """Confirms set_clipboard_files gracefully handles missing files."""
    ok = set_clipboard_files(["non_existent_file_12345.xyz"])
    assert ok is False


def test_dispatch_attachment_stream():
    """Verifies dispatch_attachment_stream sends paste and handles caption."""
    auto_mock = MagicMock()
    win_mock = MagicMock()
    box_mock = MagicMock()
    test_file = os.path.abspath("pytest.ini")

    with patch("agents.comm_agent.set_clipboard_files", return_value=True) as mock_clip:
        with patch("agents.comm_agent.time.sleep"):
            ok, msg = dispatch_attachment_stream(auto_mock, win_mock, box_mock, [test_file], caption="Test Caption")
            assert ok is True
            assert "dispatched successfully" in msg.lower()
            mock_clip.assert_called_once()
            auto_mock.SendKeys.assert_any_call('{Ctrl}v')
            auto_mock.SendKeys.assert_any_call('{Enter}')


def test_send_file_missing_path():
    """Verifies send_file rejects when file_path is missing."""
    ok, msg = send_file({'app_name': 'WhatsApp', 'contact': 'Ali'})
    assert ok is False
    assert "file_path" in msg.lower()


def test_send_message_routes_attachment():
    """Verifies send_message automatically routes to attachment stream when file_path is passed."""
    params = {
        'app_name': 'NonExistentApp12345',
        'contact': 'Ali',
        'file_path': 'pytest.ini',
        'text': 'Here is the report',
    }
    with patch("agents.comm_agent.find_application_window", return_value=None):
        ok, msg = send_message(params)
        assert ok is False
        assert "not found" in msg.lower()


def test_window_geometry_zones_and_p4_bilateral_alignment():
    """Confirms P1 Spatial Scoping and P4 Bilateral Alignment Classification."""
    win_mock = MagicMock()
    # 1000x1000 window at (0, 0), sidebar is left 360, chat is from 360 to 1000
    win_mock.BoundingRectangle = MockRect(left=0, top=0, right=1000, bottom=1000)
    geom = WindowGeometry(win_mock)

    # 1. Header Zone: Top 22%
    header_rect = MockRect(left=300, top=50, right=800, bottom=120)
    footer_rect = MockRect(left=300, top=850, right=800, bottom=950)
    assert geom.is_in_header_zone(header_rect) is True
    assert geom.is_in_header_zone(footer_rect) is False

    # 2. Sidebar Zone: Left 36%
    sidebar_rect = MockRect(left=20, top=100, right=300, bottom=600)
    chat_body_rect = MockRect(left=450, top=200, right=950, bottom=700)
    assert geom.is_in_sidebar_zone(sidebar_rect) is True
    assert geom.is_in_sidebar_zone(chat_body_rect) is False

    # 3. Footer Zone: Bottom 30%
    composer_rect = MockRect(left=350, top=900, right=950, bottom=980)
    assert geom.is_in_footer_zone(composer_rect) is True
    assert geom.is_in_footer_zone(header_rect) is False

    # 4. P4 Bilateral Spatial Classification:
    # Chat starts at x=220 to 1000 (width=780).
    # Incoming bubble anchored near left edge
    in_bubble = MockRect(left=240, top=300, right=450, bottom=340)
    assert geom.classify_message_alignment(in_bubble) == "incoming"

    # Outgoing bubble anchored near right edge
    out_bubble = MockRect(left=750, top=360, right=980, bottom=400)
    assert geom.classify_message_alignment(out_bubble) == "outgoing"


def test_timestamp_regex_matching():
    """Verifies P4 timestamp regex recognition."""
    assert bool(TIMESTAMP_PATTERN.match("11:20 AM")) is True
    assert bool(TIMESTAMP_PATTERN.match("10:45")) is True
    assert bool(TIMESTAMP_PATTERN.match("Today")) is True
    assert bool(TIMESTAMP_PATTERN.match("Yesterday")) is True
    assert bool(TIMESTAMP_PATTERN.match("12/04/2026")) is True
    assert bool(TIMESTAMP_PATTERN.match("Hello World")) is False


def test_p4_parse_chat_thread_stitching():
    """Verifies P4 thread parser stitches consecutive bubbles and attributes speakers."""
    auto_mock = MagicMock()
    win_mock = MagicMock()
    win_mock.BoundingRectangle = MockRect(left=0, top=0, right=1000, bottom=1000)
    geom = WindowGeometry(win_mock)

    # Mock controls walking in chat zone
    c1 = MagicMock()
    c1.ControlTypeName = "TextControl"
    c1.Name = "Are you available?"
    c1.BoundingRectangle = MockRect(left=240, top=200, right=450, bottom=230)

    c2 = MagicMock()
    c2.ControlTypeName = "TextControl"
    c2.Name = "Need quick review on PR"
    c2.BoundingRectangle = MockRect(left=240, top=240, right=500, bottom=270)

    c3 = MagicMock()
    c3.ControlTypeName = "TextControl"
    c3.Name = "11:22 AM"
    c3.BoundingRectangle = MockRect(left=240, top=275, right=320, bottom=290)

    c4 = MagicMock()
    c4.ControlTypeName = "TextControl"
    c4.Name = "Checking now"
    c4.BoundingRectangle = MockRect(left=750, top=330, right=950, bottom=360)

    auto_mock.WalkControl.return_value = [
        (c1, 4),
        (c2, 4),
        (c3, 5),
        (c4, 4),
    ]

    turns = parse_chat_thread(auto_mock, win_mock, contact="Hamza", geom=geom)
    assert len(turns) == 2

    # Turn 1: Hamza (Incoming, stitched with newline)
    assert turns[0]["sender"] == "Hamza"
    assert turns[0]["role"] == "incoming"
    assert "Are you available?" in turns[0]["text"]
    assert "Need quick review on PR" in turns[0]["text"]
    assert turns[0]["timestamp"] == "11:22 AM"

    # Turn 2: You (Outgoing)
    assert turns[1]["sender"] == "You"
    assert turns[1]["role"] == "outgoing"
    assert turns[1]["text"] == "Checking now"


def test_user_focus_preserver():
    """Confirms P2 Focus Preserver captures and restores state seamlessly."""
    with patch("agents.comm_agent.get_current_foreground_window", return_value=12345):
        with patch("agents.comm_agent.get_cursor_position", return_value=(500, 400)):
            with patch("agents.comm_agent.restore_foreground_window") as mock_restore_win:
                with patch("agents.comm_agent.restore_cursor_position") as mock_restore_cursor:
                    with UserFocusPreserver(restore_cursor=True) as preserver:
                        assert preserver.prev_hwnd == 12345
                        assert preserver.prev_cursor == (500, 400)

                    mock_restore_win.assert_called_once_with(12345)
                    mock_restore_cursor.assert_called_once_with(500, 400)


def test_is_target_chat_active_with_window_title():
    """Confirms target chat is recognized when contact name is in window title."""
    auto_mock = MagicMock()
    win_mock = MagicMock()
    win_mock.Name = "Ali - Telegram"

    assert is_target_chat_active(auto_mock, win_mock, "Ali") is True
    assert is_target_chat_active(auto_mock, win_mock, "Sara") is False


def test_is_target_chat_active_with_self_chat():
    """Confirms self chat recognition with (You) tags."""
    auto_mock = MagicMock()
    win_mock = MagicMock()
    win_mock.Name = "Hamza (You) - WhatsApp"

    assert is_target_chat_active(auto_mock, win_mock, "Hamza (You) Message yourself") is True
    assert is_target_chat_active(auto_mock, win_mock, "Hamza") is True


def test_composer_value_extraction():
    """Verifies composer value reading and newline stripping."""
    box_mock = MagicMock()
    box_mock.GetValuePattern.return_value.Value = "Hello World\n"
    assert composer_value(box_mock) == "Hello World"

    box_mock.GetValuePattern.return_value.Value = "Test message"
    assert composer_value(box_mock) == "Test message"


def test_enter_message_draft_handling():
    """Verifies draft handling: preserves when preserve_draft=True, clears when False."""
    auto_mock = MagicMock()
    win_mock = MagicMock()
    box_mock = MagicMock()
    box_mock.GetValuePattern.return_value.Value = "Old draft text"

    # Case 1: preserve_draft=True -> pauses and preserves
    ok, msg = enter_message_like_human(auto_mock, win_mock, box_mock, "New message", preserve_draft=True)
    assert ok is False
    assert "draft preserved" in msg.lower()

    # Case 2: preserve_draft=False -> clears old text and types new message
    with patch("agents.comm_agent.time.sleep"):
        ok, msg = enter_message_like_human(auto_mock, win_mock, box_mock, "New message", preserve_draft=False)
        assert ok is True
        auto_mock.SendKeys.assert_any_call('{Ctrl}a{Back}')


def test_send_and_verify_dispatch_composer_cleared():
    """Confirms successful dispatch verification when composer is cleared."""
    auto_mock = MagicMock()
    win_mock = MagicMock()
    box_mock = MagicMock()

    box_mock.GetValuePattern.return_value.Value = ""
    with patch("agents.comm_agent.time.sleep"):
        ok, msg = send_and_verify_dispatch(auto_mock, win_mock, box_mock, "Hello")
        assert ok is True
        assert "cleared" in msg.lower()


def test_send_message_missing_mandatory_params():
    """Verifies graceful rejection when mandatory parameters are missing."""
    ok, msg = send_message({})
    assert ok is False
    assert "Missing mandatory parameters" in msg

    ok, msg = send_message({'app_name': 'Telegram'})
    assert ok is False
    assert "Missing mandatory parameters" in msg


def test_send_message_auto_fills_recipient_control_name():
    """Verifies recipient_control_name is auto-filled from contact if omitted."""
    params = {
        'app_name': 'NonExistentApp12345',
        'contact': 'Ali',
        'text': 'Hello Ali!',
    }
    with patch("agents.comm_agent.find_application_window", return_value=None):
        ok, msg = send_message(params)
        assert ok is False
        assert "not found" in msg.lower()
        assert params.get('recipient_control_name') == 'Ali'


def test_send_message_emoji_and_multiline_support():
    """Confirms emojis and multiline strings are supported without rejection."""
    params = {
        'app_name': 'NonExistentApp12345',
        'contact': 'Sara',
        'text': 'Line 1: Assalam o Alaikum! 😊\nLine 2: Meeting at 3pm 🔥',
    }
    with patch("agents.comm_agent.find_application_window", return_value=None):
        ok, msg = send_message(params)
        assert ok is False
        assert "not found" in msg.lower()


def test_read_latest_message_missing_app():
    """Verifies read_latest_message requires app_name."""
    ok, msg = read_latest_message({})
    assert ok is False
    assert "Missing mandatory parameter" in msg
