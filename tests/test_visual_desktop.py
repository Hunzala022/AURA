"""Phase 3: Computer Interaction Engine — pure-logic unit tests.

These tests exercise the Set-of-Mark pipeline logic (region merge/dedup,
annotation encoding, diff classification, SoM JSON schema) WITHOUT a real
screen, VLM or desktop. Windows-only OS actuators are not invoked here.
"""
import base64
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / 'backend'
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from agents.visual_desktop_agent import (  # noqa: E402
    merge_mark_regions,
    annotate_screenshot,
    classify_change,
    _rect_center,
    _point_in_rect,
    _som_query_model,
    SOM_ACTIONS,
)


def test_rect_center_and_point_in_rect():
    r = {'left': 10, 'top': 20, 'width': 30, 'height': 40, 'cx': 25, 'cy': 40}
    assert _rect_center(r) == (25, 40)
    assert _point_in_rect(25, 40, r) is True
    assert _point_in_rect(5, 40, r) is False


def test_merge_mark_regions_dedups_ocr_inside_uia():
    uia = [
        {'left': 100, 'top': 100, 'width': 100, 'height': 40, 'name': 'Send', 'label': 'Send [Button]'},
        {'left': 300, 'top': 300, 'width': 80, 'height': 30, 'name': 'Cancel', 'label': 'Cancel [Button]'},
    ]
    ocr = [
        {'left': 110, 'top': 105, 'width': 40, 'height': 20, 'text': 'Send'},   # inside 'Send' UIA -> dropped
        {'left': 500, 'top': 200, 'width': 90, 'height': 30, 'text': 'Search'},
        {'left': 900, 'top': 400, 'width': 120, 'height': 24, 'text': 'LinkedIn'},
    ]
    marks = merge_mark_regions(uia, ocr, max_marks=50)
    # 2 UIA + 2 OCR (the inner one dropped)
    assert len(marks) == 4
    ids = [m.id for m in marks]
    assert ids == [1, 2, 3, 4]
    assert [m.source for m in marks][0] == 'uia'
    assert any(m.label == 'Search' and m.source == 'ocr' for m in marks)
    assert any(m.label == 'Send [Button]' and m.source == 'uia' for m in marks)
    # rects carry centers
    send = next(m for m in marks if m.label.startswith('Send'))
    assert send.rect['cx'] == 150 and send.rect['cy'] == 120


def test_merge_mark_regions_honors_max_marks():
    uia = [{'left': i * 50, 'top': 0, 'width': 20, 'height': 20, 'name': f'B{i}', 'label': f'B{i}'} for i in range(10)]
    marks = merge_mark_regions(uia, [], max_marks=4)
    assert len(marks) == 4


def test_annotate_screenshot_returns_valid_png():
    img = np.zeros((400, 640, 3), dtype=np.uint8)
    from agents.visual_desktop_agent import SomMark
    marks = [
        SomMark(id=1, label='Send', source='uia', rect={'left': 100, 'top': 100, 'width': 80, 'height': 30, 'cx': 140, 'cy': 115}),
        SomMark(id=2, label='Search', source='ocr', rect={'left': 300, 'top': 200, 'width': 90, 'height': 30, 'cx': 345, 'cy': 215}),
    ]
    b64 = annotate_screenshot(img, marks)
    raw = base64.b64decode(b64)
    assert raw[:8] == b'\x89PNG\r\n\x1a\n'
    # downscaling: 640x400 is below 1280, so dimensions preserved
    from PIL import Image
    import io
    with Image.open(io.BytesIO(raw)) as png:
        assert png.size == (640, 400)


def test_annotate_downscales_large_screenshots():
    img = np.zeros((1600, 2560, 3), dtype=np.uint8)
    from agents.visual_desktop_agent import SomMark
    marks = [SomMark(id=1, label='x', source='uia', rect={'left': 0, 'top': 0, 'width': 50, 'height': 20, 'cx': 25, 'cy': 10})]
    b64 = annotate_screenshot(img, marks)
    from PIL import Image
    import io
    with Image.open(io.BytesIO(base64.b64decode(b64))) as png:
        assert max(png.size) <= 1280


def test_classify_change_mapping():
    assert classify_change({'change_type': 'LOCAL_CHANGE'}) == 'OBSERVED_CHANGE'
    assert classify_change({'change_type': 'MODAL_OR_PAGE_CHANGE'}) == 'OBSERVED_CHANGE'
    assert classify_change({'change_type': 'NO_CHANGE'}) == 'NO_CHANGE'
    assert classify_change(None) == 'NO_CHANGE'


def test_som_query_schema_roundtrip():
    Model = _som_query_model()
    good = Model.model_validate_json('{"action":"click","mark_id":14,"text":"hello","reason":"r","expected_change":"c"}')
    assert good.action == 'click' and good.mark_id == 14
    Model.model_validate_json('{"action":"done"}')
    Model.model_validate_json('{"action":"blocked","reason":"login wall"}')
    # Permissive at the schema level (StrictStr); the allowed action set is
    # enforced in VisualDesktopAgent._query_som / SOM_ACTIONS.
    assert SOM_ACTIONS >= {'click', 'type', 'keypress', 'scroll', 'done', 'blocked'}


def test_som_action_vocabulary():
    assert SOM_ACTIONS == {'click', 'type', 'keypress', 'scroll', 'done', 'blocked'}
