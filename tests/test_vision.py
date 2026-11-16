import base64
import io
import json
import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw
from agents.vision_agent import (
    TOOL_REGISTRY,
    _find_by_ocr,
    _find_by_template,
    _find_host_monitor,
    _enrich_location_result,
    _init_dpi_awareness,
    _match_text_similarity,
    _normalize_text,
    _resolve_template_name,
    vision_locate_element,
    capture_screenshot,
)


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


def test_vision_registry():
    assert 'capture_screenshot' in TOOL_REGISTRY
    assert 'vision_locate_element' in TOOL_REGISTRY


def test_text_similarity_and_normalization():
    assert _normalize_text('&File_Menu') == 'filemenu'
    assert _match_text_similarity('Save', 'Save') == 1.0
    assert _match_text_similarity('save', 'SAVE') == 1.0
    assert _match_text_similarity('Submit', 'Submit Order') >= 0.9
    assert _match_text_similarity('Submit button', 'Submit') == 1.0
    assert _match_text_similarity('Settings', 'Setting') >= 0.75
    assert _match_text_similarity('NonExistent', 'Cancel') == 0.0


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
        {'left': -1920, 'top': 0, 'width': 3840, 'height': 1080},  # Virtual desktop
        {'left': 0, 'top': 0, 'width': 1920, 'height': 1080},      # Primary monitor
        {'left': -1920, 'top': 0, 'width': 1920, 'height': 1080}, # Left secondary monitor
    ]
    win_rect = {'left': 100, 'top': 150, 'width': 800, 'height': 600}
    idx, mon = _find_host_monitor(win_rect, monitors)
    assert idx == 1
    assert mon['left'] == 0


def test_find_host_monitor_secondary_negative_coords():
    monitors = [
        {'left': -1920, 'top': 0, 'width': 3840, 'height': 1080},  # Virtual desktop
        {'left': 0, 'top': 0, 'width': 1920, 'height': 1080},      # Primary monitor
        {'left': -1920, 'top': 0, 'width': 1920, 'height': 1080}, # Left secondary monitor
    ]
    # Window located on the left secondary monitor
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
    assert enriched['screen_x'] == -1250  # -1500 + 250
    assert enriched['screen_y'] == 250    # 100 + 150
    assert 'monitor_index' in enriched


def test_dpi_awareness_init():
    _init_dpi_awareness()
    from agents.vision_agent import _DPI_INITIALIZED
    assert _DPI_INITIALIZED is True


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
