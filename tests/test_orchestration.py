import pytest
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from contextlib import contextmanager

from core.application import (
    ApplicationService, TaskState, ApprovalRequest, ApprovalResponse, ApprovalDecision,
    FastPathClassifier
)
from core.execution_control import TaskDAG, DAGNode, MicroDAGExecutor, build_plan_dag
from core.application_contracts import TaskRequest, EventKind
from core.application_api import ApplicationAPI


class InMemoryTestStore:
    """Isolated thread-safe test store satisfying ApplicationService contract."""
    def __init__(self):
        self._temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self._temp_dir.name) / "test_app.db"
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)

    @contextmanager
    def transaction(self, write=False):
        yield self._conn
        if write:
            self._conn.commit()

    def close(self):
        self._conn.close()
        self._temp_dir.cleanup()


def test_orchestration_service_init():
    app = ApplicationService()
    h = app.health()
    assert h['version'] == 1
    assert h['state'] in ['STOPPED', 'READY']


def test_orchestration_push_events_and_execution():
    store = InMemoryTestStore()
    events_received = []

    def mock_pipeline(prompt, **kwargs):
        return {'status': 'COMPLETED', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=mock_pipeline)
    
    # Test listener registration
    listener = lambda ev: events_received.append(ev)
    app.add_event_listener(listener)
    
    app.start()
    assert app.health()['state'] == 'READY'

    # Submit task
    status = app.submit_task(TaskRequest(text='Write test output', request_id='req-test-001'))
    assert status.task_id is not None
    assert status.state == TaskState.QUEUED.value

    # Wait briefly for worker execution
    time.sleep(0.3)
    final_status = app.task_status(status.task_id)
    assert final_status.state == TaskState.COMPLETED.value
    assert final_status.success is True

    # Validate push events captured (Optimization 2)
    assert len(events_received) >= 3
    states = [e.state for e in events_received]
    assert 'QUEUED' in states
    assert 'PLANNING' in states
    assert 'COMPLETED' in states

    # Validate listener deregistration
    app.remove_event_listener(listener)
    app.shutdown(5)
    store.close()


def test_orchestration_task_cancellation():
    store = InMemoryTestStore()

    # Never-ending or paused pipeline
    def slow_pipeline(prompt, **kwargs):
        time.sleep(2)
        return {'status': 'COMPLETED', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=slow_pipeline)
    app.start()

    status = app.submit_task(TaskRequest(text='Cancelled task', request_id='req-cancel-001'))
    cancelled_status = app.cancel_task(status.task_id)
    assert cancelled_status.state in (TaskState.CANCELLING.value, TaskState.CANCELLED.value)

    app.shutdown(5)
    store.close()


def test_orchestration_api_rpc_interface():
    store = InMemoryTestStore()

    def mock_pipeline(prompt, **kwargs):
        return {'status': 'COMPLETED', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=mock_pipeline)
    app.start()

    api = ApplicationAPI(app)
    health_res = api.call('health', {})
    assert health_res['ok'] is True
    assert health_res['result']['state'] == 'READY'

    submit_res = api.call('submit_task', {'text': 'RPC task', 'request_id': 'req-rpc-01'})
    assert submit_res['ok'] is True
    tid = submit_res['result']['task_id']

    status_res = api.call('task_status', {'task_id': tid})
    assert status_res['ok'] is True
    assert status_res['result']['task_id'] == tid

    app.shutdown(5)
    store.close()


def test_head_of_line_blocking_eliminated():
    """Verify that a task waiting for human approval does NOT block subsequent tasks (HoL unblocking)."""
    store = InMemoryTestStore()
    task2_finished_time = None
    task1_approved_time = None

    def hol_pipeline(prompt, **kwargs):
        provider = kwargs.get('approval_provider')
        checkpoint = kwargs.get('checkpoint')
        task_id = kwargs.get('task_id')
        if checkpoint:
            checkpoint('after_planning', None)
        if prompt == 'NeedsApproval':
            req = ApprovalRequest.create(task_id, {'tool': 'delete_file', 'parameters': {}})
            resp = provider.request(req)
            if resp.decision == ApprovalDecision.APPROVED:
                return {'status': 'COMPLETED', 'steps': []}
            return {'status': 'BLOCKED', 'steps': []}
        else:
            # Fast task
            return {'status': 'COMPLETED', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=hol_pipeline, max_workers=4)
    app.start()

    # 1. Submit Task 1 which requests approval
    t1 = app.submit_task(TaskRequest(text='NeedsApproval', request_id='req-hol-01'))

    # Wait until Task 1 is waiting for approval
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        s1 = app.task_status(t1.task_id)
        if s1.state == TaskState.WAITING_FOR_APPROVAL.value:
            break
        time.sleep(0.05)

    s1 = app.task_status(t1.task_id)
    assert s1.state == TaskState.WAITING_FOR_APPROVAL.value
    assert s1.approval_id is not None

    # 2. Submit Task 2 while Task 1 is still waiting for approval!
    t2 = app.submit_task(TaskRequest(text='FastTask', request_id='req-hol-02'))

    # Wait for Task 2 to complete
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        s2 = app.task_status(t2.task_id)
        if s2.state == TaskState.COMPLETED.value:
            task2_finished_time = time.monotonic()
            break
        time.sleep(0.05)

    s2 = app.task_status(t2.task_id)
    assert s2.state == TaskState.COMPLETED.value
    assert s2.success is True

    # Crucial assertion: Task 1 MUST still be in WAITING_FOR_APPROVAL when Task 2 finishes!
    s1_check = app.task_status(t1.task_id)
    assert s1_check.state == TaskState.WAITING_FOR_APPROVAL.value

    # 3. Now approve Task 1
    pending = app.pending_approval(t1.task_id)
    assert pending is not None
    app.submit_approval(t1.task_id, ApprovalResponse(
        request_id=pending.request_id,
        action_digest=pending.action_digest,
        decision=ApprovalDecision.APPROVED
    ))
    task1_approved_time = time.monotonic()

    # Wait for Task 1 to complete
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        s1 = app.task_status(t1.task_id)
        if s1.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    s1_final = app.task_status(t1.task_id)
    assert s1_final.state == TaskState.COMPLETED.value
    assert s1_final.success is True

    # Verify task 2 finished BEFORE task 1 was approved
    assert task2_finished_time <= task1_approved_time

    app.shutdown(5)
    store.close()


def test_fast_path_classifier_rules():
    """Verify that FastPathClassifier cleanly segments conversational utterances from tool commands."""
    dialogue_samples = [
        "Hello",
        "Hi!",
        "Salam AURA",
        "Assalam o Alaikum",
        "Can you hear me?",
        "Are you online?",
        "Who are you?",
        "Tum kaun ho?",
        "Aap kya kar sakte hain?",
        "Thank you so much",
        "Shukriya",
        "Goodbye",
        "Allah hafiz",
        "How are you?",
        "Tell me a joke",
        "What is quantum computing?"
    ]
    action_samples = [
        "Create a file test.txt",
        "Write hello world into D:\\note.txt",
        "Delete D:\\data\\report.pdf",
        "Search files by name in C:\\Users",
        "Open Chrome and navigate to https://google.com",
        "Send message to Ali on WhatsApp",
        "Hi, please delete D:\\temp.txt",
        "Salam, create directory MyFolder",
        "Copy file a.txt to b.txt",
        "Move folder X to Y"
    ]

    for s in dialogue_samples:
        assert FastPathClassifier.is_pure_dialogue(s) is True, f"Expected pure dialogue for: {s}"

    for s in action_samples:
        assert FastPathClassifier.is_pure_dialogue(s) is False, f"Expected action/tool path for: {s}"


def test_fast_path_conversational_vs_tool_routing():
    """Verify fast-path bypasses heavy planning pipeline for pure dialogue, but routes actions to pipeline."""
    store = InMemoryTestStore()
    pipeline_invoked_for = []

    def tracking_pipeline(prompt, **kwargs):
        pipeline_invoked_for.append(prompt)
        return {'status': 'COMPLETED', 'steps': []}

    def mock_conversational_responder(prompt):
        return f"Hello, I am A.U.R.A. Responding to: {prompt}"

    app = ApplicationService(
        state_store=store,
        pipeline_executor=tracking_pipeline,
        conversational_responder=mock_conversational_responder,
        max_workers=2,
        fast_path_enabled=True
    )
    app.start()

    # 1. Pure dialogue request (Fast-Path)
    dialogue_status = app.submit_task(TaskRequest(text="Can you hear me?", request_id="req-fast-01"))
    
    # Wait for completion
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        s = app.task_status(dialogue_status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    s_dialogue = app.task_status(dialogue_status.task_id)
    assert s_dialogue.state == TaskState.COMPLETED.value
    assert s_dialogue.success is True
    assert s_dialogue.result_status == 'CONVERSATIONAL'
    assert "Can you hear me?" in app.task_output(dialogue_status.task_id)

    # CRITICAL: Pipeline executor MUST NOT have been called for pure dialogue!
    assert "Can you hear me?" not in pipeline_invoked_for

    # 2. Tool action request (Should route to pipeline)
    action_status = app.submit_task(TaskRequest(text="Create file report.txt", request_id="req-action-01"))

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        s = app.task_status(action_status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    s_action = app.task_status(action_status.task_id)
    assert s_action.state == TaskState.COMPLETED.value
    # CRITICAL: Pipeline executor MUST have been invoked for action request!
    assert "Create file report.txt" in pipeline_invoked_for

    # 3. Compound greeting with action (e.g. "Hello, delete file test.txt")
    compound_status = app.submit_task(TaskRequest(text="Hello, delete file test.txt", request_id="req-action-02"))

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        s = app.task_status(compound_status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    s_compound = app.task_status(compound_status.task_id)
    assert s_compound.state == TaskState.COMPLETED.value
    assert "Hello, delete file test.txt" in pipeline_invoked_for

    app.shutdown(5)
    store.close()


def test_micro_dag_wave_computation():
    """Verify TaskDAG computes correct topological waves and extracts parameter dependencies."""
    steps = [
        {"step": 1, "tool": "search_files_by_name", "agent": "os_agent", "parameters": {"pattern": "*.pdf"}},
        {"step": 2, "tool": "navigate_and_read", "agent": "browser_agent", "parameters": {"url": "https://example.com"}},
        {"step": 3, "tool": "write_file", "agent": "os_agent", "parameters": {"path": "out.txt", "content": {"from_step": 2}}},
        {"step": 4, "tool": "send_message", "agent": "comm_agent", "parameters": {"text": {"from_step": 1}}}
    ]
    dag = build_plan_dag(steps)
    waves = dag.compute_waves()
    assert waves == [[1, 2], [3, 4]]


def test_micro_dag_parallel_speedup():
    """Verify independent steps in the same wave execute concurrently in parallel."""
    steps = [
        {"step": 1, "tool": "search_files_by_name", "agent": "os_agent", "parameters": {"pattern": "*.txt"}},
        {"step": 2, "tool": "navigate_and_read", "agent": "browser_agent", "parameters": {"url": "https://site.com"}},
        {"step": 3, "tool": "write_file", "agent": "os_agent", "parameters": {"path": "log.txt", "content": {"from_step": 1}}}
    ]
    dag = build_plan_dag(steps)

    def mock_step_runner(node, params):
        time.sleep(0.15)
        return True, f"output_of_step_{node.step_id}"

    t0 = time.perf_counter()
    executor = MicroDAGExecutor(dag, mock_step_runner, max_concurrency=4)
    result = executor.execute()
    elapsed = time.perf_counter() - t0

    assert result["success"] is True
    assert result["outputs"][1] == "output_of_step_1"
    assert result["outputs"][2] == "output_of_step_2"
    assert result["outputs"][3] == "output_of_step_3"

    # Concurrency verification: Wave 1 (steps 1 & 2) in ~0.15s, Wave 2 (step 3) in ~0.15s => total ~0.30s (< 0.40s)
    assert elapsed < 0.40, f"Expected concurrent execution < 0.40s, got {elapsed:.3f}s"


def test_micro_dag_agent_conflict_serialization():
    """Verify steps in same wave sharing the same agent acquire the agent lock and serialize."""
    steps = [
        {"step": 1, "tool": "navigate_and_read", "agent": "browser_agent", "parameters": {"url": "https://a.com"}},
        {"step": 2, "tool": "browser_click", "agent": "browser_agent", "parameters": {"url": "https://b.com"}}
    ]
    dag = build_plan_dag(steps)
    active_in_agent = 0
    max_active_in_agent = 0
    lock = threading.Lock()

    def mock_step_runner(node, params):
        nonlocal active_in_agent, max_active_in_agent
        with lock:
            active_in_agent += 1
            if active_in_agent > max_active_in_agent:
                max_active_in_agent = active_in_agent
        time.sleep(0.05)
        with lock:
            active_in_agent -= 1
        return True, f"ok_{node.step_id}"

    executor = MicroDAGExecutor(dag, mock_step_runner, max_concurrency=4)
    result = executor.execute()

    assert result["success"] is True
    # Crucial assertion: Browser agent was never accessed by > 1 thread simultaneously
    assert max_active_in_agent == 1


def test_micro_dag_failure_halting():
    """Verify that failure in an earlier wave safely halts execution and skips dependent steps."""
    steps = [
        {"step": 1, "tool": "search_files_by_name", "agent": "os_agent", "parameters": {"pattern": "*.txt"}},
        {"step": 2, "tool": "write_file", "agent": "os_agent", "parameters": {"content": {"from_step": 1}}}
    ]
    dag = build_plan_dag(steps)

    def failing_runner(node, params):
        if node.step_id == 1:
            return False, "Disk IO error"
        return True, "should_not_run"

    executor = MicroDAGExecutor(dag, failing_runner, max_concurrency=2)
    result = executor.execute()

    assert result["success"] is False
    assert result["failed_step"] == 1
    assert "Disk IO error" in result["error"]
    assert 2 not in result["outputs"]


def test_application_service_create_dag_executor():
    """Verify ApplicationService factory method for creating MicroDAGExecutor."""
    app = ApplicationService()
    steps = [
        {"step": 1, "tool": "search_files_by_name", "agent": "os_agent", "parameters": {}},
        {"step": 2, "tool": "navigate_and_read", "agent": "browser_agent", "parameters": {}}
    ]
    executor = app.create_dag_executor(steps, lambda node, p: (True, "done"), max_concurrency=2)
    res = executor.execute()
    assert res["success"] is True
    assert res["outputs"][1] == "done"
    assert res["outputs"][2] == "done"
