import pytest
from core.reflex_router import reflex_plan


def tool_steps(plan):
    return [(s['action'], s.get('arguments', {})) for s in plan['steps']]


def test_reflex_type_english():
    plan = reflex_plan("type hello in notepad")
    assert plan is not None and plan['decision'] == 'EXECUTE'
    steps = tool_steps(plan)
    assert steps == [('type_in_window', {'window_title': 'notepad', 'text': 'hello'})]


def test_reflex_type_urdu_verb_last():
    plan = reflex_plan("notepad mein salam likho")
    assert plan is not None
    assert tool_steps(plan) == [('type_in_window', {'window_title': 'notepad', 'text': 'salam'})]


def test_reflex_type_quoted_text():
    plan = reflex_plan('type "aaj ka din acha hai" in chat window')
    assert plan is not None
    action, args = tool_steps(plan)[0]
    assert action == 'type_in_window'
    assert args['window_title'] == 'chat window'
    assert args['text'] == 'aaj ka din acha hai'


def test_reflex_tree():
    plan = reflex_plan("show me the tree of calculator")
    assert plan is not None
    steps = tool_steps(plan)
    assert steps == [('read_ui_tree', {'window_title': 'calculator'})]


def test_reflex_open_native_app():
    plan = reflex_plan("open notepad")
    assert plan is not None
    assert tool_steps(plan) == [('open_application', {'app_name': 'notepad'})]


def test_reflex_never_shadows_browser():
    assert reflex_plan("open whatsapp") is None
    assert reflex_plan("open chrome") is None
    assert reflex_plan("click settings in chrome") is None
    assert reflex_plan("open https://www.google.com") is None


def test_reflex_click_resolves_via_uia(monkeypatch):
    monkeypatch.setattr(
        "core.reflex_router._resolve_element_center",
        lambda app, elem: (350, 90) if "Save" in elem else None)
    plan = reflex_plan("click the Save button in Notepad")
    assert plan is not None
    assert tool_steps(plan) == [('click_at_coordinates', {'x': 350, 'y': 90})]


def test_reflex_click_defer_when_unresolvable(monkeypatch):
    monkeypatch.setattr("core.reflex_router._resolve_element_center", lambda app, elem: None)
    plan = reflex_plan("click the Save button in Notepad")
    assert plan is None  # defer to the model, never invent a target


def test_reflex_non_commands_return_none():
    for prompt in ("", "what is the weather like", "research the market", "send hello to John"):
        assert reflex_plan(prompt) is None, prompt
