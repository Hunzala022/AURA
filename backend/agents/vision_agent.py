"""Accessibility-first location only. Location success never implies a click."""
import base64
import difflib
import io
import json
from pathlib import Path
import re
import cv2
import numpy as np
import requests
from PIL import Image
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, ValidationError

OLLAMA_API = 'http://localhost:11434'
MODEL_NAME = 'aura-qwen:latest'
_OCR_ENGINE = None
_CANONICAL_TEMPLATES = None


class VisionResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    found: StrictBool
    x: StrictInt | None = None
    y: StrictInt | None = None


def _get_ocr_engine():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR_ENGINE = RapidOCR()
        except Exception:
            _OCR_ENGINE = False
    return _OCR_ENGINE if _OCR_ENGINE is not False else None


def _build_canonical_templates():
    """Synthesize clean, procedural binary templates (28x28) for standard desktop UI icons."""
    icons = {}
    s = 28

    # 1. Close icon (X)
    img_close = np.zeros((s, s), dtype=np.uint8)
    cv2.line(img_close, (6, 6), (21, 21), 255, 2, cv2.LINE_AA)
    cv2.line(img_close, (6, 21), (21, 6), 255, 2, cv2.LINE_AA)
    icons['close'] = img_close

    # 2. Minimize icon (-)
    img_min = np.zeros((s, s), dtype=np.uint8)
    cv2.line(img_min, (6, 14), (21, 14), 255, 2, cv2.LINE_AA)
    icons['minimize'] = img_min

    # 3. Maximize icon (square outline)
    img_max = np.zeros((s, s), dtype=np.uint8)
    cv2.rectangle(img_max, (6, 6), (21, 21), 255, 2)
    icons['maximize'] = img_max

    # 4. Search icon (magnifier)
    img_search = np.zeros((s, s), dtype=np.uint8)
    cv2.circle(img_search, (11, 11), 7, 255, 2, cv2.LINE_AA)
    cv2.line(img_search, (16, 16), (23, 23), 255, 2, cv2.LINE_AA)
    icons['search'] = img_search

    # 5. Hamburger menu (three parallel horizontal bars)
    img_menu = np.zeros((s, s), dtype=np.uint8)
    cv2.line(img_menu, (5, 7), (22, 7), 255, 2)
    cv2.line(img_menu, (5, 14), (22, 14), 255, 2)
    cv2.line(img_menu, (5, 21), (22, 21), 255, 2)
    icons['hamburger'] = img_menu

    # 6. Chevron Down (V)
    img_chev_d = np.zeros((s, s), dtype=np.uint8)
    pts_d = np.array([[7, 10], [14, 18], [21, 10]], np.int32)
    cv2.polylines(img_chev_d, [pts_d], False, 255, 2, cv2.LINE_AA)
    icons['chevron_down'] = img_chev_d

    # 7. Chevron Up (^)
    img_chev_u = np.zeros((s, s), dtype=np.uint8)
    pts_u = np.array([[7, 18], [14, 10], [21, 18]], np.int32)
    cv2.polylines(img_chev_u, [pts_u], False, 255, 2, cv2.LINE_AA)
    icons['chevron_up'] = img_chev_u

    # 8. Chevron Right (>)
    img_chev_r = np.zeros((s, s), dtype=np.uint8)
    pts_r = np.array([[10, 7], [18, 14], [10, 21]], np.int32)
    cv2.polylines(img_chev_r, [pts_r], False, 255, 2, cv2.LINE_AA)
    icons['chevron_right'] = img_chev_r

    # 9. Chevron Left (<)
    img_chev_l = np.zeros((s, s), dtype=np.uint8)
    pts_l = np.array([[18, 7], [10, 14], [18, 21]], np.int32)
    cv2.polylines(img_chev_l, [pts_l], False, 255, 2, cv2.LINE_AA)
    icons['chevron_left'] = img_chev_l

    # 10. Settings (Gear with radiating teeth)
    img_settings = np.zeros((s, s), dtype=np.uint8)
    cv2.circle(img_settings, (14, 14), 6, 255, 2, cv2.LINE_AA)
    cv2.circle(img_settings, (14, 14), 2, 255, -1)
    for angle in [0, 45, 90, 135, 180, 225, 270, 315]:
        rad = np.deg2rad(angle)
        x1 = int(14 + 6 * np.cos(rad))
        y1 = int(14 + 6 * np.sin(rad))
        x2 = int(14 + 10 * np.cos(rad))
        y2 = int(14 + 10 * np.sin(rad))
        cv2.line(img_settings, (x1, y1), (x2, y2), 255, 2, cv2.LINE_AA)
    icons['settings'] = img_settings

    # 11. Refresh (Circle arrow arc)
    img_refresh = np.zeros((s, s), dtype=np.uint8)
    cv2.ellipse(img_refresh, (14, 14), (8, 8), 0, 0, 270, 255, 2, cv2.LINE_AA)
    cv2.line(img_refresh, (14, 6), (11, 2), 255, 2, cv2.LINE_AA)
    cv2.line(img_refresh, (14, 6), (18, 2), 255, 2, cv2.LINE_AA)
    icons['refresh'] = img_refresh

    # 12. Checkmark
    img_check = np.zeros((s, s), dtype=np.uint8)
    pts_c = np.array([[6, 14], [12, 20], [22, 8]], np.int32)
    cv2.polylines(img_check, [pts_c], False, 255, 2, cv2.LINE_AA)
    icons['checkmark'] = img_check

    return icons


def _get_canonical_templates():
    global _CANONICAL_TEMPLATES
    if _CANONICAL_TEMPLATES is None:
        _CANONICAL_TEMPLATES = _build_canonical_templates()
    return _CANONICAL_TEMPLATES


ICON_QUERY_MAP = {
    'close': ['close', 'cross', 'exit', 'dismiss', 'x button', 'close button', 'close window', 'close icon'],
    'minimize': ['minimize', 'minimize button', 'minimize window', 'dash icon', 'minimize icon'],
    'maximize': ['maximize', 'maximize button', 'maximize window', 'restore button', 'window box'],
    'search': ['search', 'search icon', 'search button', 'magnifying glass', 'find icon', 'search bar icon'],
    'hamburger': ['hamburger', 'menu icon', 'menu button', 'hamburger menu', 'navigation menu', 'three bars', 'nav icon'],
    'chevron_down': ['chevron down', 'arrow down', 'dropdown', 'drop down', 'expand arrow', 'down arrow', 'dropdown arrow'],
    'chevron_up': ['chevron up', 'arrow up', 'collapse arrow', 'up arrow'],
    'chevron_right': ['chevron right', 'arrow right', 'forward arrow', 'right arrow', 'next arrow'],
    'chevron_left': ['chevron left', 'arrow left', 'back arrow', 'left arrow', 'previous arrow', 'back button'],
    'settings': ['settings', 'gear', 'gear icon', 'cog', 'preferences', 'settings icon', 'options icon'],
    'refresh': ['refresh', 'reload', 'sync', 'refresh button', 'reload button', 'update icon'],
    'checkmark': ['check', 'checkmark', 'check mark', 'tick', 'checked box', 'checkbox'],
}


def _resolve_template_name(description: str) -> str | None:
    clean = re.sub(r'[\&\_]', '', description).strip().lower()
    for name, aliases in ICON_QUERY_MAP.items():
        for alias in aliases:
            if alias in clean or clean in alias:
                return name
    return None


def _find_by_template(screenshot_b64: str, element_hint: str):
    """Scan screenshot for standard UI icon template using multi-scale normalized cross-correlation."""
    tmpl_name = _resolve_template_name(element_hint)
    if not tmpl_name:
        return False, 'No template match candidate for description'

    templates = _get_canonical_templates()
    tmpl = templates.get(tmpl_name)
    if tmpl is None:
        return False, f'Template {tmpl_name} not available in catalog'

    try:
        raw_bytes = base64.b64decode(screenshot_b64, validate=True)
        with Image.open(io.BytesIO(raw_bytes)) as picture:
            width, height = picture.size
            img_np = np.array(picture.convert('RGB'))

        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        # Invert for light mode matching (dark icons on light bg), and standard for dark mode
        candidates = [255 - gray, gray]
        scales = [1.0, 1.25, 0.85, 1.5, 0.75, 1.75]

        best_v = -1.0
        best_loc = None
        best_scale = 1.0
        early_exit = False

        for cand in candidates:
            for s in scales:
                w, h = int(28 * s), int(28 * s)
                if w >= width or h >= height or w < 8 or h < 8:
                    continue
                resz = cv2.resize(tmpl, (w, h), interpolation=cv2.INTER_LINEAR)
                res = cv2.matchTemplate(cand, resz, cv2.TM_CCOEFF_NORMED)
                _, mv, _, ml = cv2.minMaxLoc(res)
                if mv > best_v:
                    best_v = mv
                    best_loc = ml
                    best_scale = s
                if best_v >= 0.85:
                    early_exit = True
                    break
            if early_exit:
                break

        # Confidence threshold: 0.70 minimum for template match
        if best_v >= 0.70 and best_loc is not None:
            w_scaled = int(28 * best_scale)
            h_scaled = int(28 * best_scale)
            center_x = best_loc[0] + round(w_scaled / 2)
            center_y = best_loc[1] + round(h_scaled / 2)
            center_x = max(0, min(width - 1, center_x))
            center_y = max(0, min(height - 1, center_y))

            match_data = {
                'backend': 'template',
                'found': True,
                'x': center_x,
                'y': center_y,
                'coordinate_space': 'image_pixels',
                'template_matched': tmpl_name,
                'confidence': round(float(best_v), 3),
                'scale': round(float(best_scale), 2),
                'action_executed': False,
            }
            return True, json.dumps(match_data)

        return False, f'Template {tmpl_name} not detected with high confidence (max score: {best_v:.2f})'
    except Exception as e:
        return False, f'Template matching processing error: {e}'


def _find_by_color_heuristic(screenshot_b64, element_hint):
    return _find_by_template(screenshot_b64, element_hint)


def _normalize_text(text: str) -> str:
    return re.sub(r'[\&\_]', '', text).strip().lower()


def _match_text_similarity(target: str, candidate: str) -> float:
    t_clean = _normalize_text(target)
    c_clean = _normalize_text(candidate)
    if not t_clean or not c_clean:
        return 0.0

    t_core = re.sub(r'\b(button|link|menu|tab|icon|input|checkbox|radio|box)\b', '', t_clean).strip()
    if not t_core:
        t_core = t_clean

    if t_core == c_clean or t_clean == c_clean:
        return 1.0
    if t_core in c_clean or c_clean in t_core:
        return 0.9

    t_tokens = set(t_core.split())
    c_tokens = set(c_clean.split())
    if t_tokens and t_tokens.issubset(c_tokens):
        return 0.88

    ratio = difflib.SequenceMatcher(None, t_core, c_clean).ratio()
    return ratio if ratio >= 0.75 else 0.0


def _find_by_ocr(screenshot_b64: str, element_description: str):
    """Scan screenshot for text matching element_description using local ONNX OCR."""
    ocr = _get_ocr_engine()
    if ocr is None:
        return False, 'OCR engine unavailable'
    try:
        raw_bytes = base64.b64decode(screenshot_b64, validate=True)
        with Image.open(io.BytesIO(raw_bytes)) as picture:
            width, height = picture.size
            img_np = np.array(picture.convert('RGB'))

        results, _ = ocr(img_np)
        if not results:
            return False, 'No text detected by OCR'

        best_match = None
        best_score = 0.0

        for box, text, confidence in results:
            try:
                conf = float(confidence)
            except (ValueError, TypeError):
                conf = 0.5
            if conf < 0.4:
                continue

            sim = _match_text_similarity(element_description, text)
            combined_score = (sim * 0.7) + (conf * 0.3)
            if sim >= 0.75 and combined_score > best_score:
                best_score = combined_score
                x_pts = [p[0] for p in box]
                y_pts = [p[1] for p in box]
                center_x = round(sum(x_pts) / len(x_pts))
                center_y = round(sum(y_pts) / len(y_pts))
                center_x = max(0, min(width - 1, center_x))
                center_y = max(0, min(height - 1, center_y))
                best_match = {
                    'backend': 'ocr',
                    'found': True,
                    'x': center_x,
                    'y': center_y,
                    'coordinate_space': 'image_pixels',
                    'text_matched': text,
                    'confidence': round(conf, 3),
                    'action_executed': False,
                }

        if best_match is not None:
            return True, json.dumps(best_match)
        return False, 'No matching text found by OCR'
    except Exception as e:
        return False, f'OCR processing error: {e}'


def _take_screenshot(region=None):
    try:
        import mss
        import mss.tools
        with mss.mss() as sct:
            shot = sct.grab(region if region is not None else sct.monitors[1])
            return base64.b64encode(mss.tools.to_png(shot.rgb, shot.size)).decode()
    except Exception:
        return None


def test_model_vision(screenshot_b64, element_description):
    """Return true only for validated, in-image coordinates with found=true."""
    try:
        with Image.open(io.BytesIO(base64.b64decode(screenshot_b64, validate=True))) as picture:
            width, height = picture.size
        response = requests.post(
            OLLAMA_API + '/api/chat',
            json={
                'model': MODEL_NAME,
                'messages': [{
                    'role': 'user',
                    'content': (
                        f'Locate the center of {element_description!r}. '
                        'Return JSON with found boolean and integer x,y in normalized coordinates from 0 to 1000 '
                        'relative to image width and height. If absent return {"found":false}.'
                    ),
                    'images': [screenshot_b64]
                }],
                'stream': False,
                'think': False,
                'format': VisionResult.model_json_schema(),
                'options': {'temperature': 0.0}
            },
            timeout=60
        )
        response.raise_for_status()
        parsed = VisionResult.model_validate_json(response.json()['message']['content'])
        if not parsed.found:
            return False, 'Element not found'
        if parsed.x is None or parsed.y is None or not (0 <= parsed.x <= 1000 and 0 <= parsed.y <= 1000):
            return False, 'Invalid image coordinates'
        x = round(parsed.x * (width - 1) / 1000)
        y = round(parsed.y * (height - 1) / 1000)
        return True, json.dumps({'backend': 'model', 'found': True, 'x': x, 'y': y, 'coordinate_space': 'image_pixels', 'action_executed': False})
    except requests.Timeout:
        return False, 'Vision backend timeout'
    except requests.RequestException:
        return False, 'Vision backend HTTP/connection error'
    except (ValueError, KeyError, TypeError, OSError, ValidationError):
        return False, 'Invalid vision response or image'


def _is_foreground(handle):
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow() == handle


def _foreground_rectangle(window):
    window.SetActive()
    if not _is_foreground(window.NativeWindowHandle):
        return None
    rectangle = window.BoundingRectangle
    region = {'left': rectangle.left, 'top': rectangle.top, 'width': rectangle.right - rectangle.left, 'height': rectangle.bottom - rectangle.top}
    if not all(type(value) is int for value in region.values()) or region['width'] <= 0 or region['height'] <= 0:
        return None
    return region


def vision_locate_element(parameters):
    title = parameters.get('window_title', '')
    description = parameters.get('element_description', '')
    if not title or not description:
        return False, 'Missing window_title or element_description'
    try:
        import uiautomation as auto
        window = auto.WindowControl(searchDepth=1, Name=title)
        if not window.Exists(3, 1):
            return False, 'Exact target window not found'
        target = window.Control(searchDepth=10, Name=description)
        try:
            accessible = target.Exists(2, 1)
        except Exception:
            accessible = False
        if accessible:
            return True, json.dumps({'backend': 'accessibility', 'found': True, 'element': description, 'action_executed': False})
        region = _foreground_rectangle(window)
        if region is None:
            return False, 'Target window could not be foregrounded'
        screenshot = _take_screenshot(region)
        if not screenshot:
            return False, 'Screenshot unavailable'
        if not _is_foreground(window.NativeWindowHandle):
            return False, 'Target window changed during capture'
    except Exception:
        return False, 'Exact target window unavailable for safe capture'

    # Tier 2: OCR Fallback (Fast local CPU path for text labels)
    ocr_success, ocr_output = _find_by_ocr(screenshot, description)
    if ocr_success:
        located = json.loads(ocr_output)
        located.update(
            window_origin={'x': region['left'], 'y': region['top']},
            screen_x=region['left'] + located['x'],
            screen_y=region['top'] + located['y']
        )
        return True, json.dumps(located)

    # Tier 3: Template & Icon Matcher (Fast multi-scale OpenCV matcher)
    tmpl_success, tmpl_output = _find_by_template(screenshot, description)
    if tmpl_success:
        located = json.loads(tmpl_output)
        located.update(
            window_origin={'x': region['left'], 'y': region['top']},
            screen_x=region['left'] + located['x'],
            screen_y=region['top'] + located['y']
        )
        return True, json.dumps(located)

    # Tier 4: Multimodal VLM Grounding Fallback
    success, output = test_model_vision(screenshot, description)
    if success:
        located = json.loads(output)
        located.update(
            window_origin={'x': region['left'], 'y': region['top']},
            screen_x=region['left'] + located['x'],
            screen_y=region['top'] + located['y']
        )
        return True, json.dumps(located)
    return False, output


def capture_screenshot(parameters):
    try:
        shot = _take_screenshot()
        if not shot:
            return False, 'Screenshot unavailable'
        path = Path(parameters['output_path'])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(shot))
        with Image.open(path) as image:
            image.verify()
        return True, 'Screenshot saved and decoded successfully'
    except Exception:
        return False, 'Screenshot save/verification failed'


TOOL_REGISTRY = {
    'vision_locate_element': vision_locate_element,
    'capture_screenshot': capture_screenshot,
}
