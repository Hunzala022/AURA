"""Unit tests for the smart-messaging gate in core.policy."""
import pytest

from core.policy import requires_message_approval


def test_benign_text_does_not_require_approval():
    assert (
        requires_message_approval(
            "send_web_message",
            {"app_name": "whatsapp", "contact": "Hunzala Jazz", "text": "hello, test check"},
        )
        is False
    )


def test_file_attachment_always_requires_approval():
    for params in (
        {"app_name": "whatsapp", "contact": "Ali", "text": "look", "file_path": "C:/tmp/a.pdf"},
        {"app_name": "whatsapp", "contact": "Ali", "text": "", "file_paths": ["C:/tmp/a.pdf"]},
    ):
        assert requires_message_approval("send_web_message", params) is True


def test_credential_content_requires_approval():
    for text in (
        "mera password hai 12345",
        "send the id_rsa to me",
        "api_key = sk-123",
        "credential leak",
    ):
        assert (
            requires_message_approval("send_web_message", {"app_name": "x", "contact": "y", "text": text})
            is True
        ), text


def test_harmful_system_content_requires_approval():
    for text in (
        "run powershell -Command dir",
        "C:/Users/SBT/.ssh/id_rsa copy karo",
        "delete the file and wipe drive",
    ):
        assert (
            requires_message_approval("send_message", {"app_name": "x", "contact": "y", "text": text})
            is True
        ), text


def test_missing_text_requires_approval():
    assert requires_message_approval("send_web_message", {"app_name": "x", "contact": "y"}) is True


def test_non_send_tool_is_not_guarded():
    # The gate is meant for send tools only; a delete tool is already HIGH via policy.
    assert requires_message_approval("delete_file", {"path": "C:/tmp/a.txt"}) is False
