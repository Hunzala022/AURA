"""Accessibility-first location only. Location success never implies a click."""
import base64
import difflib
import io
import json
import os
from pathlib import Path
import re
import time
import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, ValidationError

from core import inference

OLLAMA_API = os.getenv('OLLAMA_API', inference.AURA_INFERENCE_URL)

# Unified model tag binding to avoid multi-model VRAM OOM on RTX 3060 (5.2GB cap)
UNIFIED_MODEL_NAME = inference.MODEL_NAME

MODEL_NAME = os.getenv('AURA_VISION_MODEL', os.getenv('AURA_MODEL_NAME', UNIFIED_MODEL_NAME))

# VLM grounding supports dynamic auto-detection from llama-server /props
# (`modalities.vision == true` when --mmproj is loaded) with AURA_VLM_GROUNDING
# env override ('auto' | '1' | '0').
def is_vlm_grounding_enabled() -> bool:
    """Return True when local VLM grounding is active and backed by a vision-capable model."""
    mode = os.getenv('AURA_VLM_GROUNDING', 'auto').strip().lower()
    if mode in ('0', 'false', 'off', 'no'):
        return False
    if mode in ('1', 'true', 'on', 'yes'):
        if inference.IS_OLLAMA:
            return True
        return inference.supports_vision()
    return inference.supports_vision()


try:
    VLM_GROUNDING_ENABLED = is_vlm_grounding_enabled()
except Exception:
    VLM_GROUNDING_ENABLED = False


def get_vision_status() -> dict:
    """Return current multimodal VLM capability and CPU fallback tier status."""
    props = inference.get_server_props()
    modalities = props.get('modalities') if isinstance(props.get('modalities'), dict) else {}
    return {
        'vlm_enabled': is_vlm_grounding_enabled(),
        'mode': os.getenv('AURA_VLM_GROUNDING', 'auto').strip().lower() or 'auto',
        'modalities': modalities,
        'cpu_tiers': ['uia', 'rapidocr', 'opencv_template'],
    }

_OCR_ENGINE = None
_CANONICAL_TEMPLATES = None
_DPI_INITIALIZED = False

# P7: tiny OCR result cache — RapidOCR is CPU-bound (~1.1-1.3s per crop on this
# laptop per measurement), so repeat lookups for the same description+region are
# served from memory for the TTL instead of paying another OCR pass.
_OCR_CACHE = {}
_OCR_CACHE_TTL = 2.0


class VisionResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    found: StrictBool
    x: StrictInt | None = None
    y: StrictInt | None = None


def _init_dpi_awareness():
    """Ensure process is Per-Monitor DPI aware on Windows so physical pixel coordinates match 1:1."""
    global _DPI_INITIALIZED
    if _DPI_INITIALIZED:
        return
    try:
        import ctypes
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    _DPI_INITIALIZED = True


def _get_monitors():
    """Retrieve list of connected monitors and virtual desktop geometry."""
    try:
        import mss
        with mss.MSS() as sct:
            return list(sct.monitors)
    except Exception:
        return []


def _find_host_monitor(region, monitors):
    """
    Determine which physical monitor primarily contains the given region (handling negative coordinates).
    Returns (monitor_index, monitor_dict).
    """
    if not region or not monitors or len(monitors) <= 1:
        return (1 if len(monitors) > 1 else 0), (monitors[1] if len(monitors) > 1 else (monitors[0] if monitors else None))

    best_idx = 1
    best_area = -1
    best_mon = None

    w_l = region.get('left', 0)
    w_t = region.get('top', 0)
    w_r = w_l + region.get('width', 0)
    w_b = w_t + region.get('height', 0)

    physical_monitors = list(enumerate(monitors[1:], start=1))
    for idx, mon in physical_monitors:
        m_l, m_t = mon['left'], mon['top']
        m_r, m_b = m_l + mon['width'], m_t + mon['height']

        inter_l = max(w_l, m_l)
        inter_t = max(w_t, m_t)
        inter_r = min(w_r, m_r)
        inter_b = min(w_b, m_b)

        if inter_r > inter_l and inter_b > inter_t:
            area = (inter_r - inter_l) * (inter_b - inter_t)
            if area > best_area:
                best_area = area
                best_idx = idx
                best_mon = mon

    if best_mon is None and len(monitors) > 1:
        best_mon = monitors[1]
    return best_idx, best_mon


def _enrich_location_result(located: dict, region: dict) -> dict:
    """Enrich located element dict with global virtual desktop coordinates and host monitor details."""
    monitors = _get_monitors()
    host_idx, host_mon = _find_host_monitor(region, monitors)

    screen_x = region['left'] + located['x']
    screen_y = region['top'] + located['y']

    located.update(
        window_origin={'x': region['left'], 'y': region['top']},
        screen_x=screen_x,
        screen_y=screen_y,
        monitor_index=host_idx,
    )
    if host_mon:
        located.update(
            monitor_local_x=screen_x - host_mon['left'],
            monitor_local_y=screen_y - host_mon['top'],
        )
    return located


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

    img_close = np.zeros((s, s), dtype=np.uint8)
    cv2.line(img_close, (6, 6), (21, 21), 255, 2, cv2.LINE_AA)
    cv2.line(img_close, (6, 21), (21, 6), 255, 2, cv2.LINE_AA)
    icons['close'] = img_close

    img_min = np.zeros((s, s), dtype=np.uint8)
    cv2.line(img_min, (6, 14), (21, 14), 255, 2, cv2.LINE_AA)
    icons['minimize'] = img_min

    img_max = np.zeros((s, s), dtype=np.uint8)
    cv2.rectangle(img_max, (6, 6), (21, 21), 255, 2)
    icons['maximize'] = img_max

    img_search = np.zeros((s, s), dtype=np.uint8)
    cv2.circle(img_search, (11, 11), 7, 255, 2, cv2.LINE_AA)
    cv2.line(img_search, (16, 16), (23, 23), 255, 2, cv2.LINE_AA)
    icons['search'] = img_search

    img_menu = np.zeros((s, s), dtype=np.uint8)
    cv2.line(img_menu, (5, 7), (22, 7), 255, 2)
    cv2.line(img_menu, (5, 14), (22, 14), 255, 2)
    cv2.line(img_menu, (5, 21), (22, 21), 255, 2)
    icons['hamburger'] = img_menu

    img_chev_d = np.zeros((s, s), dtype=np.uint8)
    pts_d = np.array([[7, 10], [14, 18], [21, 10]], np.int32)
    cv2.polylines(img_chev_d, [pts_d], False, 255, 2, cv2.LINE_AA)
    icons['chevron_down'] = img_chev_d

    img_chev_u = np.zeros((s, s), dtype=np.uint8)
    pts_u = np.array([[7, 18], [14, 10], [21, 18]], np.int32)
    cv2.polylines(img_chev_u, [pts_u], False, 255, 2, cv2.LINE_AA)
    icons['chevron_up'] = img_chev_u

    img_chev_r = np.zeros((s, s), dtype=np.uint8)
    pts_r = np.array([[10, 7], [18, 14], [10, 21]], np.int32)
    cv2.polylines(img_chev_r, [pts_r], False, 255, 2, cv2.LINE_AA)
    icons['chevron_right'] = img_chev_r

    img_chev_l = np.zeros((s, s), dtype=np.uint8)
    pts_l = np.array([[18, 7], [10, 14], [18, 21]], np.int32)
    cv2.polylines(img_chev_l, [pts_l], False, 255, 2, cv2.LINE_AA)
    icons['chevron_left'] = img_chev_l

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

    img_refresh = np.zeros((s, s), dtype=np.uint8)
    cv2.ellipse(img_refresh, (14, 14), (8, 8), 0, 0, 270, 255, 2, cv2.LINE_AA)
    cv2.line(img_refresh, (14, 6), (11, 2), 255, 2, cv2.LINE_AA)
    cv2.line(img_refresh, (14, 6), (18, 2), 255, 2, cv2.LINE_AA)
    icons['refresh'] = img_refresh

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

    # Single characters are never a reliable clickable-label match: a lone "s"
    # is just a letter inside a much longer described word, not the element.
    if len(c_clean) < 2:
        return 0.0

    # Short labels (e.g. "OK", "New", "Yes") are only valid as whole words in
    # the described target; a substring hit like "s" in "NonExistent" must not
    # trigger a false positive match for a fabricated element name.
    if len(c_clean) < 4:
        return 0.9 if c_clean in set(t_core.split()) else 0.0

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
            txt = (text or '').strip()
            if len(txt) < 2:
                # Single stray glyphs/letters never identify a described element
                # (VS-01: a lone "S" inside the target text must not become a hit).
                continue

            sim = _match_text_similarity(element_description, txt)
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
                    'text_matched': txt,
                    'confidence': round(conf, 3),
                    'action_executed': False,
                }

        if best_match is not None:
            return True, json.dumps(best_match)
        return False, 'No matching text found by OCR'
    except Exception as e:
        return False, f'OCR processing error: {e}'


def _take_screenshot(region=None, monitor_index=None):
    """
    Capture screenshot from specified region or monitor index.
    Supports multi-monitor virtual desktop coordinates and DPI scaling.
    """
    _init_dpi_awareness()
    try:
        import mss
        import mss.tools
        with mss.MSS() as sct:
            if region is not None:
                target = region
            elif monitor_index is not None and 0 <= monitor_index < len(sct.monitors):
                target = sct.monitors[monitor_index]
            else:
                target = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]

            shot = sct.grab(target)
            return base64.b64encode(mss.tools.to_png(shot.rgb, shot.size)).decode()
    except Exception:
        try:
            from PIL import ImageGrab
            if region is not None:
                bbox = (region['left'], region['top'], region['left'] + region['width'], region['top'] + region['height'])
                img = ImageGrab.grab(bbox=bbox, all_screens=True)
            else:
                img = ImageGrab.grab(all_screens=True)
            buf = io.BytesIO()
            img.save(buf, format='PNG')
            return base64.b64encode(buf.getvalue()).decode()
        except Exception:
            return None


def test_model_vision(screenshot_b64, element_description):
    """Optional local VLM grounding. Returns coordinates only; never clicks.

    Dynamically checks `is_vlm_grounding_enabled()` (which probes llama-server
    `/props` `modalities.vision` unless explicitly disabled via AURA_VLM_GROUNDING=0).
    Oversized screenshots (>1280px max edge) are downscaled before VLM encoding
    while preserving original dimensions for 0..1000 coordinate un-normalization.
    """
    global VLM_GROUNDING_ENABLED
    vlm_active = is_vlm_grounding_enabled()
    VLM_GROUNDING_ENABLED = vlm_active
    if not vlm_active:
        mode = os.getenv('AURA_VLM_GROUNDING', 'auto').strip().lower()
        if mode in ('0', 'false', 'off', 'no'):
            return False, 'Vision grounding unavailable (disabled by AURA_VLM_GROUNDING)'
        props = inference.get_server_props()
        modalities = props.get('modalities') if isinstance(props.get('modalities'), dict) else {}
        if modalities and not modalities.get('vision'):
            return False, 'Vision grounding unavailable (llama-server modalities.vision is false; --mmproj not loaded)'
        return False, 'Vision grounding unavailable (text-only local model)'
    try:
        raw_bytes = base64.b64decode(screenshot_b64, validate=True)
        with Image.open(io.BytesIO(raw_bytes)) as picture:
            width, height = picture.size
            vlm_b64 = screenshot_b64
            mime_type = 'image/png'
            max_dim = max(width, height)
            if max_dim > 1280:
                scale = 1280.0 / float(max_dim)
                new_w = max(1, int(round(width * scale)))
                new_h = max(1, int(round(height * scale)))
                resample = getattr(getattr(Image, 'Resampling', Image), 'LANCZOS', Image.LANCZOS)
                resized = picture.convert('RGB').resize((new_w, new_h), resample)
                buf = io.BytesIO()
                resized.save(buf, format='PNG', optimize=True)
                vlm_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        prompt = (
            f'Locate the center of {element_description!r}. '
            'Return JSON with found boolean and integer x,y in normalized coordinates '
            'from 0 to 1000 relative to image width and height. If absent return {"found":false}.'
        )
        content, _profile = inference.chat_json(
            inference.multimodal_messages(prompt, vlm_b64, mime_type=mime_type),
            schema=VisionResult.model_json_schema(),
            timeout=60, temperature=0.0, num_predict=256)
        parsed = VisionResult.model_validate_json(content)
        if not parsed.found:
            return False, 'Element not found'
        if parsed.x is None or parsed.y is None or not (0 <= parsed.x <= 1000 and 0 <= parsed.y <= 1000):
            return False, 'Invalid image coordinates'
        x = round(parsed.x * (width - 1) / 1000)
        y = round(parsed.y * (height - 1) / 1000)
        return True, json.dumps({'backend': 'model', 'found': True,
                                'x': x, 'y': y, 'coordinate_space': 'image_pixels',
                                'action_executed': False})
    except (ValueError, KeyError, TypeError, OSError, ValidationError):
        return False, 'Invalid vision response or image'
    except Exception:
        return False, 'Vision backend unavailable'


def _is_foreground(handle):
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow() == handle


def _foreground_rectangle(window):
    window.SetActive()
    hwnd = window.NativeWindowHandle
    if not _is_foreground(hwnd):
        try:
            import ctypes
            import time
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            fg_hwnd = user32.GetForegroundWindow()
            fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
            cur_tid = kernel32.GetCurrentThreadId()
            attached = bool(fg_tid and fg_tid != cur_tid and user32.AttachThreadInput(fg_tid, cur_tid, True))
            try:
                user32.BringWindowToTop(hwnd)
                user32.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    user32.AttachThreadInput(fg_tid, cur_tid, False)
            time.sleep(0.08)
        except Exception:
            pass
    if not _is_foreground(hwnd):
        return None
    rectangle = window.BoundingRectangle
    region = {'left': rectangle.left, 'top': rectangle.top, 'width': rectangle.right - rectangle.left, 'height': rectangle.bottom - rectangle.top}
    if not all(type(value) is int for value in region.values()) or region['width'] <= 0 or region['height'] <= 0:
        return None
    return region


def _decode_image_payload(payload: str) -> np.ndarray | None:
    """Decode base64 string or load from file path into numpy BGR array."""
    if not payload or not isinstance(payload, str):
        return None
    try:
        p = Path(payload)
        if p.exists() and p.is_file():
            img = cv2.imread(str(p))
            if img is not None:
                return img
    except Exception:
        pass
    try:
        raw = base64.b64decode(payload, validate=True)
        arr = np.frombuffer(raw, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return None


def compute_visual_diff(img1: np.ndarray, img2: np.ndarray, region: dict | None = None, min_contour_area: int = 50) -> dict:
    """
    Compute Structural Similarity Index (SSIM) and pixel delta between two visual states.
    Returns delta metrics, bounding boxes of modified regions, and state transition classification.
    """
    if img1 is None or img2 is None:
        raise ValueError('Invalid image array provided for diff')

    if region:
        h1, w1 = img1.shape[:2]
        r_x = max(0, min(w1 - 1, region.get('left', 0)))
        r_y = max(0, min(h1 - 1, region.get('top', 0)))
        r_w = max(1, min(w1 - r_x, region.get('width', w1 - r_x)))
        r_h = max(1, min(h1 - r_y, region.get('height', h1 - r_y)))
        img1 = img1[r_y:r_y + r_h, r_x:r_x + r_w]

        h2, w2 = img2.shape[:2]
        r_x2 = max(0, min(w2 - 1, region.get('left', 0)))
        r_y2 = max(0, min(h2 - 1, region.get('top', 0)))
        r_w2 = max(1, min(w2 - r_x2, region.get('width', w2 - r_x2)))
        r_h2 = max(1, min(h2 - r_y2, region.get('height', h2 - r_y2)))
        img2 = img2[r_y2:r_y2 + r_h2, r_x2:r_x2 + r_w2]

    if img1.shape[:2] != img2.shape[:2]:
        img2 = cv2.resize(img2, (img1.shape[1], img1.shape[0]))

    gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY) if len(img1.shape) == 3 else img1
    gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY) if len(img2.shape) == 3 else img2

    b1 = cv2.GaussianBlur(gray1, (3, 3), 0).astype(np.float32)
    b2 = cv2.GaussianBlur(gray2, (3, 3), 0).astype(np.float32)

    c1, c2 = 6.5025, 58.5225
    mu1 = cv2.GaussianBlur(b1, (11, 11), 1.5)
    mu2 = cv2.GaussianBlur(b2, (11, 11), 1.5)
    mu1_sq, mu2_sq = mu1 * mu1, mu2 * mu2
    mu1_mu2 = mu1 * mu2
    sigma1_sq = cv2.GaussianBlur(b1 * b1, (11, 11), 1.5) - mu1_sq
    sigma2_sq = cv2.GaussianBlur(b2 * b2, (11, 11), 1.5) - mu2_sq
    sigma12 = cv2.GaussianBlur(b1 * b2, (11, 11), 1.5) - mu1_mu2
    ssim_map = ((2 * mu1_mu2 + c1) * (2 * sigma12 + c2)) / ((mu1_sq + mu2_sq + c1) * (sigma1_sq + sigma2_sq + c2))
    ssim_score = float(np.clip(np.mean(ssim_map), 0.0, 1.0))

    diff = cv2.absdiff(gray1, gray2)
    _, thresh = cv2.threshold(diff, 20, 255, cv2.THRESH_BINARY)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    dilated = cv2.dilate(thresh, kernel, iterations=2)

    total_pixels = gray1.shape[0] * gray1.shape[1]
    changed_pixels = int(np.count_nonzero(thresh))
    changed_percentage = (changed_pixels / total_pixels) * 100.0 if total_pixels > 0 else 0.0

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    offset_x = region.get('left', 0) if region else 0
    offset_y = region.get('top', 0) if region else 0

    for c in contours:
        if cv2.contourArea(c) >= min_contour_area:
            bx, by, bw, bh = cv2.boundingRect(c)
            boxes.append({
                'x': int(bx + offset_x),
                'y': int(by + offset_y),
                'width': int(bw),
                'height': int(bh),
                'area': int(bw * bh),
            })

    boxes.sort(key=lambda b: b['area'], reverse=True)

    if len(boxes) == 0 or changed_percentage < 0.05:
        change_type = 'NO_CHANGE'
        changed = False
    elif changed_percentage < 15.0:
        change_type = 'LOCAL_CHANGE'
        changed = True
    else:
        change_type = 'MODAL_OR_PAGE_CHANGE'
        changed = True

    return {
        'changed': changed,
        'change_type': change_type,
        'similarity_score': round(ssim_score, 4),
        'changed_pixels_count': changed_pixels,
        'changed_area_percentage': round(changed_percentage, 3),
        'bounding_boxes': boxes,
        'boxes_count': len(boxes),
    }


def verify_visual_state(parameters):
    """
    Verify visual transition between pre-action and post-action states.
    Parameters:
      - pre_screenshot (required): base64 string or file path of pre-action state
      - post_screenshot (optional): base64 string or file path of post-action state.
                                   If omitted, a live screenshot of the window/screen is captured.
      - region (optional): dict {'left', 'top', 'width', 'height'}
      - expected_change (optional): 'any', 'local', 'modal', 'none'
    """
    pre_payload = parameters.get('pre_screenshot')
    if not pre_payload:
        return False, 'Missing pre_screenshot parameter'

    img_pre = _decode_image_payload(pre_payload)
    if img_pre is None:
        return False, 'Failed to decode pre_screenshot payload'

    post_payload = parameters.get('post_screenshot')
    region = parameters.get('region')

    if post_payload:
        img_post = _decode_image_payload(post_payload)
        if img_post is None:
            return False, 'Failed to decode post_screenshot payload'
    else:
        shot_b64 = _take_screenshot(region=region)
        if not shot_b64:
            return False, 'Failed to capture live post_screenshot state'
        img_post = _decode_image_payload(shot_b64)
        if img_post is None:
            return False, 'Failed to process live post_screenshot capture'

    try:
        diff_result = compute_visual_diff(img_pre, img_post, region=region)
        expected = parameters.get('expected_change', 'any').lower()
        if expected == 'none':
            verified = not diff_result['changed']
        elif expected == 'local':
            verified = (diff_result['change_type'] == 'LOCAL_CHANGE')
        elif expected == 'modal':
            verified = (diff_result['change_type'] == 'MODAL_OR_PAGE_CHANGE')
        else:
            verified = diff_result['changed']

        diff_result['action_verified'] = verified
        return True, json.dumps(diff_result)
    except Exception as e:
        return False, f'Visual diff verification failed: {e}'


def vision_locate_element(parameters):
    title = parameters.get('window_title', '')
    description = parameters.get('element_description', '')
    if not title or not description:
        return False, 'Missing window_title or element_description'
    import contextlib
    _com_cm = contextlib.nullcontext()
    try:
        import uiautomation as auto
        if os.name == 'nt' and hasattr(auto, 'UIAutomationInitializerInThread'):
            _com_cm = auto.UIAutomationInitializerInThread()
    except Exception:
        pass
    try:
        with _com_cm:
            import uiautomation as auto
            window = auto.WindowControl(searchDepth=1, Name=title)
            if not window.Exists(1.5, 0.5):
                sub = auto.WindowControl(searchDepth=1, SubName=title)
                if sub.Exists(1.0, 0.3):
                    window = sub
                else:
                    found_win = None
                    try:
                        clean = str(title).strip().casefold()
                        for child in auto.GetRootControl().GetChildren():
                            cname = getattr(child, 'Name', '') or ''
                            if cname and clean in cname.casefold():
                                found_win = child
                                break
                    except Exception:
                        found_win = None
                    if found_win is None:
                        return False, 'Exact target window not found'
                    window = found_win
            target = window.Control(searchDepth=10, Name=description)
            try:
                accessible = target.Exists(2, 1)
            except Exception:
                accessible = False
            if accessible:
                # P7: expose the control's physical rect + center so the caller can act
                # directly (e.g. click_at_coordinates) — no screenshot, read-only.
                payload = {'backend': 'accessibility', 'found': True, 'element': description, 'action_executed': False}
                try:
                    rect = target.BoundingRectangle
                    if rect is not None and rect.right > rect.left and rect.bottom > rect.top:
                        payload['rect'] = {'left': rect.left, 'top': rect.top,
                                           'right': rect.right, 'bottom': rect.bottom}
                        payload['screen_x'] = (rect.left + rect.right) // 2
                        payload['screen_y'] = (rect.top + rect.bottom) // 2
                except Exception:
                    pass
                return True, json.dumps(payload)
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

    # Tier 2: OCR Fallback (Fast local CPU path for text labels, cached per TTL)
    ocr_success = False
    located = None
    now = time.time()
    cache_key = (description.casefold(),
                 (region.get('left'), region.get('top'), region.get('width'), region.get('height')))
    cached = _OCR_CACHE.get(cache_key)
    if cached and cached[0] > now:
        located = cached[1]
        ocr_success = True
    else:
        _ocr_success, ocr_output = _find_by_ocr(screenshot, description)
        if _ocr_success:
            located = json.loads(ocr_output)
            _OCR_CACHE[cache_key] = (now + _OCR_CACHE_TTL, located)
            ocr_success = True
    if ocr_success:
        return True, json.dumps(_enrich_location_result(located, region))

    # Tier 3: Template & Icon Matcher (Fast multi-scale OpenCV matcher)
    tmpl_success, tmpl_output = _find_by_template(screenshot, description)
    if tmpl_success:
        located = json.loads(tmpl_output)
        return True, json.dumps(_enrich_location_result(located, region))

    # Tier 4: Multimodal VLM Grounding Fallback
    success, output = test_model_vision(screenshot, description)
    if success:
        located = json.loads(output)
        return True, json.dumps(_enrich_location_result(located, region))
    return False, output


def capture_screenshot(parameters):
    """
    Milestone: Multi-Monitor Desktop Capture.
    Captures either full virtual desktop, primary monitor, or a specific monitor index.
    Supported parameters:
      - output_path (required): destination file path
      - monitor_index (optional): int index (0 = virtual desktop / all screens, 1 = primary, 2..N = secondary)
      - all_monitors (optional): bool (if True, captures all displays)
    """
    try:
        path_str = parameters.get('output_path')
        if not path_str:
            return False, 'Missing output_path parameter'

        mon_idx = parameters.get('monitor_index')
        if mon_idx is None and parameters.get('all_monitors') is True:
            mon_idx = 0
        elif mon_idx is not None:
            try:
                mon_idx = int(mon_idx)
            except (ValueError, TypeError):
                mon_idx = None

        shot = _take_screenshot(monitor_index=mon_idx)
        if not shot:
            return False, 'Screenshot unavailable'
        path = Path(path_str)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(shot))
        with Image.open(path) as image:
            image.verify()
        return True, 'Screenshot saved and decoded successfully'
    except Exception:
        return False, 'Screenshot save/verification failed'


class VisionAgent:
    """Class wrapper implementing IVisionToolProvider protocol."""

    def get_vision_status(self) -> dict:
        """Return active VLM capability and CPU fallback tier status."""
        return get_vision_status()

    def vision_locate_element(self, window_title: str, element_description: str) -> dict:
        """Locate element in window satisfying IVisionToolProvider protocol."""
        vlm_active = is_vlm_grounding_enabled()
        success, output = vision_locate_element({
            'window_title': window_title,
            'element_description': element_description,
        })
        if success:
            try:
                data = json.loads(output)
                if isinstance(data, dict):
                    data.setdefault('ok', True)
                    data.setdefault('found', True)
                    data.setdefault('vlm_active', vlm_active)
                    data.setdefault('error', None)
                    return data
                return {'ok': True, 'found': True, 'vlm_active': vlm_active, 'raw': output, 'error': None}
            except Exception:
                return {'ok': True, 'found': True, 'vlm_active': vlm_active, 'raw': output, 'error': None}
        return {'ok': False, 'found': False, 'vlm_active': vlm_active, 'error': output}

    def capture_screenshot(self, output_path: str, **kwargs) -> dict:
        """Capture screenshot satisfying IVisionToolProvider protocol."""
        params = {'output_path': output_path}
        params.update(kwargs)
        success, output = capture_screenshot(params)
        return {
            'ok': success,
            'success': success,
            'message': output,
            'output_path': output_path,
            'error': None if success else output,
        }

    def verify_visual_state(self, pre_screenshot: str, post_screenshot: str | None = None, **kwargs) -> dict:
        """Verify visual state transition between pre and post action states."""
        params = {'pre_screenshot': pre_screenshot}
        if post_screenshot:
            params['post_screenshot'] = post_screenshot
        params.update(kwargs)
        success, output = verify_visual_state(params)
        if success:
            try:
                data = json.loads(output)
                if isinstance(data, dict):
                    verified = bool(data.get('action_verified', False))
                    data.setdefault('ok', True)
                    data['verified'] = verified
                    data.setdefault('error', None)
                    return data
                return {'ok': True, 'verified': True, 'raw': output, 'error': None}
            except Exception:
                return {'ok': True, 'verified': True, 'raw': output, 'error': None}
        return {'ok': False, 'verified': False, 'error': output}


# Canonical tool registry strictly matching backend/core/tools.py registrations
TOOL_REGISTRY = {
    'vision_locate_element': vision_locate_element,
    'capture_screenshot': capture_screenshot,
}
