import base64
import io
import json
import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw
from agents.vision_agent import (
    TOOL_REGISTRY,
    VisionAgent,
    _find_by_ocr,
    _find_by_template,
    _find_host_monitor,
    _enrich_location_result,
    _init_dpi_awareness,
    _match_text_similarity,
    _normalize_text,
    _resolve_template_name,
    compute_visual_diff,
    verify_visual_state,
    vision_locate_element,
    capture_screenshot,
)
from contracts.interfaces import IVisionToolProvider


def _generate_test_image_b64(text: str, pos=(200, 120), size=(600, 300)) -> str:
    """Generate a clean synthetic PNG image in base64 containing the specified text."""
    img = Image.new('RGB', size, color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text(pos, text, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()


def _generate_icon_canvas_b64(icon_type: str, pos=(400, 150), bg_color=245, fg_color=30, size=(600, 300)) -> str:
    """Generate a synthetic canvas with a specific drawn icon."""
    canvas = np.ones((size[1], size[0]), dtype=np.uint8) * np.uint8(bg_color)
    x, y = pos
    if icon_type == 'close':
        cv2.line(canvas, (x, y), (x + 16, y + 16), fg_color, 2, cv2.LINE_AA)
        cv2.line(canvas, (x, y + 16), (x + 16, y), fg_color, 2, cv2.LINE_AA)
    elif icon_type == 'search':
        cv2.circle(canvas, (x + 8, y + 8), 6, fg_color, 2, cv2.LINE_AA)
        cv2.line(canvas, (x + 12, y + 12), (x + 18, y + 18), fg_color, 2, cv2.LINE_AA)
    elif icon_type == 'hamburger':
        cv2.line(canvas, (x, y + 3), (x + 18, y + 3), fg_color, 2)
        cv2.line(canvas, (x, y + 9), (x + 18, y + 9), fg_color, 2)
        cv2.line(canvas, (x, y + 15), (x + 18, y + 15), fg_color, 2)

    _, png_bytes = cv2.imencode('.png', canvas)
    return base64.b64encode(png_bytes.tobytes()).decode()


def _mat_to_b64(mat: np.ndarray) -> str:
    _, png_bytes = cv2.imencode('.png', mat)
    return base64.b64encode(png_bytes.tobytes()).decode()


def test_vision_registry():
    assert 'capture_screenshot' in TOOL_REGISTRY
    assert 'vision_locate_element' in TOOL_REGISTRY
    assert len(TOOL_REGISTRY) == 2
    assert 'verify_visual_state' not in TOOL_REGISTRY


def test_vision_agent_protocol_conformance():
    agent = VisionAgent()
    assert isinstance(agent, IVisionToolProvider)
    res = agent.vision_locate_element('', '')
    assert res['found'] is False
    res_snap = agent.capture_screenshot('')
    assert res_snap['success'] is False
    res_diff = agent.verify_visual_state('')
    assert res_diff['verified'] is False


def test_text_similarity_and_normalization():
    assert _normalize_text('&File_Menu') == 'filemenu'
    assert _match_text_similarity('Save', 'Save') == 1.0
    assert _match_text_similarity('save', 'SAVE') == 1.0
    assert _match_text_similarity('Submit', 'Submit Order') >= 0.9
    assert _match_text_similarity('Submit button', 'Submit') == 1.0
    assert _match_text_similarity('Settings', 'Setting') >= 0.75
    assert _match_text_similarity('NonExistent', 'Cancel') == 0.0


def test_text_similarity_vs01_single_letter_no_false_match():
    """VS-01: a lone 'S' inside a fabricated element name must never score a match.
    Short real labels (OK/New/Yes) still resolve via whole-word membership."""
    assert _match_text_similarity('QuantumTeleportNonExistent999 button', 'S') == 0.0
    assert _match_text_similarity('QuantumTeleportNonExistent999 button', 's') == 0.0
    assert _match_text_similarity('QuantumTeleportNonExistent999 button', 'x') == 0.0
    assert _match_text_similarity('OK button', 'OK') >= 0.9
    assert _match_text_similarity('New button', 'New') >= 0.9
    assert _match_text_similarity('Yes', 'Yes') == 1.0


def test_ocr_exact_match():
    b64 = _generate_test_image_b64('Save Changes')
    found, result_str = _find_by_ocr(b64, 'Save Changes')
    assert found is True
    data = json.loads(result_str)
    assert data['backend'] == 'ocr'
    assert data['found'] is True
    assert data['text_matched'] == 'Save Changes'
    assert data['action_executed'] is False
    assert 180 <= data['x'] <= 350
    assert 100 <= data['y'] <= 160


def test_ocr_partial_and_role_suffix_matching():
    b64 = _generate_test_image_b64('Submit Application')
    found, result_str = _find_by_ocr(b64, 'Submit Application button')
    assert found is True
    data = json.loads(result_str)
    assert data['found'] is True

    found_sub, result_sub = _find_by_ocr(b64, 'Submit')
    assert found_sub is True
    sub_data = json.loads(result_sub)
    assert sub_data['found'] is True


def test_ocr_element_not_found():
    b64 = _generate_test_image_b64('Welcome Screen')
    found, msg = _find_by_ocr(b64, 'Delete Account')
    assert found is False
    assert 'No matching text found' in msg


def test_ocr_vs01_no_false_match_on_fabricated_element():
    """VS-01: OCR must fail honestly for a fabricated element name even when the
    window contains unrelated words (and stray single letters)."""
    b64 = _generate_test_image_b64('Save Changes Welcome Settings')
    found, msg = _find_by_ocr(b64, 'QuantumTeleportNonExistent999 button')
    assert found is False
    assert 'No matching text found' in msg


def test_ocr_corrupt_payload_graceful_handling():
    found, msg = _find_by_ocr('invalid_base64_payload!@#$', 'Save')
    assert found is False
    assert 'OCR processing error' in msg


def test_template_name_resolver():
    assert _resolve_template_name('close button') == 'close'
    assert _resolve_template_name('click the exit window cross') == 'close'
    assert _resolve_template_name('magnifying glass') == 'search'
    assert _resolve_template_name('search icon') == 'search'
    assert _resolve_template_name('gear icon') == 'settings'
    assert _resolve_template_name('hamburger menu') == 'hamburger'
    assert _resolve_template_name('dropdown arrow') == 'chevron_down'
    assert _resolve_template_name('check mark') == 'checkmark'
    assert _resolve_template_name('Some Random Text') is None


def test_template_match_light_mode_close_icon():
    b64 = _generate_icon_canvas_b64('close', pos=(400, 150), bg_color=245, fg_color=30)
    found, result_str = _find_by_template(b64, 'close button')
    assert found is True
    data = json.loads(result_str)
    assert data['backend'] == 'template'
    assert data['found'] is True
    assert data['template_matched'] == 'close'
    assert data['action_executed'] is False
    assert 400 <= data['x'] <= 420
    assert 150 <= data['y'] <= 170
    assert data['confidence'] >= 0.75


def test_template_match_dark_mode_search_icon():
    b64 = _generate_icon_canvas_b64('search', pos=(200, 100), bg_color=30, fg_color=230)
    found, result_str = _find_by_template(b64, 'search icon')
    assert found is True
    data = json.loads(result_str)
    assert data['backend'] == 'template'
    assert data['found'] is True
    assert data['template_matched'] == 'search'
    assert 200 <= data['x'] <= 225
    assert 100 <= data['y'] <= 125
    assert data['confidence'] >= 0.75


def test_template_not_found_on_unrelated_image():
    b64 = _generate_test_image_b64('Welcome to Dashboard')
    found, msg = _find_by_template(b64, 'close button')
    assert found is False
    assert 'not detected with high confidence' in msg


def test_template_no_candidate_description():
    b64 = _generate_test_image_b64('Dashboard')
    found, msg = _find_by_template(b64, 'totally random target label')
    assert found is False
    assert 'No template match candidate' in msg


def test_find_host_monitor_primary():
    monitors = [
        {'left': -1920, 'top': 0, 'width': 3840, 'height': 1080},
        {'left': 0, 'top': 0, 'width': 1920, 'height': 1080},
        {'left': -1920, 'top': 0, 'width': 1920, 'height': 1080},
    ]
    win_rect = {'left': 100, 'top': 150, 'width': 800, 'height': 600}
    idx, mon = _find_host_monitor(win_rect, monitors)
    assert idx == 1
    assert mon['left'] == 0


def test_find_host_monitor_secondary_negative_coords():
    monitors = [
        {'left': -1920, 'top': 0, 'width': 3840, 'height': 1080},
        {'left': 0, 'top': 0, 'width': 1920, 'height': 1080},
        {'left': -1920, 'top': 0, 'width': 1920, 'height': 1080},
    ]
    win_rect = {'left': -1500, 'top': 100, 'width': 800, 'height': 600}
    idx, mon = _find_host_monitor(win_rect, monitors)
    assert idx == 2
    assert mon['left'] == -1920


def test_enrich_location_result_math():
    located = {
        'backend': 'ocr',
        'found': True,
        'x': 250,
        'y': 150,
        'coordinate_space': 'image_pixels',
    }
    region = {'left': -1500, 'top': 100, 'width': 800, 'height': 600}
    enriched = _enrich_location_result(located, region)

    assert enriched['window_origin'] == {'x': -1500, 'y': 100}
    assert enriched['screen_x'] == -1250
    assert enriched['screen_y'] == 250
    assert 'monitor_index' in enriched


def test_dpi_awareness_init():
    _init_dpi_awareness()
    from agents.vision_agent import _DPI_INITIALIZED
    assert _DPI_INITIALIZED is True


def test_visual_diff_identical_canvas():
    canvas = np.ones((300, 500, 3), dtype=np.uint8) * 235
    cv2.putText(canvas, 'Dashboard', (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    diff = compute_visual_diff(canvas, canvas)

    assert diff['changed'] is False
    assert diff['change_type'] == 'NO_CHANGE'
    assert diff['similarity_score'] >= 0.999
    assert diff['boxes_count'] == 0


def test_visual_diff_local_button_change():
    pre = np.ones((300, 500, 3), dtype=np.uint8) * 235
    cv2.putText(pre, 'Submit', (100, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)

    # Post state has a focus/active highlight box
    post = pre.copy()
    cv2.rectangle(post, (90, 70), (220, 120), (0, 160, 255), 3)

    diff = compute_visual_diff(pre, post)
    assert diff['changed'] is True
    assert diff['change_type'] == 'LOCAL_CHANGE'
    assert diff['boxes_count'] >= 1
    box = diff['bounding_boxes'][0]
    assert 80 <= box['x'] <= 100
    assert 60 <= box['y'] <= 80


def test_visual_diff_modal_popup():
    pre = np.ones((400, 600, 3), dtype=np.uint8) * 240
    cv2.putText(pre, 'Main Screen Content', (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (30, 30, 30), 2)

    # Large modal dialog opens covering 50% of screen
    post = pre.copy()
    cv2.rectangle(post, (80, 80), (520, 350), (40, 40, 40), -1)
    cv2.putText(post, 'Confirm Action Dialog', (120, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (250, 250, 250), 2)

    diff = compute_visual_diff(pre, post)
    assert diff['changed'] is True
    assert diff['change_type'] == 'MODAL_OR_PAGE_CHANGE'
    assert diff['similarity_score'] < 0.90
    assert diff['changed_area_percentage'] > 15.0


def test_verify_visual_state_tool():
    img_a = np.ones((200, 300, 3), dtype=np.uint8) * 240
    b64_a = _mat_to_b64(img_a)

    img_b = img_a.copy()
    cv2.rectangle(img_b, (50, 50), (90, 90), (0, 200, 0), -1)
    b64_b = _mat_to_b64(img_b)

    # Verify local change expectation
    success, res_str = verify_visual_state({
        'pre_screenshot': b64_a,
        'post_screenshot': b64_b,
        'expected_change': 'local'
    })
    assert success is True
    res = json.loads(res_str)
    assert res['changed'] is True
    assert res['action_verified'] is True

    # Verify none expectation on identical images
    success, res_none = verify_visual_state({
        'pre_screenshot': b64_a,
        'post_screenshot': b64_a,
        'expected_change': 'none'
    })
    assert success is True
    assert json.loads(res_none)['action_verified'] is True


def test_verify_visual_state_validation():
    success, msg = verify_visual_state({})
    assert success is False
    assert 'Missing pre_screenshot parameter' in msg

    success, msg = verify_visual_state({'pre_screenshot': 'corrupt_b64!@#'})
    assert success is False
    assert 'Failed to decode pre_screenshot payload' in msg


def test_capture_screenshot_validation():
    success, msg = capture_screenshot({})
    assert success is False
    assert 'Missing output_path parameter' in msg


def test_vision_locate_element_validation():
    success, msg = vision_locate_element({})
    assert success is False
    assert 'Missing window_title or element_description' in msg

    success, msg = vision_locate_element({'window_title': 'TestApp'})
    assert success is False
    assert 'Missing window_title or element_description' in msg


# ---------------------------------------------------------------------------
# P7 Phase A: accessibility path returns physical rect + center; OCR is cached
# ---------------------------------------------------------------------------
import sys
import json as _json
import agents.vision_agent as _va


class _Rect:
    def __init__(self, l, t, r, b):
        self.left, self.top, self.right, self.bottom = l, t, r, b


class _Target:
    def __init__(self, accessible=True):
        self.accessible = accessible
        self.rect = _Rect(100, 200, 300, 400)

    def Exists(self, *a):
        return self.accessible

    @property
    def BoundingRectangle(self):
        return self.rect


class _Win:
    def __init__(self, target):
        self.target = target

    def Exists(self, *a):
        return True

    def Control(self, *a, **k):
        return self.target

    @property
    def NativeWindowHandle(self):
        return 7


class _FakeUIA:
    def WindowControl(self, *a, **k):
        return _Win(_Target(accessible=True))


class _FakeUIA_NoAccessibility:
    def WindowControl(self, *a, **k):
        return _Win(_Target(accessible=False))


def test_locate_returns_physical_rect_on_accessibility(monkeypatch):
    monkeypatch.setitem(sys.modules, "uiautomation", _FakeUIA())
    ok, out = vision_locate_element({"window_title": "Win", "element_description": "Save"})
    assert ok is True
    data = _json.loads(out)
    assert data["backend"] == "accessibility"
    assert data["found"] is True
    assert data["rect"] == {"left": 100, "top": 200, "right": 300, "bottom": 400}
    assert data["screen_x"] == 200 and data["screen_y"] == 300


def test_locate_ocr_cached_same_region(monkeypatch):
    monkeypatch.setitem(sys.modules, "uiautomation", _FakeUIA_NoAccessibility())
    _va._OCR_CACHE.clear()
    monkeypatch.setattr(_va, "_foreground_rectangle", lambda window: {"left": 0, "top": 0, "width": 500, "height": 300})
    monkeypatch.setattr(_va, "_take_screenshot", lambda region=None, monitor_index=None: "b64-here")
    monkeypatch.setattr(_va, "_is_foreground", lambda h: True)
    calls = {"n": 0}
    def fake_ocr(screenshot, description):
        calls["n"] += 1
        return True, _json.dumps({"backend": "ocr", "found": True, "x": 15, "y": 25,
                                  "coordinate_space": "image_pixels", "action_executed": False})
    monkeypatch.setattr(_va, "_find_by_ocr", fake_ocr)

    ok1, out1 = vision_locate_element({"window_title": "Win", "element_description": "Submit"})
    ok2, out2 = vision_locate_element({"window_title": "Win", "element_description": "Submit"})
    assert ok1 and ok2
    assert calls["n"] == 1  # second call served from cache
    data = _json.loads(out1)
    assert data["screen_x"] == 15 and data["screen_y"] == 25
    assert data["backend"] == "ocr"
