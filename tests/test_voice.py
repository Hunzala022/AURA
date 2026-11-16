import pytest
import sys
from pathlib import Path

# Add backend and root to sys.path
ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / 'backend'
for p in (ROOT, BACKEND):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from stage3h_bilingual_runtime import repeated_words, degenerate
from core.application_contracts import LanguageMode
from core.voice_language import LanguageResolver
from core.spoken_roman_urdu import roman_to_urdu_script, detect_conversational_language
from core.voice_audio import set_playback_active, is_playback_active, LaptopInput


def test_voice_runtime_guards():
    """Verify core ASR loop and repetition guards."""
    assert repeated_words('a a a a a') is True
    assert repeated_words('hello world how are you') is False
    assert degenerate('repeat ' * 50, [0]) is True


def test_matrix_language_code_switching_classifier():
    """Flaw 3 Fix: Verify verb-anchor parsing for Pakistani English-Urdu code-switching."""
    resolver = LanguageResolver()

    # Case A: Code-switching with English technical nouns + Urdu verb 'karo'
    decision = resolver.resolve("Downloads folder check karo")
    assert decision.language == LanguageMode.ROMAN_URDU
    assert decision.reason == 'matrix_language_verb_anchor'

    # Case B: Punctuation attached to final Urdu verb (e.g. "karo.")
    decision_punct = resolver.resolve("Yeh file open karo.")
    assert decision_punct.language == LanguageMode.ROMAN_URDU

    # Case C: Multiple technical words with Urdu auxiliary
    decision_multi = resolver.resolve("Please summary.pdf read kardo")
    assert decision_multi.language == LanguageMode.ROMAN_URDU

    # Case D: Pure English sentence with English grammar frame and English nouns
    decision_eng = resolver.resolve("Please open the project folder")
    assert decision_eng.language == LanguageMode.ENGLISH
    assert decision_eng.reason in ('english_syntactic_frame', 'default')

    # Case E: English sentence containing the homograph 'main' (e.g. 'main file')
    decision_homograph = resolver.resolve("Open the main file")
    assert decision_homograph.language == LanguageMode.ENGLISH

    # Case F: Native Urdu script
    decision_script = resolver.resolve("کام مکمل ہو گیا")
    assert decision_script.language == LanguageMode.ROMAN_URDU


def test_roman_to_urdu_script_bridge():
    """Flaw 2 Fix: Verify Roman Urdu tokens are mapped to native Urdu script for Piper."""
    roman_text = "Kaam mukammal ho gaya hai"
    urdu_script = roman_to_urdu_script(roman_text)
    # Check that core tokens are transliterated to native Nastaliq/Urdu
    assert "کام" in urdu_script
    assert "ہے" in urdu_script

    roman_ack = "Theek hai, check kar raha hun"
    urdu_ack = roman_to_urdu_script(roman_ack)
    assert "ٹھیک" in urdu_ack
    assert "ہوں" in urdu_ack


def test_hardware_playback_lock_and_acoustic_shield():
    """Flaw 4 Fix: Verify half-duplex playback lock and acoustic decay hangover."""
    # Ensure starting in inactive state
    set_playback_active(False, hangover_sec=0.0)
    assert is_playback_active() is False

    # Activate playback (speakers firing)
    set_playback_active(True)
    assert is_playback_active() is True

    # Finish playback with 0.5s hangover
    set_playback_active(False, hangover_sec=0.5)
    # Should still be active immediately during the 500ms hangover window
    assert is_playback_active() is True

    # Reset
    set_playback_active(False, hangover_sec=0.0)
    assert is_playback_active() is False


def test_voice_service_echo_rejection():
    """Flaw 4 Fix: Verify semantic echo cancellation drops echoed AURA speech."""
    from collections import deque
    from core.voice import VoiceService
    from types import SimpleNamespace

    mock_backend = SimpleNamespace(
        get_settings=lambda: SimpleNamespace(speech_enabled=True, language=LanguageMode.AUTO, voice='female', input_device=None, output_device=None),
        language_preference=lambda: 'roman_urdu'
    )
    svc = VoiceService(mock_backend)

    # Simulate AURA having recently spoken a status response
    svc._record_spoken_response("Aap ka kaam kamyabi se mukammal ho gaya.")
    svc._record_spoken_response("Theek hai, check kar raha hun.")

    # Heard transcript is an acoustic echo of what AURA just said
    assert svc._is_acoustic_echo("Aap ka kaam kamyabi se mukammal ho gaya") is True
    assert svc._is_acoustic_echo("Theek hai check kar raha hun") is True

    # User speaks a genuine new command
    assert svc._is_acoustic_echo("Downloads folder mein recent files dikhao") is False
    assert svc._is_acoustic_echo("Delete deprecated archive") is False
