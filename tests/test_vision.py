import base64
import io
import json
import pytest
from PIL import Image, ImageDraw
from agents.vision_agent import (
    TOOL_REGISTRY,
    _find_by_ocr,
    _match_text_similarity,
    _normalize_text,
    vision_locate_element,
)


def _generate_test_image_b64(text: str, pos=(200, 120), size=(600, 300)) -> str:
    """Generate a clean synthetic PNG image in base64 containing the specified text."""
    img = Image.new('RGB', size, color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text(pos, text, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()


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
    # Match via suffix stripping: "Submit Application button" -> "Submit Application"
    found, result_str = _find_by_ocr(b64, 'Submit Application button')
    assert found is True
    data = json.loads(result_str)
    assert data['found'] is True

    # Match via substring: "Submit"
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


def test_vision_locate_element_validation():
    # Missing required parameters must fail gracefully
    success, msg = vision_locate_element({})
    assert success is False
    assert 'Missing window_title or element_description' in msg

    success, msg = vision_locate_element({'window_title': 'TestApp'})
    assert success is False
    assert 'Missing window_title or element_description' in msg
