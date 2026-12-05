import pytest
import re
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


def test_conversational_replies_and_summary():
    """Verify natural conversational acks and output summary synthesis."""
    from core.voice_ack import acknowledgement
    from core.voice_language import summary_response, status_response

    # A: Natural short acks
    ack_ur = acknowledgement(LanguageMode.ROMAN_URDU)
    assert "Haan ji" in ack_ur.visible
    assert "हाँ जी" in ack_ur.speech

    ack_en = acknowledgement(LanguageMode.ENGLISH)
    assert "Got it" in ack_en.visible

    # B: Orchestrator Output Summary
    raw_orchestrator_output = (
        "<think>Inspected filesystem.</think>\n"
        "Found 3 files in the downloads directory. summary.pdf, data.csv, and report.docx.\n"
        "```python\nprint('done')\n```\n* All files are verified."
    )
    summary_ur = summary_response(raw_orchestrator_output, LanguageMode.ROMAN_URDU)
    assert "<think>" not in summary_ur.visible
    assert "```" not in summary_ur.visible
    assert len(summary_ur.visible) <= 180

    summary_en = summary_response(raw_orchestrator_output, LanguageMode.ENGLISH)
    assert "Found 3 files in the downloads directory" in summary_en.visible


def test_devanagari_codeswitch_no_nukta():
    """Verify Devanagari transliteration with Latin inline code-switching and zero nuktas."""
    from core.voice_language import roman_to_devanagari_codeswitch, phonetic_roman_to_devanagari

    # Case 1: Code-switching with English nouns
    mixed = "Haan ji, downloads folder dekh raha hoon, do files mili hain."
    converted = roman_to_devanagari_codeswitch(mixed)

    # Urdu words become Devanagari
    assert "हाँ" in converted
    assert "जी" in converted
    assert "देख" in converted
    assert "रहा" in converted
    assert "हूँ" in converted

    # English words remain strictly Latin inline
    assert "downloads" in converted
    assert "folder" in converted
    assert "files" in converted

    # Zero nukta diacritics (U+093C)
    assert "\u093c" not in converted

    # Case 2: Approval prompt
    approval_prompt = "Is action ke liye screen par approval button click karein."
    approval_converted = roman_to_devanagari_codeswitch(approval_prompt)
    assert "action" in approval_converted
    assert "screen" in approval_converted
    assert "approval" in approval_converted
    assert "button" in approval_converted
    assert "click" in approval_converted
    assert "\u093c" not in approval_converted

    # Case 3: Unseen Roman Urdu words fallback
    unseen_sentence = "samjhao aur bhejdo phir nikal kar batana jab pohnch jao"
    unseen_converted = roman_to_devanagari_codeswitch(unseen_sentence)
    # None of these unseen words should remain in Latin script!
    assert "samjhao" not in unseen_converted
    assert "bhejdo" not in unseen_converted
    assert "nikal" not in unseen_converted
    assert "batana" not in unseen_converted
    assert "pohnch" not in unseen_converted
    assert "\u093c" not in unseen_converted


def test_voice_service_present_task_result_handoff():
    """Verify pre-summarized speech handoff from orchestration."""
    from core.voice import VoiceService
    from types import SimpleNamespace

    mock_backend = SimpleNamespace(
        get_settings=lambda: SimpleNamespace(speech_enabled=False, language=LanguageMode.ROMAN_URDU, voice='female', input_device=None, output_device=None),
        language_preference=lambda: 'roman_urdu',
        task_status=lambda tid: SimpleNamespace(state='COMPLETED'),
        task_output=lambda tid: "Raw orchestrator completed text"
    )
    svc = VoiceService(mock_backend)

    # Pre-summarized handoff
    sid = svc.present_task_result("task-123", "Main ne downloads check kar liya hai.")
    assert sid in svc.sessions
    assert svc.sessions[sid].response_state == 'COMPLETED'
    assert "downloads" in svc.sessions[sid].response
    assert "downloads" in svc.sessions[sid].speech_text
    assert "\u093c" not in svc.sessions[sid].speech_text

    # Sentence-boundary capping up to 280 characters
    long_summary = (
        "Pehli command kamyabi se chal chuki hai. "
        "Doosra step mukammal ho gaya hai aur tamam zaroori files save ho chuki hain. "
        "Yeh teesra jumla kafi lamba hai jo ke do sau assi characters se tajawuz kar raha hai aur is ko sentence boundary par slice ho jana chahiye taake adha adhura jumla na bolay."
    )
    assert len(long_summary) > 280
    sid_long = svc.present_task_result("task-124", long_summary)
    res_text = svc.sessions[sid_long].response
    assert len(res_text) <= 280
    assert res_text.endswith(".")
    assert not res_text.endswith("...")
    assert "Pehli command kamyabi se chal chuki hai." in res_text
    assert "Doosra step mukammal ho gaya hai aur tamam zaroori files save ho chuki hain." in res_text


def test_voice_engines_voice_map():
    """Phase 1C: native Piper ur_PK is primary for Roman Urdu; Kokoro stays for pure English."""
    from core.voice_engines import VOICE_MAP

    assert VOICE_MAP[('roman_urdu', 'male')] == ('piper-male', 'ur_PK-fasih-medium')
    assert VOICE_MAP[('roman_urdu', 'female')] == ('piper-female', 'ur_PK-aegis_female-medium')
    assert VOICE_MAP[('english', 'male')][0] == 'kokoro'
    assert VOICE_MAP[('english', 'female')][0] == 'kokoro'
    # No Hindi Kokoro workaround remains wired for Roman Urdu
    assert VOICE_MAP[('roman_urdu', 'female')][1] not in ('hf_beta', 'hm_omega')


def test_display_transcript_normalizes_scripts_and_variants():
    """Phase 1A: chat echo never shows Devanagari/Arabic script; Whisper roman variants cleaned."""
    from core.voice_language import roman_transcript, display_transcript, normalize_roman_variants

    # Devanagari (whisper hi auto-detect) -> readable Roman Urdu
    deva = "मुझे मौसम बताओ"
    roman = display_transcript(deva, None)
    assert "म" not in roman
    assert "मौसम" not in roman
    assert re.search(r'[mM]ujhe', roman)
    assert re.search(r'bata', roman, re.I)

    # Urdu script -> Roman
    urdu = "میرا نام حنظلہ ہے، آج کا موسم کیسا ہے؟"
    roman_ur = display_transcript(urdu, None)
    assert "می" not in roman_ur
    assert re.search(r'mera', roman_ur, re.I)
    assert "kaisa" in roman_ur.casefold() or "kaise" in roman_ur.casefold()

    # Whisper roman variant shorthands normalized
    assert normalize_roman_variants("mwsm bohot khoobsurat hai") == "mausam bohot khoobsurat hai"
    assert normalize_roman_variants("bht acha") == "bohot acha"
    assert "whatsapp" in normalize_roman_variants("wtsapp par bhej do").casefold()

    # Latin literals (files, URLs, app names) preserved byte-for-byte
    mixed = "LinkedIn par profile check karo aur d:/AURA 1.0/scratch/a.txt parho"
    out = display_transcript(mixed, None)
    assert "LinkedIn" in out
    assert "d:/AURA 1.0/scratch/a.txt" in out

    # Preserves raw semantics guarantee: roman_transcript keeps Latin unchanged
    assert roman_transcript("WhatsApp par Hunzala Jazz ko message bhej do") == \
        "WhatsApp par Hunzala Jazz ko message bhej do"


def test_display_transcript_expanded_variants():
    """Phase 2A.3: the harness-observed Whisper shorthands normalize too."""
    from core.voice_language import normalize_roman_variants
    assert normalize_roman_variants("vaatnsep pr hnjlaa ko miting bhej do") == \
        "whatsapp pr hunzala ko meeting bhej do"
    assert normalize_roman_variants("aajkaa mosm zrwry wqt pr") == "aaj ka mausam zaroori waqt pr"
    assert normalize_roman_variants("kelie bhaitr lokl aayaaee") == "ke liye behtar local aayaaee"
    assert normalize_roman_variants("ruko auraa bas karo") == "ruko aura bas karo"


def test_summary_and_policy_make_zero_extra_llm_calls(monkeypatch):
    """Track 1: a simply verified action uses the deterministic summary + the unified
    Spoken Response Policy - the task never chains a second LLM call for speech."""
    calls = {'n': 0}

    def fake_post(*_a, **_k):
        calls['n'] += 1
        return None

    monkeypatch.setattr('requests.post', fake_post)
    from core.control_plane import summarize_for_speech
    from core.task_consciousness import spoken_response_policy
    from core.voice_language import spoken_expansion

    summary = summarize_for_speech(
        'file likho',
        {'status': 'COMPLETED', 'success': True,
         'steps': [{'tool': 'write_file', 'verified': True, 'status': 'VERIFIED',
                    'result': 'Successfully wrote to D:/x.txt'}]},
    )
    assert summary
    assert calls['n'] == 0, 'deterministic summary must never consult the LLM'

    pol = spoken_response_policy('', 'COMPLETED', [{'window_title': 'LinkedIn', 'site': 'x'}],
                                 language='roman_urdu', summary=summary)
    assert pol['speech']
    assert calls['n'] == 0, 'unified speech policy must never consult the LLM'

    expanded = spoken_expansion(summary, 'roman_urdu')
    assert expanded
    assert calls['n'] == 0, 'deterministic expansion must never consult the LLM'


def test_roman_to_urdu_script_homographs_and_tech():
    """Phase 1C: homograph 'main' before English tech noun is not 'میں'; tech words phonetized."""
    from core.spoken_roman_urdu import roman_to_urdu_script

    # English "main file" -> مین فائل, not میں
    main_file = roman_to_urdu_script("main file open karo")
    assert "مین" in main_file
    assert "فائل" in main_file
    assert "میں" not in main_file

    # Speech "main jaa raha hun" -> میں
    pronoun = roman_to_urdu_script("main jaa raha hun")
    assert "میں" in pronoun

    # Mixed tech + Urdu all in one Urdu script (single Piper voice)
    mixed = roman_to_urdu_script("WhatsApp par message bhej do aur Chrome khulo")
    assert "واٹس ایپ" in mixed
    assert "میسج" in mixed
    assert "کروم" in mixed
    assert "بھیج" in mixed.replace("بھیج دو", "بھیج")
    assert re.fullmatch('[\u0600-\u06ff\\s\u060c\u06d4]+', mixed) is not None


def test_adaptive_vad_silence_timeout():
    """Verify 0.7s default adaptive silence hangover in LaptopInput."""
    from core.voice_audio import LaptopInput

    inp = LaptopInput()
    assert inp.silence_timeout == 0.7


def test_voice_service_endpointing_and_event_emission():
    """Verify automatic endpointing default and live event listener forwarding."""
    from core.voice import VoiceService
    from core.application_contracts import EventKind, ApplicationEvent
    from types import SimpleNamespace

    captured_events = []
    mock_backend = SimpleNamespace(
        get_settings=lambda: SimpleNamespace(
            speech_enabled=True,
            language=LanguageMode.ROMAN_URDU,
            voice='female',
            input_device=None,
            output_device=None,
            speech_acknowledgement=False
        ),
        language_preference=lambda: 'roman_urdu',
        task_status=lambda tid: SimpleNamespace(state='COMPLETED'),
        _listeners=[lambda ev: captured_events.append(ev)]
    )

    svc = VoiceService(mock_backend)
    # Check VAD endpointing default is True (not False)
    assert svc.input.automatic_endpoint is True

    # Check present_task with play_audio=False sets speech_cancel (hardware deconfliction)
    sid = svc.present_task("task-event-1", "downloads folder check karo", play_audio=False)
    session = svc.sessions[sid]
    assert session.speech_cancel.is_set() is True

    # Check _emit forwards SPEECH_STATE to backend listeners
    svc._emit(session, "LISTENING")
    speech_events = [ev for ev in captured_events if ev.kind == EventKind.SPEECH_STATE and ev.state == "LISTENING"]
    assert len(speech_events) > 0
    assert speech_events[0].voice_session_id == sid

    # Verify VOICE_TRANSCRIPT event properties and listener receipt
    with svc.lock:
        session.sequence += 1
        transcript_ev = ApplicationEvent(
            session.task_id or session.id,
            session.sequence,
            EventKind.VOICE_TRANSCRIPT,
            'TRANSCRIBED',
            voice_session_id=session.id,
            stream_id=session.stream_id,
            text="downloads check karo"
        )
        session.events.append(transcript_ev)
        for fn in list(mock_backend._listeners):
            fn(transcript_ev)

    transcript_events = [ev for ev in captured_events if ev.kind == EventKind.VOICE_TRANSCRIPT]
    assert len(transcript_events) > 0
    assert transcript_events[0].text == "downloads check karo"
    assert transcript_events[0].state == "TRANSCRIBED"
    assert transcript_events[0].voice_session_id == sid
