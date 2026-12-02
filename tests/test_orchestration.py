import pytest
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from contextlib import contextmanager

from unittest.mock import MagicMock

from core.application import (
    ApplicationService, TaskState, ApprovalRequest, ApprovalResponse, ApprovalDecision,
    FastPathClassifier
)
from core.execution_control import (
    TaskDAG, DAGNode, MicroDAGExecutor, build_plan_dag,
    IterativeLoopController, StepObservation, trace_unresolved_action_failures
)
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

    # Test hygiene: stop the service so its worker threads do not hold the
    # interpreter open at process exit (pre-existing leak fixed here).
    app.shutdown(5)
    store.close()


def test_duplicate_approval_dedup_shared_card():
    """Two tasks requesting the identical HIGH action share ONE approval card.

    Re-asking the exact same thing after an approval card is already pending must
    NOT spawn a second identical card; the duplicate waits and consumes the exact
    same outcome (a single Approve grants both, a single Deny stops both).
    """
    store = InMemoryTestStore()

    def dup_pipeline(prompt, **kwargs):
        provider = kwargs.get('approval_provider')
        checkpoint = kwargs.get('checkpoint')
        task_id = kwargs.get('task_id')
        if checkpoint:
            checkpoint('after_planning', None)
        req = ApprovalRequest.create(
            task_id,
            {'tool': 'send_web_message',
             'parameters': {'app_name': 'whatsapp', 'contact': 'Ali', 'text': 'hello test'}},
        )
        resp = provider.request(req)
        if resp.decision == ApprovalDecision.APPROVED:
            return {'status': 'COMPLETED', 'steps': []}
        return {'status': 'BLOCKED', 'steps': []}

    app = ApplicationService(state_store=store, pipeline_executor=dup_pipeline, max_workers=4)
    app.start()
    try:
        t1 = app.submit_task(TaskRequest(text='first', request_id='dedup-01'))
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if app.task_status(t1.task_id).state == TaskState.WAITING_FOR_APPROVAL.value:
                break
            time.sleep(0.05)
        assert app.task_status(t1.task_id).state == TaskState.WAITING_FOR_APPROVAL.value

        # Second task, SAME action, while the first card is still pending.
        t2 = app.submit_task(TaskRequest(text='second', request_id='dedup-02'))
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if app.task_status(t2.task_id).state == TaskState.WAITING_FOR_APPROVAL.value:
                break
            time.sleep(0.05)
        assert app.task_status(t2.task_id).state == TaskState.WAITING_FOR_APPROVAL.value

        # Exactly ONE distinct approval card must exist across both tasks.
        cards = []
        for tid in (t1.task_id, t2.task_id):
            p = app.pending_approval(tid)
            if p is not None:
                cards.append(p)
        assert len(cards) == 1, f'expected one shared card, got {len(cards)}'
        card = cards[0]

        # Granting that ONE card completes BOTH tasks.
        app.submit_approval(t1.task_id, ApprovalResponse(
            request_id=card.request_id, action_digest=card.action_digest,
            decision=ApprovalDecision.APPROVED,
        ))
        # Completion path lazily imports sklearn/scipy on first use (slow cold import).
        deadline = time.monotonic() + 40.0
        for tid in (t1.task_id, t2.task_id):
            while time.monotonic() < deadline:
                if app.task_status(tid).state == TaskState.COMPLETED.value:
                    break
                time.sleep(0.2)
            s = app.task_status(tid)
            assert s.state == TaskState.COMPLETED.value, f'task {tid} state={s.state}'
    finally:
        app.shutdown(5)
        store.close()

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


def test_iterative_loop_controller_unit():
    """Unit test for IterativeLoopController observation sanitization and bounds."""
    ctrl = IterativeLoopController(max_iterations=8, sanitizer=lambda s: s.replace("<script>", "").replace("</script>", ""))
    
    # Add observation
    obs = ctrl.add_observation(
        iteration=1,
        step=1,
        tool="read_file",
        agent="os_agent",
        output="<script>alert(1)</script>Safe file content",
        verified=True
    )
    assert obs["observation"] == "alert(1)Safe file content"
    assert len(ctrl.get_trace()) == 1

    # should_continue checks
    assert ctrl.should_continue({"status": "CONTINUE", "step_mode": "ITERATIVE"}) is True
    assert ctrl.should_continue({"status": "STEP_COMPLETED", "step_mode": "ITERATIVE"}) is True
    assert ctrl.should_continue({"status": "COMPLETED", "decision": "COMPLETE"}) is False
    assert ctrl.should_continue({"status": "FAILED"}) is False
    assert ctrl.should_continue({"status": "BLOCKED"}) is False

    # Max iteration boundary check
    ctrl.current_iteration = 8
    assert ctrl.should_continue({"status": "CONTINUE", "step_mode": "ITERATIVE"}) is False


def test_trace_unresolved_action_failures():
    """B-06 honesty: a failed browser_fill never later verified must be flagged
    even when a later read-only step (navigate_and_read) verified."""
    trace = [
        {'step': 1, 'tool': 'browser_fill', 'agent': 'browser_agent', 'iteration': 1,
         'verified': False, 'error': 'Selector matched no element'},
        {'step': 2, 'tool': 'browser_fill', 'agent': 'browser_agent', 'iteration': 2,
         'verified': False, 'error': 'Selector matched no element'},
        {'step': 3, 'tool': 'navigate_and_read', 'agent': 'browser_agent', 'iteration': 3,
         'verified': True, 'observation': 'page text'},
    ]
    unresolved = trace_unresolved_action_failures(trace)
    assert len(unresolved) == 2
    assert all(u['tool'] == 'browser_fill' for u in unresolved)
    assert unresolved[0]['error'] == 'Selector matched no element'

    # A failure later redeemed by a verified same-tool step is NOT unresolved.
    trace_recovered = [
        {'step': 1, 'tool': 'browser_click', 'agent': 'browser_agent', 'iteration': 1,
         'verified': False, 'error': 'stale'},
        {'step': 2, 'tool': 'browser_click', 'agent': 'browser_agent', 'iteration': 2,
         'verified': True, 'observation': 'clicked'},
    ]
    assert trace_unresolved_action_failures(trace_recovered) == []

    # Non-action tools (e.g. read diagnostics) are outside the guard scope.
    trace_readonly = [
        {'step': 1, 'tool': 'navigate_and_read', 'agent': 'browser_agent', 'iteration': 1,
         'verified': False, 'error': 'fetch failed'},
        {'step': 2, 'tool': 'get_accessibility_snapshot', 'agent': 'browser_agent', 'iteration': 2,
         'verified': True, 'observation': 'aria'},
    ]
    assert trace_unresolved_action_failures(trace_readonly) == []

    # Empty / malformed traces never flag.
    assert trace_unresolved_action_failures(None) == []
    assert trace_unresolved_action_failures([]) == []
    assert trace_unresolved_action_failures('not-a-list') == []


def test_iterative_observe_act_loop_integration():
    """Verify ApplicationService executes multi-iteration Observe -> Act cycles up to completion."""
    store = InMemoryTestStore()
    iterations_run = []

    def mock_iterative_pipeline(prompt, **kwargs):
        iteration = kwargs.get('iteration', 1)
        checkpoint = kwargs.get('checkpoint')
        trace = kwargs.get('execution_trace', [])
        iterations_run.append((iteration, len(trace)))

        if checkpoint:
            checkpoint('before_planning', step=None)
            checkpoint('after_planning', step=None)

        if iteration == 1:
            return {
                'status': 'CONTINUE',
                'step_mode': 'ITERATIVE',
                'decision': 'EXECUTE',
                'steps': [{'step': 1, 'tool': 'search_files_by_name', 'agent': 'os_agent', 'result': 'Found target.txt', 'status': 'VERIFIED'}]
            }
        elif iteration == 2:
            assert len(trace) >= 1
            assert trace[0]['observation'] == 'Found target.txt'
            return {
                'status': 'CONTINUE',
                'step_mode': 'ITERATIVE',
                'decision': 'EXECUTE',
                'steps': [{'step': 2, 'tool': 'read_file', 'agent': 'os_agent', 'result': 'Target text content: AURA', 'status': 'VERIFIED'}]
            }
        else:
            assert len(trace) >= 2
            return {
                'status': 'COMPLETED',
                'step_mode': 'ITERATIVE',
                'decision': 'COMPLETE',
                'summary': 'Successfully found and read target.txt: AURA',
                'steps': []
            }

    app = ApplicationService(state_store=store, pipeline_executor=mock_iterative_pipeline, fast_path_enabled=False)
    app.start()

    status = app.submit_task(TaskRequest(text='Find and read target.txt', request_id='req-iter-001'))
    
    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    final_status = app.task_status(status.task_id)
    assert final_status.state == TaskState.COMPLETED.value
    assert final_status.success is True

    # Validate iterations and trace accumulation
    assert len(iterations_run) == 3
    trace = app.task_trace(status.task_id)
    assert len(trace) == 2
    assert trace[0]['observation'] == 'Found target.txt'
    assert trace[1]['observation'] == 'Target text content: AURA'

    # Validate verified output text
    output = app.task_output(status.task_id)
    assert output == 'Successfully found and read target.txt: AURA'
    assert final_status.output_text == 'Successfully found and read target.txt: AURA'

    app.shutdown(5)
    store.close()


def test_iterative_loop_max_iterations_bound():
    """Verify iterative execution safely halts at max_iterations = 8."""
    store = InMemoryTestStore()
    iteration_count = 0

    def endless_iterative_pipeline(prompt, **kwargs):
        nonlocal iteration_count
        iteration_count += 1
        checkpoint = kwargs.get('checkpoint')
        if checkpoint:
            checkpoint('before_planning', step=None)
            checkpoint('after_planning', step=None)
        return {
            'status': 'CONTINUE',
            'step_mode': 'ITERATIVE',
            'decision': 'EXECUTE',
            'steps': [{'step': iteration_count, 'tool': 'step_tool', 'agent': 'os_agent', 'result': f'step_{iteration_count}_out', 'status': 'VERIFIED'}]
        }

    app = ApplicationService(state_store=store, pipeline_executor=endless_iterative_pipeline, fast_path_enabled=False)
    app.start()

    status = app.submit_task(TaskRequest(text='Endless task', request_id='req-iter-max-001'))
    
    for _ in range(40):
        s = app.task_status(status.task_id)
        if s.state in (TaskState.COMPLETED.value, TaskState.FAILED.value):
            break
        time.sleep(0.05)

    final_status = app.task_status(status.task_id)
    assert final_status.state == TaskState.COMPLETED.value
    # Exactly 8 iterations executed
    assert iteration_count == 8
    trace = app.task_trace(status.task_id)
    assert len(trace) == 8

    app.shutdown(5)
    store.close()


def test_iterative_loop_halts_immediately_on_failure():
    """Verify iterative execution halts immediately on step failure without further iterations."""
    store = InMemoryTestStore()
    executed_iterations = 0

    def failing_pipeline(prompt, **kwargs):
        nonlocal executed_iterations
        executed_iterations += 1
        checkpoint = kwargs.get('checkpoint')
        if checkpoint:
            checkpoint('before_planning', step=None)
            checkpoint('after_planning', step=None)
        if executed_iterations == 1:
            return {
                'status': 'CONTINUE',
                'step_mode': 'ITERATIVE',
                'decision': 'EXECUTE',
                'steps': [{'step': 1, 'tool': 'search', 'agent': 'os_agent', 'result': 'Found file', 'status': 'VERIFIED'}]
            }
        else:
            return {
                'status': 'FAILED',
                'step_mode': 'ITERATIVE',
                'decision': 'EXECUTE',
                'steps': [{'step': 2, 'tool': 'corrupt_action', 'agent': 'os_agent', 'result': 'I/O failure', 'status': 'FAILED'}]
            }

    app = ApplicationService(state_store=store, pipeline_executor=failing_pipeline, fast_path_enabled=False)
    app.start()

    status = app.submit_task(TaskRequest(text='Failing iterative task', request_id='req-fail-iter-001'))
    
    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.FAILED.value:
            break
        time.sleep(0.05)

    final_status = app.task_status(status.task_id)
    assert final_status.state == TaskState.FAILED.value
    assert executed_iterations == 2

    app.shutdown(5)
    store.close()


def test_voice_present_task_result_handoff():
    """Verify verified summaries are passed to VoiceService.present_task_result on task completion."""
    store = InMemoryTestStore()

    def pipeline_with_summary(prompt, **kwargs):
        return {
            'status': 'COMPLETED',
            'summary': 'The temperature in Lahore is 28 degrees Celsius with clear skies.',
            'steps': []
        }

    voice_mock = MagicMock()
    voice_mock.closed = False
    app = ApplicationService(state_store=store, pipeline_executor=pipeline_with_summary, fast_path_enabled=False)
    app._voice = voice_mock
    app.start()

    status = app.submit_task(TaskRequest(text='What is the weather in Lahore?', request_id='req-weather-001'))

    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    assert app.task_status(status.task_id).state == TaskState.COMPLETED.value
    voice_mock.present_task_result.assert_called_with(
        status.task_id,
        'The temperature in Lahore is 28 degrees Celsius with clear skies.'
    )

    app.shutdown(5)
    store.close()


def test_voice_present_task_result_fast_path():
    """Verify fast-path pure dialogue passes conversational answer to present_task_result."""
    store = InMemoryTestStore()
    voice_mock = MagicMock()
    voice_mock.closed = False

    app = ApplicationService(
        state_store=store,
        pipeline_executor=lambda *a, **k: {'status': 'COMPLETED'},
        fast_path_enabled=True,
        conversational_responder=lambda p: "Salam! Main AURA hoon, aap ki kya madad kar sakti hoon?"
    )
    app._voice = voice_mock
    app.start()

    status = app.submit_task(TaskRequest(text='Salam AURA', request_id='req-fast-voice-001'))

    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    assert app.task_status(status.task_id).state == TaskState.COMPLETED.value
    voice_mock.present_task_result.assert_called_with(
        status.task_id,
        "Salam! Main AURA hoon, aap ki kya madad kar sakti hoon?"
    )

    app.shutdown(5)
    store.close()


def test_iterative_loop_halts_on_approval_wait():
    """Verify iterative execution immediately halts when WAITING_FOR_APPROVAL is triggered."""
    store = InMemoryTestStore()
    pipeline_calls = 0

    def gated_pipeline(prompt, **kwargs):
        nonlocal pipeline_calls
        pipeline_calls += 1
        checkpoint = kwargs.get('checkpoint')
        approval_provider = kwargs.get('approval_provider')
        if checkpoint:
            checkpoint('before_planning', step=None)
            checkpoint('after_planning', step=None)

        req = ApprovalRequest.create('task-gate-001', {'tool': 'delete_file', 'parameters': {'path': 'important.doc'}})
        # Request approval (this transitions task state to WAITING_FOR_APPROVAL and blocks)
        threading.Thread(target=lambda: approval_provider.request(req), daemon=True).start()
        time.sleep(0.05)
        return {'status': 'WAITING_FOR_APPROVAL', 'step_mode': 'ITERATIVE'}

    app = ApplicationService(state_store=store, pipeline_executor=gated_pipeline, fast_path_enabled=False)
    app.start()

    status = app.submit_task(TaskRequest(text='Delete file', request_id='req-gate-001'))

    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.WAITING_FOR_APPROVAL.value:
            break
        time.sleep(0.05)

    assert app.task_status(status.task_id).state == TaskState.WAITING_FOR_APPROVAL.value
    # Crucial: pipeline was called only once, did not loop/re-plan while awaiting approval
    assert pipeline_calls == 1

    app.shutdown(5)
    store.close()


def test_planning_lock_acquired_and_released_across_iterations():
    """Verify planning lock is acquired and released cleanly across iterative re-entries."""
    store = InMemoryTestStore()
    lock_states = []

    def tracking_pipeline(prompt, **kwargs):
        iteration = kwargs.get('iteration', 1)
        checkpoint = kwargs.get('checkpoint')
        app_ref = kwargs.get('app_ref')

        # Check lock during planning phase
        checkpoint('before_planning', step=None)
        # In planning phase: planning lock must be held
        # After planning checkpoint:
        checkpoint('after_planning', step=None)

        if iteration < 3:
            return {
                'status': 'CONTINUE',
                'step_mode': 'ITERATIVE',
                'decision': 'EXECUTE',
                'steps': [{'step': iteration, 'tool': 'inspect_state', 'agent': 'os_agent', 'result': f'obs_{iteration}', 'status': 'VERIFIED'}]
            }
        return {
            'status': 'COMPLETED',
            'step_mode': 'ITERATIVE',
            'decision': 'COMPLETE',
            'summary': 'Inspection complete.',
            'steps': []
        }

    app = ApplicationService(state_store=store, pipeline_executor=tracking_pipeline, fast_path_enabled=False)
    app.start()

    status = app.submit_task(TaskRequest(text='Track locks', request_id='req-track-lock-001'))

    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    assert app.task_status(status.task_id).state == TaskState.COMPLETED.value
    # Verify planning lock is free after task completion
    acquired = app._planning_lock.acquire(blocking=False)
    assert acquired is True, "Planning lock was leaked or remained held"
    app._planning_lock.release()

    app.shutdown(5)
    store.close()


def test_multi_step_tool_task_output_text_non_empty():
    """Verify after a multi-step tool task completes, task_output and task_status.output_text are non-empty strings."""
    store = InMemoryTestStore()

    def multi_step_tool_pipeline(prompt, **kwargs):
        checkpoint = kwargs.get('checkpoint')
        if checkpoint:
            checkpoint('before_planning', step=None)
            checkpoint('after_planning', step=None)
        return {
            'status': 'COMPLETED',
            'success': True,
            'steps': [
                {'step': 1, 'tool': 'search_files_by_content', 'agent': 'os_agent', 'result': ['D:/files/confidential.txt'], 'status': 'VERIFIED', 'verified': True},
                {'step': 2, 'tool': 'verify_file', 'agent': 'os_agent', 'result': True, 'status': 'VERIFIED', 'verified': True}
            ]
        }

    app = ApplicationService(state_store=store, pipeline_executor=multi_step_tool_pipeline, fast_path_enabled=False)
    app.start()

    req = TaskRequest(text='Search for confidential files and verify', request_id='req-smoke-c-001')
    status = app.submit_task(req)

    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    final_status = app.task_status(status.task_id)
    assert final_status.state == TaskState.COMPLETED.value
    assert final_status.success is True

    # Verify both app_service.task_output and task_status.output_text are non-empty strings
    out_via_method = app.task_output(status.task_id)
    out_via_status = final_status.output_text

    assert isinstance(out_via_method, str)
    assert len(out_via_method.strip()) > 0
    assert isinstance(out_via_status, str)
    assert len(out_via_status.strip()) > 0
    assert out_via_method == out_via_status

    # Also test ApplicationAPI representation
    api = ApplicationAPI(app)
    api_res = api.call('task_status', {'task_id': status.task_id})
    assert api_res['ok'] is True
    assert api_res['result']['output_text'] == out_via_method

    app.shutdown(5)
    store.close()


def test_multi_step_tool_task_calls_summarize_for_speech_with_prompt_and_result(monkeypatch):
    """Verify summarize_for_speech is called with BOTH task.request.text and enriched result."""
    import sys
    import types
    store = InMemoryTestStore()
    captured_calls = []

    mock_cp = types.ModuleType('core.control_plane')
    def mock_summarize(prompt, result=None):
        captured_calls.append((prompt, result))
        return "I found confidential.txt and verified its contents."
    mock_cp.summarize_for_speech = mock_summarize
    monkeypatch.setitem(sys.modules, 'core.control_plane', mock_cp)

    def multi_step_pipeline(prompt, **kwargs):
        checkpoint = kwargs.get('checkpoint')
        if checkpoint:
            checkpoint('before_planning', step=None)
            checkpoint('after_planning', step=None)
        return {
            'status': 'COMPLETED',
            'success': True,
            'steps': [
                {'step': 1, 'tool': 'search_files_by_content', 'agent': 'os_agent', 'result': ['D:/files/confidential.txt'], 'status': 'VERIFIED', 'verified': True},
                {'step': 2, 'tool': 'verify_file', 'agent': 'os_agent', 'result': True, 'status': 'VERIFIED', 'verified': True}
            ]
        }

    app = ApplicationService(state_store=store, pipeline_executor=multi_step_pipeline, fast_path_enabled=False)
    app.start()

    req = TaskRequest(text='Find files containing passwords', request_id='req-passwords-001')
    status = app.submit_task(req)

    for _ in range(30):
        s = app.task_status(status.task_id)
        if s.state == TaskState.COMPLETED.value:
            break
        time.sleep(0.05)

    final_status = app.task_status(status.task_id)
    assert final_status.state == TaskState.COMPLETED.value
    assert final_status.output_text == "I found confidential.txt and verified its contents."
    assert app.task_output(status.task_id) == "I found confidential.txt and verified its contents."

    # Verify summarize_for_speech was called with BOTH prompt and result containing steps
    assert len(captured_calls) >= 1
    call_prompt, call_res = captured_calls[0]
    assert call_prompt == 'Find files containing passwords'
    assert 'steps' in call_res
    assert len(call_res['steps']) == 2
    assert call_res['steps'][0]['tool'] == 'search_files_by_content'
    assert call_res['last_output'] is True

    app.shutdown(5)
    store.close()


def test_task_recovery_with_empty_text():
    """Verify _Task can be safely instantiated with empty text during startup recovery."""
    from core.application import _Task, TaskStatus
    status = TaskStatus('recovered-001', TaskState.FAILED.value, client_request_id='req-rec-001')
    task = _Task(status=status, text='')
    assert task.request is None
    assert task.text == ''
