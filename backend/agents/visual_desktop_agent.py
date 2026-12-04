"""Phase 3B: Computer Interaction Engine (CIE) — Set-of-Mark Visual Desktop Loop.

Observe → Act → Verify for the user's desktop, so a 4B Q4 VLM never has to
regress raw pixel coordinates on a dense UI. The pipeline:

1. Observe  - capture the active target window (mss), not the whole desktop.
2. Extract  - UIA visible controls + RapidOCR text boxes -> dedup clickable boxes.
3. Annotate - draw numbered tags on a downscaled (<=1280px) copy, ask the VLM
              for a structured action (click/type/keypress/scroll/done/blocked).
4. Validate - policy gate: explicit action envelope + emergency-stop checks.
5. Execute  - SendInput at the exact physical center; capture post-action shot;
              verify via compute_visual_diff (OBSERVED_CHANGE vs NO_CHANGE).
              Every action runs under the single Desktop Input Lock.

Never fabricates success: NO_CHANGE / unexpected popup -> reported as such.
"""
from __future__ import annotations

import base64
import io
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from core.desktop_input import desktop_input_lock
from core import inference

# --------------------------------------------------------------------- contracts
ACTION_KINDS = {'click', 'double_click', 'right_click', 'type', 'keypress', 'scroll', 'wait', 'screenshot'}
SOM_ACTIONS = {'click', 'type', 'keypress', 'scroll', 'done', 'blocked'}


@dataclass(frozen=True)
class ActionRequest:
    kind: str
    x: int | None = None
    y: int | None = None
    button: str = 'left'
    text: str = ''
    key: str = ''
    modifiers: tuple[str, ...] = ()
    mark_id: int | None = None
    reason: str = ''
    expected_change: str = ''


@dataclass
class ActionResult:
    ok: bool
    message: str
    change_type: str = 'NO_CHANGE'
    similarity: float = 1.0
    screenshot_before_b64: str = ''
    screenshot_after_b64: str = ''
    detail: dict = field(default_factory=dict)


@dataclass
class SomMark:
    id: int
    label: str
    source: str  # 'uia' | 'ocr'
    rect: dict  # {left, top, width, height, cx, cy}


# pydantic is imported lazily via _som_query_model() so pure logic stays light.
def _som_query_model():
    from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr

    class _SoMResult(BaseModel):
        model_config = ConfigDict(extra='forbid')

        action: StrictStr
        mark_id: StrictInt | None = None
        text: StrictStr = ''
        reason: StrictStr = ''
        expected_change: StrictStr = ''

    return _SoMResult


# --------------------------------------------------------------------- region math
def _rect_center(rect: dict) -> tuple[int, int]:
    return int(rect['left'] + rect['width'] / 2), int(rect['top'] + rect['height'] / 2)


def _point_in_rect(x: int, y: int, r: dict) -> bool:
    return r['left'] <= x <= r['left'] + r['width'] and r['top'] <= y <= r['top'] + r['height']


def merge_mark_regions(uia_rects: list[dict], ocr_rects: list[dict], *, max_marks: int = 200) -> list[SomMark]:
    """Deduplicate OCR boxes that fall inside a UIA control; prioritize UIA labels."""
    merged: list[dict] = []
    ids: set[int] = set()

    for rect in uia_rects:
        r = dict(rect)
        if 'id' in r:
            raw = int(r.pop('id'))
            if raw > 0:
                ids.add(raw)
        cx, cy = _rect_center(r)
        merged.append({'rect': r, 'label': r.get('label', r.get('name', '')), 'source': 'uia'})
        if len(merged) >= max_marks:
            break

    for rect in ocr_rects:
        r = dict(rect)
        cx, cy = _rect_center(r)
        inside_uia = any(_point_in_rect(cx, cy, m['rect']) for m in merged)
        if inside_uia:
            continue
        merged.append({'rect': r, 'label': r.get('label', r.get('text', '')), 'source': 'ocr'})
        if len(merged) >= max_marks:
            break

    marks: list[SomMark] = []
    n = 1
    while n in ids:
        n += 1
    for m in merged:
        r = m['rect']
        cx, cy = _rect_center(r)
        rect = {'left': int(r['left']), 'top': int(r['top']),
                'width': int(r['width']), 'height': int(r['height']), 'cx': cx, 'cy': cy}
        marks.append(SomMark(id=n, label=m['label'][:80], source=m['source'], rect=rect))
        n += 1
    return marks


def annotate_screenshot(img: np.ndarray, marks: list[SomMark], *, max_edge: int = 1280) -> str:
    """Return base64 PNG of the screenshot with numbered tags (downscaled to <=max_edge)."""
    from PIL import Image, ImageDraw
    h, w = img.shape[:2]
    scale = 1.0
    if max(h, w) > max_edge:
        scale = max_edge / float(max(h, w))
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        img = np.ascontiguousarray(img)
        pil = Image.fromarray(img[:, :, ::-1] if img.shape[2] == 3 else img).resize((nw, nh), Image.LANCZOS)
    else:
        pil = Image.fromarray(img[:, :, ::-1] if img.shape[2] == 3 else img)
    draw = ImageDraw.Draw(pil)
    for mark in marks:
        r = mark.rect
        x0, y0 = int(r['left'] * scale), int(r['top'] * scale)
        x1, y1 = int((r['left'] + r['width']) * scale), int((r['top'] + r['height']) * scale)
        color = '#1a73e8' if mark.source == 'uia' else '#e8710a'
        draw.rectangle([x0, y0, x1, y1], outline=color, width=2)
        tag = f"[{mark.id}]"
        draw.rectangle([x0, max(0, y0 - 16), x0 + len(tag) * 8 + 4, max(0, y0)], fill='#1c1c1c')
        draw.text((x0 + 2, max(0, y0 - 14)), tag, fill='white')
    buf = io.BytesIO()
    pil.convert('RGB').save(buf, format='PNG', optimize=True)
    return base64.b64encode(buf.getvalue()).decode('ascii')


def classify_change(diff: dict) -> str:
    if not diff:
        return 'NO_CHANGE'
    ct = diff.get('change_type', 'NO_CHANGE')
    if ct in ('LOCAL_CHANGE', 'MODAL_OR_PAGE_CHANGE'):
        return 'OBSERVED_CHANGE'
    return 'NO_CHANGE'


# --------------------------------------------------------------------- capture
def _capture_region(region: dict) -> np.ndarray | None:
    """Grab an absolute virtual-desktop region via mss -> BGR numpy array."""
    try:
        import mss
        with mss.MSS() as sct:
            shot = sct.grab({
                'left': int(region['left']), 'top': int(region['top']),
                'width': int(max(region['width'], 1)), 'height': int(max(region['height'], 1)),
            })
            rgb = np.asarray(shot.rgb, dtype=np.uint8)  # HxWx3 RGB
            return rgb[:, :, ::-1].copy() if rgb.ndim == 3 else None
    except Exception:
        return None


def _window_region(window_title: str, timeout: float = 3.0) -> dict | None:
    """Get the foreground-rect region of a matching window (activates it safely)."""
    from agents.vision_agent import _foreground_rectangle
    from agents.os_agent import _find_window
    win = _find_window(window_title, timeout=timeout)
    if win is None:
        return None
    try:
        return _foreground_rectangle(win)
    except Exception:
        return None


def _uia_rects(window) -> list[dict]:
    """Absolute-physical-pixel rects + labels from UIA visible controls."""
    from agents.os_agent import _iter_visible_controls
    out = []
    for index, child, rect in _iter_visible_controls(window, max_depth=4):
        try:
            name = child.Name or ''
        except Exception:
            name = ''
        try:
            ctype = child.ControlTypeName or ''
        except Exception:
            ctype = ''
        if rect is None:
            continue
        out.append({'left': rect.left, 'top': rect.top,
                    'width': max(1, rect.right - rect.left), 'height': max(1, rect.bottom - rect.top),
                    'label': f"{name} [{ctype}]".strip(), 'name': name})
    return out


def _ocr_rects(img: np.ndarray, region: dict) -> list[dict]:
    """RapidOCR text boxes on the window crop, mapped to absolute screen pixels."""
    try:
        from agents.vision_agent import _get_ocr_engine
    except Exception:
        return []
    engine = _get_ocr_engine()
    if engine is None:
        return []
    try:
        result = engine(img)
        rows = getattr(result, 'result', None) or []
    except Exception:
        return []
    out = []
    for row in rows:
        try:
            box, text, _score = row
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            left = region['left'] + int(min(xs))
            top = region['top'] + int(min(ys))
            width = max(1, int(max(xs) - min(xs)))
            height = max(1, int(max(ys) - min(ys)))
            out.append({'left': left, 'top': top, 'width': width, 'height': height,
                        'label': str(text or ''), 'text': str(text or '')})
        except Exception:
            continue
    return out


# --------------------------------------------------------------------- OS actuators
def _send_unicode_char(ch: str):
    import ctypes
    user32 = ctypes.windll.user32

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [('wVk', ctypes.c_ushort), ('wScan', ctypes.c_ushort),
                    ('dwFlags', ctypes.c_ulong), ('time', ctypes.c_ulong),
                    ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))]

    class _INPUT(ctypes.Structure):
        class _I(ctypes.Union):
            _fields_ = [('ki', _KEYBDINPUT)]

        _fields_ = [('type', ctypes.c_ulong), ('i', _I)]

    flags_down = 0x0004  # KEYEVENTF_UNICODE
    flags_up = 0x0004 | 0x0002
    for flags in (flags_down, flags_up):
        inp = _INPUT()
        inp.type = 1  # INPUT_KEYBOARD
        inp.i.ki.wScan = ord(ch)
        inp.i.ki.dwFlags = flags
        inp.i.ki.dwExtraInfo = None
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


_SPECIAL_KEYS = {
    'enter': 0x0D, 'return': 0x0D, 'tab': 0x09, 'esc': 0x1B, 'escape': 0x1B,
    'space': 0x20, 'backspace': 0x08, 'delete': 0x2E, 'up': 0x26, 'down': 0x28,
    'left': 0x25, 'right': 0x27, 'home': 0x24, 'end': 0x23, 'pageup': 0x21,
    'pagedown': 0x22, 'capslock': 0x14,
}
_MODS = {'ctrl': 0x11, 'control': 0x11, 'alt': 0x12, 'shift': 0x10, 'win': 0x5B, 'windows': 0x5B}
_LETTER_VK = {chr(c): c - ord('A') + 0x41 for c in range(ord('a'), ord('z') + 1)}


def _send_vk(vk: int, down: bool):
    import ctypes
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0 if down else 0x0002, 0)


def _press_modifiers(mods: tuple[str, ...], down: bool):
    for mod in mods:
        vk = _MODS.get(mod.strip().casefold().replace('_', ''), None)
        if vk:
            _send_vk(vk, down)


def os_type_text(text: str, delay_s: float = 0.02):
    for ch in text or '':
        if ch == '\n':
            _send_vk(0x0D, True)
            _send_vk(0x0D, False)
        else:
            _send_unicode_char(ch)
        if delay_s > 0:
            time.sleep(delay_s)


def os_keypress(key: str, modifiers: tuple[str, ...] = ()):
    key_l = key.strip().casefold()
    fn_key = f'f{key_l[1:]}' if key_l.startswith('f') and key_l[1:].isdigit() else key_l
    vk = _SPECIAL_KEYS.get(key_l) or _SPECIAL_KEYS.get(fn_key) or (0x70 + int(key_l[1:]) - 1 if key_l.startswith('f') and key_l[1:].isdigit() else None)
    if vk is None and len(key_l) == 1 and key_l.isalpha():
        vk = _LETTER_VK[key_l]
    if vk is None and len(key_l) == 1 and key_l.isdigit():
        vk = 0x30 + int(key_l)
    if vk is None:
        raise ValueError(f'Unsupported key: {key}')
    _press_modifiers(modifiers, True)
    _send_vk(vk, True)
    _send_vk(vk, False)
    _press_modifiers(modifiers, False)


def os_mouse_wheel(dx: int = 0, dy: int = 1):
    import ctypes
    user32 = ctypes.windll.user32

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [('dx', ctypes.c_long), ('dy', ctypes.c_long), ('mouseData', ctypes.c_ulong),
                    ('dwFlags', ctypes.c_ulong), ('time', ctypes.c_ulong), ('dwExtraInfo', ctypes.POINTER(ctypes.c_ulong))]

    class _INPUT(ctypes.Structure):
        class _I(ctypes.Union):
            _fields_ = [('mi', _MOUSEINPUT)]

        _fields_ = [('type', ctypes.c_ulong), ('i', _I)]

    inp = _INPUT()
    inp.type = 0  # INPUT_MOUSE
    inp.i.mi.dx = 0
    inp.i.mi.dy = 0
    inp.i.mi.mouseData = int(-120 * dy) if dy else 0
    inp.i.mi.dwFlags = 0x0800  # MOUSEEVENTF_WHEEL
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def _cursor_pos() -> tuple[int, int]:
    import ctypes
    class POINT(ctypes.Structure):
        _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]
    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def escape_requested() -> bool:
    import ctypes
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)


# --------------------------------------------------------------------- engine
class VisualDesktopAgent:
    """Observe -> decide -> execute -> verify, all under the Desktop Input Lock."""

    def __init__(self, *, vlm_chat: Callable[..., str] | None = None, min_action_delay: float = 0.12):
        self.vlm_chat = vlm_chat or self._default_vlm_chat
        self.min_action_delay = min_action_delay

    # -- VLM ----------------------------------------------------------
    @staticmethod
    def _default_vlm_chat(prompt: str, screenshot_b64: str, mime: str, schema: dict) -> str:
        return inference.chat_json(
            inference.multimodal_messages(prompt, screenshot_b64, mime_type=mime),
            schema=schema, timeout=60, temperature=0.0, num_predict=256)

    def _query_som(self, instruction: str, img: np.ndarray, marks: list[SomMark]) -> dict | None:
        if not marks:
            return None
        annotated = annotate_screenshot(img, marks)
        numbered = ', '.join(f'[{m.id}] ({m.label or m.source})' for m in marks[:120])
        prompt = (
            'You are operating a desktop UI. Numbered interactive elements are shown:\n'
            f'{numbered}\nInstruction: {instruction}\n'
            'Return JSON only: {"action": "click"|"type"|"keypress"|"scroll"|"done"|"blocked", '
            '"mark_id": <int or null>, "text": "...", "reason": "...", "expected_change": "..."}. '
            'Use action "done" only when the instruction is already satisfied; "blocked" only for '
            'login walls/dialogs you cannot resolve.'
        )
        try:
            model = _som_query_model()
            content = self.vlm_chat(prompt, annotated, 'image/png', model.model_json_schema())
            parsed = model.model_validate_json(content)
            if parsed.action not in SOM_ACTIONS:
                return None
            return {'action': parsed.action, 'mark_id': parsed.mark_id, 'text': parsed.text or '',
                    'reason': parsed.reason or '', 'expected_change': parsed.expected_change or ''}
        except Exception:
            return None

    # -- execute ------------------------------------------------------
    def execute(self, request: ActionRequest, *, region: dict | None = None, settle_s: float = 0.15) -> ActionResult:
        if request.kind not in ACTION_KINDS:
            return ActionResult(False, f'Unsupported action kind: {request.kind}')
        with desktop_input_lock():
            before = _capture_region(region) if region else None
            try:
                if request.kind in ('click', 'double_click', 'right_click'):
                    if request.x is None or request.y is None:
                        return ActionResult(False, 'click requires x/y')
                    from agents.os_agent import _send_mouse_click
                    ok, msg = _send_mouse_click(request.x, request.y, button=request.button)
                    if request.kind == 'double_click':
                        time.sleep(0.03)
                        ok2, _ = _send_mouse_click(request.x, request.y, button=request.button)
                        ok = ok and ok2
                    if not ok:
                        return ActionResult(False, msg, change_type='NO_CHANGE')
                elif request.kind == 'type':
                    os_type_text(request.text)
                elif request.kind == 'keypress':
                    os_keypress(request.key, request.modifiers)
                elif request.kind == 'scroll':
                    os_mouse_wheel(dy=request.text or 1)
                elif request.kind == 'wait':
                    time.sleep(max(0.0, float(request.text or 0.5)))
                    return ActionResult(True, f'waited {request.text}s')
                elif request.kind == 'screenshot':
                    if before is None:
                        return ActionResult(False, 'screenshot failed')
                    import cv2
                    ok_img, buf = cv2.imencode('.png', before)
                    if not ok_img:
                        return ActionResult(False, 'screenshot encode failed')
                    b64 = base64.b64encode(buf.tobytes()).decode('ascii')
                    return ActionResult(True, 'screenshot captured',
                                        screenshot_before_b64=b64, detail={'region': region})
            except Exception as exc:
                return ActionResult(False, f'{request.kind} failed: {exc}')
            time.sleep(max(self.min_action_delay, settle_s))
            after = _capture_region(region) if region else None
            change_type = 'NO_CHANGE'
            similarity = 1.0
            if before is not None and after is not None:
                try:
                    from agents.vision_agent import compute_visual_diff
                    diff = compute_visual_diff(before, after, region=None, min_contour_area=50)
                    change_type = classify_change(diff)
                    similarity = float(diff.get('similarity_score', 1.0))
                except Exception:
                    pass
            return ActionResult(
                True, f'{request.kind} executed ({change_type})', change_type=change_type,
                similarity=similarity, detail={'requested': request.reason or ''})

    # -- SoM loop -----------------------------------------------------
    def observe(self, window_title: str, timeout: float = 3.0) -> dict:
        """One Observe step: window region + marks + annotated screenshot."""
        with desktop_input_lock():
            region = _window_region(window_title, timeout=timeout)
            if region is None:
                return {'ok': False, 'error': f"window '{window_title}' not found"}
            img = _capture_region(region)
            if img is None:
                return {'ok': False, 'error': 'could not capture window'}
            from agents.os_agent import _find_window
            win = _find_window(window_title, timeout=0.5)
            uia = _uia_rects(win) if win is not None else []
            ocr = _ocr_rects(img, region)
            marks = merge_mark_regions(uia, ocr, max_marks=200)
            return {'ok': True, 'region': region, 'img': img, 'marks': marks, 'uia_count': len(uia), 'ocr_count': len(ocr)}

    def som_step(self, instruction: str, window_title: str, *, timeout: float = 3.0,
                 settle_s: float = 0.35) -> dict:
        """One Observe -> Decide -> Execute -> Verify pass under the input lock."""
        with desktop_input_lock():
            obs = self.observe(window_title, timeout=timeout)
            if not obs['ok']:
                return obs
            region, img, marks = obs['region'], obs['img'], obs['marks']
            if not marks:
                return {'ok': True, 'done': False, 'error': 'no interactive marks found',
                        'region': region, 'marks': []}
            decision = self._query_som(instruction, img, marks)
            if not decision:
                return {'ok': True, 'done': False, 'error': 'VLM decision unavailable',
                        'region': region, 'marks': [{'id': m.id, 'label': m.label, 'rect': m.rect, 'source': m.source} for m in marks]}
            if decision['action'] == 'done':
                return {'ok': True, 'done': True, 'decision': decision, 'region': region,
                        'marks': [{'id': m.id, 'label': m.label, 'rect': m.rect, 'source': m.source} for m in marks]}
            if decision['action'] == 'blocked':
                return {'ok': True, 'done': False, 'blocked': True, 'decision': decision, 'region': region}

            mark = next((m for m in marks if m.id == decision.get('mark_id')), None)
            if decision['action'] in ('click', 'double_click', 'right_click') and mark is None:
                return {'ok': True, 'done': False, 'error': 'VLM chose a mark_id that does not exist',
                        'decision': decision, 'region': region}
            request = ActionRequest(
                kind='click' if decision['action'] == 'click' else decision['action'],
                x=mark.rect['cx'] if mark else None,
                y=mark.rect['cy'] if mark else None,
                text=decision.get('text') or '',
                mark_id=mark.id if mark else None,
                reason=decision.get('reason') or '',
                expected_change=decision.get('expected_change') or '',
            )
            result = self.execute(request, region=region, settle_s=settle_s)
            return {'ok': True, 'done': False, 'decision': decision, 'result': {
                'ok': result.ok, 'message': result.message, 'change_type': result.change_type,
                'similarity': result.similarity}, 'region': region,
                'marks': [{'id': m.id, 'label': m.label, 'rect': m.rect, 'source': m.source} for m in marks]}

    def run(self, instruction: str, window_title: str, *, max_steps: int = 6,
            settle_s: float = 0.35, abort_on_takeover: bool = True) -> dict:
        """Run the SoM loop to completion (done/blocked/max_steps) or user takeover."""
        start = _cursor_pos()
        for step in range(1, max_steps + 1):
            if escape_requested():
                return {'ok': False, 'done': False, 'aborted': 'escape', 'steps': step}
            if abort_on_takeover:
                cur = _cursor_pos()
                if abs(cur[0] - start[0]) + abs(cur[1] - start[1]) > 120:
                    return {'ok': False, 'done': False, 'aborted': 'user_takeover', 'steps': step}
            outcome = self.som_step(instruction, window_title, settle_s=settle_s)
            if outcome.get('blocked'):
                return {'ok': True, 'done': False, 'blocked': True, 'steps': step, 'last': outcome}
            if outcome.get('done'):
                return {'ok': True, 'done': True, 'steps': step, 'last': outcome}
            time.sleep(0.15)
        return {'ok': True, 'done': False, 'steps': max_steps, 'blocked': False,
                'reason': 'max_steps_reached', 'last': outcome}


def build_agent(**kwargs) -> VisualDesktopAgent:
    return VisualDesktopAgent(**kwargs)
