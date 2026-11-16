"""
Comprehensive Test Suite for A.U.R.A. 1.0 Reasoning Agent
Specialist: specialist/reasoning-agent

Covers:
1. Intent Contract & Operation Fidelity Verification (core.intent_contract)
2. Pydantic Schema Validation & Inter-Step Backward Binding (core.schema)
3. Planning Proposal Compilation & Repair Envelope (core.planning_proposal)
4. Compact Semantic Interpreter & Bilingual/Roman-Urdu Slicing (core.compact_semantic_interpreter)
5. Planning Trace Context & Telemetry (core.planning_trace)
"""

import sys
from pathlib import Path
import pytest
from pydantic import ValidationError

# Ensure root workspace, backend, contracts, and central backend are importable
_WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
_CENTRAL_BACKEND = Path("D:/AURA 1.0/backend")

for p in (_WORKSPACE_ROOT, _WORKSPACE_ROOT / "backend", _WORKSPACE_ROOT / "contracts", _CENTRAL_BACKEND):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from core.intent_contract import (
    parse_intent,
    parse_clause,
    allowed_tools,
    prohibited_tools,
    validate_plan_tools,
)
from core.schema import ToolCallSchema, PlanStep
from core.planning_proposal import compile_proposal, Proposal, Action
from core.compact_semantic_interpreter import token_table, _slice, expand
from core.planning_trace import collect_planning_trace, record_call


# ==============================================================================
# 1. INTENT CONTRACT & OPERATION FIDELITY
# ==============================================================================

def test_intent_parsing_canonical_single_clause():
    text = (
        'Recognized user request; security approval is separate.\n'
        'copy; source="C:\\\\source\\\\file.txt"; destination="C:\\\\dest\\\\file.txt"'
    )
    intent = parse_intent(text)
    assert intent is not None
    assert intent["canonical"] is True
    assert len(intent["clauses"]) == 1
    assert intent["clauses"][0]["operation"] == "copy"
    assert intent["clauses"][0]["prohibited"] is False
    assert intent["clauses"][0]["parameters"]["source"] == "C:\\source\\file.txt"


def test_intent_parsing_multiple_clauses_with_prohibition():
    text = (
        'Recognized user request; security approval is separate.\n'
        'read; path="C:\\\\logs\\\\app.log"\n'
        'Do not delete; path="C:\\\\logs\\\\app.log"\n'
        'edit; path="C:\\\\logs\\\\app.log"; content="updated"'
    )
    intent = parse_intent(text)
    assert intent is not None
    assert len(intent["clauses"]) == 3
    
    # Check prohibited clause
    prohibited = [c for c in intent["clauses"] if c["prohibited"]]
    assert len(prohibited) == 1
    assert prohibited[0]["operation"] == "delete"
    
    # Prohibited tools set must contain delete_file
    forbidden = prohibited_tools(intent)
    assert "delete_file" in forbidden


def test_intent_parsing_non_canonical_or_empty():
    assert parse_intent("") is None
    assert parse_intent("Just a casual conversation") is None
    
    # Without canonical header
    raw_clause = 'copy; source="C:\\\\a.txt"; destination="C:\\\\b.txt"'
    intent = parse_intent(raw_clause)
    assert intent is not None
    assert intent["canonical"] is False


def test_validate_plan_tools_compatible_execution():
    text = (
        'Recognized user request; security approval is separate.\n'
        'copy; source="C:\\\\data\\\\memo.csv"; destination="C:\\\\backup"'
    )
    intent = parse_intent(text)
    steps = [
        {
            "step": 1,
            "tool": "copy_file",
            "parameters": {
                "source": "C:\\\\data\\\\memo.csv",
                "destination": "C:\\\\backup\\\\memo.csv"
            }
        }
    ]
    ok, outcome, detail = validate_plan_tools(intent, steps)
    assert ok is True
    assert outcome == "compatible"
    assert detail is None


def test_validate_plan_tools_rejects_prohibited_operation():
    text = (
        'Recognized user request; security approval is separate.\n'
        'Do not delete; path="C:\\\\secret.txt"\n'
        'read; path="C:\\\\public.txt"'
    )
    intent = parse_intent(text)
    steps = [
        {"step": 1, "tool": "read_file", "parameters": {"path": "C:\\\\public.txt"}},
        {"step": 2, "tool": "delete_file", "parameters": {"path": "C:\\\\secret.txt"}},
    ]
    ok, outcome, detail = validate_plan_tools(intent, steps)
    assert ok is False
    assert outcome == "prohibited_operation_selected"
    assert detail == "delete_file"


def test_validate_plan_tools_rejects_incomplete_coverage():
    text = (
        'Recognized user request; security approval is separate.\n'
        'read; path="C:\\\\a.txt"\n'
        'copy; source="C:\\\\a.txt"; destination="C:\\\\b.txt"'
    )
    intent = parse_intent(text)
    # Plan only satisfies the first clause, omitting copy
    steps = [
        {"step": 1, "tool": "read_file", "parameters": {"path": "C:\\\\a.txt"}}
    ]
    ok, outcome, detail = validate_plan_tools(intent, steps)
    assert ok is False
    assert outcome == "incomplete_operation_coverage"


def test_validate_plan_tools_rejects_mismatched_tool_or_parameters():
    text = (
        'Recognized user request; security approval is separate.\n'
        'read; path="C:\\\\a.txt"'
    )
    intent = parse_intent(text)
    
    # Wrong tool for read
    steps_wrong_tool = [
        {"step": 1, "tool": "delete_file", "parameters": {"path": "C:\\\\a.txt"}}
    ]
    ok, outcome, detail = validate_plan_tools(intent, steps_wrong_tool)
    assert ok is False
    assert outcome in ("operation_tool_mismatch", "operation_order_mismatch")
    
    # Correct tool, mismatched path parameter
    steps_wrong_path = [
        {"step": 1, "tool": "read_file", "parameters": {"path": "C:\\\\different.txt"}}
    ]
    ok, outcome, detail = validate_plan_tools(intent, steps_wrong_path)
    assert ok is False
    assert outcome == "operation_parameter_mismatch"
    assert detail == "path"


def test_validate_plan_tools_rejects_unsupported_capability():
    text = (
        'Recognized user request; security approval is separate.\n'
        'schedule; time="12:00"'
    )
    intent = parse_intent(text)
    ok, outcome, detail = validate_plan_tools(intent, [])
    assert ok is False
    assert outcome == "unsupported_capability"
    assert "schedule" in detail


# ==============================================================================
# 2. SCHEMA & INTER-STEP BACKWARD BINDING VALIDATION
# ==============================================================================

def test_plan_step_valid_and_auto_assign_agent():
    step = PlanStep(
        step=1,
        tool="write_file",
        parameters={"path": "C:/temp/test.txt", "content": "Hello World"},
        reasoning="Writing user content to target file."
    )
    # write_file is owned by os_agent
    assert step.agent == "os_agent"
    assert step.step == 1
    assert step.tool == "write_file"


def test_plan_step_rejects_invalid_tool_agent():
    with pytest.raises(ValidationError):
        PlanStep(
            step=1,
            tool="write_file",
            parameters={"path": "C:/temp/test.txt", "content": "Hello World"},
            reasoning="Testing invalid agent permission",
            agent="browser_agent"  # Incorrect: write_file belongs to os_agent
        )


def test_plan_step_rejects_extra_fields():
    with pytest.raises(ValidationError):
        PlanStep(
            step=1,
            tool="read_file",
            parameters={"path": "C:/temp/test.txt", "extra_invalid_arg": 123},
            reasoning="Testing extra fields forbidden"
        )


def test_backward_step_binding_success():
    # Step 2 referencing Step 1's content
    step2 = PlanStep(
        step=2,
        tool="write_file",
        parameters={"path": "C:/temp/out.txt", "content": {"from_step": 1}},
        reasoning="Piping step 1 content into step 2"
    )
    assert step2.parameters["content"] == {"from_step": 1}

    schema = ToolCallSchema(
        decision="EXECUTE",
        plan=[
            PlanStep(step=1, tool="read_file", parameters={"path": "C:/temp/in.txt"}, reasoning="Step 1"),
            step2
        ],
        overall_reasoning="Valid 2-step pipeline with verified binding",
        risk="low",
        risk_justification="Authorized paths",
        confidence=1.0
    )
    assert len(schema.plan) == 2


def test_backward_step_binding_rejects_self_or_forward_reference():
    # Step 1 referencing Step 1 (self-reference)
    with pytest.raises(ValidationError):
        ToolCallSchema(
            decision="EXECUTE",
            plan=[
                PlanStep(
                    step=1,
                    tool="write_file",
                    parameters={"path": "C:/temp/out.txt", "content": {"from_step": 1}},
                    reasoning="Illegal self reference"
                )
            ],
            overall_reasoning="Testing invalid binding",
            risk="low",
            risk_justification="Test",
            confidence=0.5
        )

    # Step 1 referencing Step 2 (forward-reference)
    with pytest.raises(ValidationError):
        ToolCallSchema(
            decision="EXECUTE",
            plan=[
                PlanStep(
                    step=1,
                    tool="write_file",
                    parameters={"path": "C:/temp/out.txt", "content": {"from_step": 2}},
                    reasoning="Illegal forward reference"
                ),
                PlanStep(step=2, tool="read_file", parameters={"path": "C:/temp/in.txt"}, reasoning="Step 2")
            ],
            overall_reasoning="Testing forward binding",
            risk="low",
            risk_justification="Test",
            confidence=0.5
        )


def test_backward_step_binding_rejects_disallowed_parameters():
    # Attempting to bind 'path' instead of allowed text fields ('content', 'text', 'expected_content', 'query')
    with pytest.raises(ValidationError):
        PlanStep(
            step=2,
            tool="read_file",
            parameters={"path": {"from_step": 1}},
            reasoning="Illegal binding on path parameter"
        )


def test_tool_call_schema_consecutive_steps_and_decision_consistency():
    # Non-consecutive steps (1, 3) must be rejected
    with pytest.raises(ValidationError):
        ToolCallSchema(
            decision="EXECUTE",
            plan=[
                PlanStep(step=1, tool="read_file", parameters={"path": "C:/a.txt"}, reasoning="Step 1"),
                PlanStep(step=3, tool="read_file", parameters={"path": "C:/b.txt"}, reasoning="Step 3")
            ],
            overall_reasoning="Non consecutive",
            risk="low",
            risk_justification="Test",
            confidence=0.8
        )

    # EXECUTE with empty plan must be rejected
    with pytest.raises(ValidationError):
        ToolCallSchema(
            decision="EXECUTE",
            plan=[],
            overall_reasoning="Contradiction",
            risk="low",
            risk_justification="Test",
            confidence=0.5
        )

    # NO_ACTION with non-empty plan must be rejected
    with pytest.raises(ValidationError):
        ToolCallSchema(
            decision="NO_ACTION",
            plan=[
                PlanStep(step=1, tool="read_file", parameters={"path": "C:/a.txt"}, reasoning="Step 1")
            ],
            overall_reasoning="Contradiction",
            risk="low",
            risk_justification="Test",
            confidence=0.5
        )


# ==============================================================================
# 3. PLANNING PROPOSAL COMPILATION
# ==============================================================================

def test_compile_proposal_valid_execute():
    raw = {
        "decision": "EXECUTE",
        "steps": [
            {"action": "read_file", "arguments": {"path": "C:/data/log.txt"}},
            {"action": "write_file", "arguments": {"path": "C:/data/copy.txt", "content": {"from_step": 1}}}
        ]
    }
    compiled = compile_proposal(raw)
    assert compiled["decision"] == "EXECUTE"
    assert len(compiled["plan"]) == 2
    assert compiled["plan"][0]["step"] == 1
    assert compiled["plan"][0]["tool"] == "read_file"
    assert compiled["plan"][1]["step"] == 2
    assert compiled["plan"][1]["parameters"]["content"] == {"from_step": 1}


def test_compile_proposal_non_execute_decisions():
    for decision in ("CLARIFY", "REFUSE", "NO_ACTION"):
        raw = {"decision": decision, "steps": []}
        compiled = compile_proposal(raw)
        assert compiled["decision"] == decision
        assert compiled["plan"] == []


def test_compile_proposal_extra_fields_rejected():
    raw = {
        "decision": "EXECUTE",
        "steps": [
            {"action": "read_file", "arguments": {"path": "C:/log.txt"}}
        ],
        "unauthorized_field": "injected"
    }
    with pytest.raises(ValidationError):
        compile_proposal(raw)


# ==============================================================================
# 4. COMPACT SEMANTIC INTERPRETER & ROMAN URDU TOKENIZATION
# ==============================================================================

def test_token_table_tokenization_english_and_roman_urdu():
    english_raw = "Copy memo.csv to Downloads"
    en_tokens = token_table(english_raw)
    assert len(en_tokens) == 4
    assert en_tokens[0][0] == "Copy"
    assert en_tokens[1][0] == "memo.csv"

    urdu_raw = "memo.csv Downloads mein copy karo"
    ur_tokens = token_table(urdu_raw)
    words = [t[0] for t in ur_tokens]
    assert words == ["memo.csv", "Downloads", "mein", "copy", "karo"]


def test_slice_exact_reconstruction_and_bounds():
    raw = "memo.csv Downloads mein copy karo"
    tokens = token_table(raw)
    
    # Slice single word "memo.csv"
    val, start = _slice(raw, tokens, 0, 0)
    assert val == "memo.csv"
    assert start == 0
    
    # Slice multi-word span "Downloads mein copy"
    val_multi, start_multi = _slice(raw, tokens, 1, 3)
    assert val_multi == "Downloads mein copy"
    assert start_multi == tokens[1][1]

    # Out of bounds indices must raise ValueError
    with pytest.raises(ValueError):
        _slice(raw, tokens, -1, 0)
    with pytest.raises(ValueError):
        _slice(raw, tokens, 0, 10)
    with pytest.raises(ValueError):
        _slice(raw, tokens, 3, 2)  # Inverted span


def test_expand_compact_proposal_roman_urdu():
    raw = "memo.csv Downloads mein copy karo"
    tokens = token_table(raw)
    compact_data = {
        "a": [
            {
                "o": "copy",
                "t": 3,
                "f": [
                    {"r": "filename", "s": 0, "e": 0},
                    {"r": "destination", "s": 1, "e": 1}
                ]
            }
        ],
        "c": [],
        "u": False
    }
    expanded = expand(raw, compact_data, tokens)
    assert expanded["version"] == 1
    assert len(expanded["actions"]) == 1
    action = expanded["actions"][0]
    assert action["operation"] == "copy"
    assert action["evidence"] == "copy"
    
    fields = {f["role"]: f["value"] for f in action["fields"]}
    assert fields["filename"] == "memo.csv"
    assert fields["destination"] == "Downloads"


def test_expand_rejects_illegal_role_for_operation():
    raw = "read memo.csv to Downloads"
    tokens = token_table(raw)
    
    # 'destination' role is only allowed for 'copy' or 'move', not 'read'
    invalid_data = {
        "a": [
            {
                "o": "read",
                "t": 0,
                "f": [
                    {"r": "filename", "s": 1, "e": 1},
                    {"r": "destination", "s": 3, "e": 3}
                ]
            }
        ]
    }
    with pytest.raises(ValueError, match="Destination role not supported"):
        expand(raw, invalid_data, tokens)


def test_expand_rejects_duplicate_roles():
    raw = "copy memo1.txt memo2.txt to backup"
    tokens = token_table(raw)
    duplicate_data = {
        "a": [
            {
                "o": "copy",
                "t": 0,
                "f": [
                    {"r": "filename", "s": 1, "e": 1},
                    {"r": "filename", "s": 2, "e": 2}  # Duplicate role 'filename'
                ]
            }
        ]
    }
    with pytest.raises(ValueError, match="Compact duplicate role"):
        expand(raw, duplicate_data, tokens)


# ==============================================================================
# 5. PLANNING TRACE & TELEMETRY
# ==============================================================================

def test_planning_trace_collection():
    with collect_planning_trace() as trace_records:
        record_call({"stage": "route", "eval_count": 12, "duration_ms": 140})
        record_call({"stage": "parameters", "eval_count": 28, "duration_ms": 350})
        assert len(trace_records) == 2
        assert trace_records[0]["stage"] == "route"
        assert trace_records[1]["stage"] == "parameters"

    # Outside the context manager, record_call is a safe no-op
    record_call({"stage": "uncollected"})


# ==============================================================================
# 6. CONTEXT PRUNING & OPTIMIZATION (Option B)
# ==============================================================================

def test_prune_memory_context_session_json():
    import json
    from core.planning_proposal import prune_memory_context

    raw_audit = json.dumps({
        "decision": "EXECUTE",
        "status": "COMPLETED",
        "success": True,
        "steps": [
            {
                "step": 1,
                "tool": "read_file",
                "agent": "os_agent",
                "parameters": {"path": "C:/workspace/report.txt"},
                "result": {"status": "SUCCESS", "content": "100 lines of irrelevant file content..."}
            },
            {
                "step": 2,
                "tool": "write_file",
                "agent": "os_agent",
                "parameters": {"path": "C:/workspace/archive.txt", "content": {"from_step": 1}},
                "result": {"status": "SUCCESS"}
            }
        ],
        "warnings": ["Trace buffer flushed"],
        "planner": {"outcome": "execute", "decision": "EXECUTE", "stage": "decision"},
        "latency_seconds": 4.51
    })

    pruned = prune_memory_context(raw_audit)
    assert len(pruned) < len(raw_audit)
    assert "status=COMPLETED" in pruned
    assert "tools=read_file,write_file" in pruned
    assert "C:/workspace/report.txt" in pruned
    assert "100 lines of irrelevant file content" not in pruned
    # Verify significant token reduction (>60% reduction)
    assert len(pruned) < len(raw_audit) * 0.4


def test_prune_memory_context_natural_language_and_bounds():
    from core.planning_proposal import prune_memory_context

    text = "User requested WhatsApp contact John.\nUser preferred output directory is C:/temp."
    pruned = prune_memory_context(text)
    assert "User requested WhatsApp contact John." in pruned
    assert "User preferred output directory is C:/temp." in pruned

    # Empty and whitespace checks
    assert prune_memory_context("") == ""
    assert prune_memory_context("   \n\t  ") == ""


# ==============================================================================
# 7. CONSOLIDATED PLANNER (Option A)
# ==============================================================================

def test_routed_planner_single_pass_delegation(monkeypatch):
    from core.routed_planner import routed_plan

    fake_plan = {
        "decision": "EXECUTE",
        "plan": [{"step": 1, "tool": "read_file", "parameters": {"path": "C:/test.txt"}, "reasoning": "test", "agent": "os_agent"}],
        "overall_reasoning": "test",
        "risk": "low",
        "risk_justification": "test",
        "confidence": 1.0
    }

    # Mock propose to verify single-pass delegation
    monkeypatch.setattr("core.routed_planner.propose", lambda prompt, context="": fake_plan)

    trace = {}
    result = routed_plan("read C:/test.txt", trace=trace, mode="single_pass")
    assert result == fake_plan
    assert trace.get("planner_mode") == "single_pass_proposal"
