"""Deterministic 'use MY current Chrome' intent (Track 3 guaranteed fallback).

The user names their already-open browser ("meri current Chrome mein kholo",
"in my current Chrome") -> open_url must operate the running Chrome (bridge or
single-instance) and NEVER silently launch the separate AURA automation profile.
"""
import pytest

from core.planning_proposal import current_chrome_intent, direct_browser_plan, _multi_open_browser_plan


def _open_url_steps(plan):
    if not plan:
        return []
    return [s for s in plan.get('steps', []) if s.get('action') == 'open_url']


@pytest.mark.parametrize('prompt', [
    'meri current Chrome mein LinkedIn kholo',
    'in my current Chrome open github',
    'current browser mein whatsapp kholo',
    'pehle se khuli hui Chrome mein facebook kholo',
    'apni already open Chrome mein gmail kholo',
    'my Chrome mein linkedin khol de',
])
def test_current_chrome_intent_positive(prompt):
    assert current_chrome_intent(prompt) is True


@pytest.mark.parametrize('prompt', [
    'LinkedIn kholo',
    'open github in Chrome',
    'Chrome mein facebook kholo',
    'vpn chrome mein linkedin kholo',
    'open my browser history',
])
def test_current_chrome_intent_negative(prompt):
    assert current_chrome_intent(prompt) is False


def test_direct_plan_marks_current_chrome():
    plan = direct_browser_plan('meri current Chrome mein LinkedIn kholo')
    steps = _open_url_steps(plan)
    assert len(steps) == 1
    assert steps[0]['arguments'].get('url') == 'https://www.linkedin.com'
    assert steps[0]['arguments'].get('use_current_chrome') is True


def test_direct_plan_unmarked_for_normal_open():
    plan = direct_browser_plan('open linkedin')
    steps = _open_url_steps(plan)
    assert len(steps) == 1
    assert 'use_current_chrome' not in steps[0]['arguments']
    assert steps[0]['arguments'].get('use_current_chrome') is None


def test_multi_open_marks_all_current_chrome():
    plan = _multi_open_browser_plan('meri current Chrome mein github aur linkedin kholo')
    steps = _open_url_steps(plan)
    assert len(steps) == 2
    assert all(s['arguments'].get('use_current_chrome') is True for s in steps)
    urls = {s['arguments']['url'] for s in steps}
    assert urls == {'https://github.com', 'https://www.linkedin.com'}


def test_multi_open_unmarked_for_normal_open():
    plan = _multi_open_browser_plan('open github and linkedin')
    steps = _open_url_steps(plan)
    assert len(steps) == 2
    assert all('use_current_chrome' not in s['arguments'] for s in steps)
