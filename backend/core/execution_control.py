"""Trusted host cooperative control & DAG execution engine.

Provides cooperative cancellation tokens, dependency-aware Directed Acyclic Graph (DAG)
task decomposition, conflict-free parallel agent dispatch, and micro-DAG execution.
"""
from dataclasses import dataclass, field
from enum import Enum
import json
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import concurrent.futures
import threading
import time


BROWSER_TOOLS = frozenset({
    'open_url', 'navigate_and_read', 'browser_click', 'browser_fill', 'focus_browser_tab'
})


class ExecutionCancelled(Exception):
    """Raised when cooperative cancellation token is triggered."""
    pass


@dataclass
class StepObservation:
    """Represents a verified observation from an executed step in an iterative loop."""
    iteration: int
    step: int
    tool: str
    agent: str
    observation: Any
    verified: bool = True
    status: str = "VERIFIED"
    error: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        data = {
            "iteration": self.iteration,
            "step": self.step,
            "tool": self.tool,
            "agent": self.agent,
            "observation": self.observation,
            "verified": self.verified,
            "status": self.status,
            "error": self.error,
        }
        if self.parameters is not None:
            data["parameters"] = dict(self.parameters) if isinstance(self.parameters, dict) else self.parameters
        return data


class IterativeLoopController:
    """Coordinates multi-iteration Observe -> Act cycles with trace tracking and safety bounds."""
    def __init__(self, max_iterations: int = 8, sanitizer: Optional[Callable[[str], str]] = None):
        self.max_iterations = max(1, min(max_iterations, 32))
        self.sanitizer = sanitizer
        self.execution_trace: List[Dict[str, Any]] = []
        self.current_iteration = 0

    def add_observation(self, iteration: int, step: int, tool: str, agent: str,
                        output: Any, verified: bool = True, status: str = "VERIFIED",
                        error: Optional[str] = None,
                        parameters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Sanitizes raw output and appends the step observation to the trace."""
        if isinstance(output, dict):
            raw_text = json.dumps(output, ensure_ascii=False, default=str)
        else:
            raw_text = str(output) if output is not None else ""
        clean_text = self.sanitizer(raw_text) if self.sanitizer is not None else raw_text
        clean_error = (
            (self.sanitizer(str(error)) if self.sanitizer is not None else str(error))
            if error is not None else None
        )
        clean_params = dict(parameters) if isinstance(parameters, dict) else None
        obs = StepObservation(
            iteration=iteration,
            step=step,
            tool=tool,
            agent=agent,
            observation=clean_text,
            verified=verified,
            status=status,
            error=clean_error,
            parameters=clean_params,
        )
        obs_dict = obs.to_dict()
        self.execution_trace.append(obs_dict)
        return obs_dict

    def should_continue(self, result: Dict[str, Any]) -> bool:
        """Determines if the iterative loop should continue to the next iteration."""
        if self.current_iteration >= self.max_iterations:
            return False
        if not isinstance(result, dict):
            return False
        status = result.get("status")
        if status in ("FAILED", "ERROR", "BLOCKED", "REFUSE", "PLAN_ERROR", "INVALID_PLAN", "VERIFICATION_FAILED"):
            return False
        decision = result.get("decision")
        if decision == "COMPLETE":
            return False
        if result.get("is_complete") is True:
            return False
        step_mode = result.get("step_mode")
        if step_mode == "ITERATIVE":
            return True
        if status in ("CONTINUE", "STEP_COMPLETED", "RUNNING"):
            return True
        return False

    def get_trace(self) -> List[Dict[str, Any]]:
        return list(self.execution_trace)

    def clear_trace(self) -> None:
        self.execution_trace.clear()
        self.current_iteration = 0


def _normalize_step_params(params: Any) -> str:
    try:
        return json.dumps(params or {}, sort_keys=True, separators=(",", ":"), default=str)
    except Exception:
        return str(params or {})


def detect_step_stagnation(
    execution_trace: Optional[List[Dict[str, Any]]],
    tool: str,
    params: Optional[Dict[str, Any]],
    error: Optional[str],
) -> bool:
    """Guard against infinite ReAct retries on repeated identical (tool, params, error)."""
    if not execution_trace:
        return False
    norm_tool = str(tool or "")
    norm_err = " ".join(str(error or "").split()).casefold()[:160]
    norm_params = _normalize_step_params(params)

    # Check if the immediately prior failed step (with matching stored params)
    # or >=2 prior failed steps match identically.
    matches = 0
    for entry in reversed(execution_trace):
        if not isinstance(entry, dict):
            continue
        if entry.get("verified", True) and entry.get("status") not in ("FAILED", "ERROR"):
            continue
        e_tool = str(entry.get("tool") or "")
        if e_tool != norm_tool:
            continue
        e_err = " ".join(str(entry.get("error") or "").split()).casefold()[:160]
        raw_obs = entry.get("observation")
        e_obs = str(raw_obs or "")
        same_err = bool(norm_err) and (e_err == norm_err or norm_err in e_obs.casefold())
        if not same_err:
            continue

        # Extract stored parameters cleanly from entry or observation fallback
        has_stored_params = False
        same_params = False
        stored_params = None
        if "parameters" in entry and entry.get("parameters") is not None:
            stored_params = entry.get("parameters")
            has_stored_params = True
        elif "params" in entry and entry.get("params") is not None:
            stored_params = entry.get("params")
            has_stored_params = True
        elif isinstance(raw_obs, dict) and ("params" in raw_obs or "parameters" in raw_obs):
            stored_params = raw_obs.get("params") if "params" in raw_obs else raw_obs.get("parameters")
            has_stored_params = stored_params is not None
        elif '"params":' in e_obs or "'params':" in e_obs or '"parameters":' in e_obs:
            has_stored_params = True
            try:
                parsed_obs = json.loads(e_obs)
                if isinstance(parsed_obs, dict):
                    stored_params = parsed_obs.get("params") if "params" in parsed_obs else parsed_obs.get("parameters")
            except Exception:
                stored_params = None
            if stored_params is None:
                same_params = norm_params in e_obs

        if has_stored_params:
            if stored_params is not None:
                same_params = (_normalize_step_params(stored_params) == norm_params)
            if not same_params:
                # Adapted parameters (e.g. #cand_1 vs #cand_2) — not stagnation
                continue
            matches += 1
            if entry is execution_trace[-1] or matches >= 2:
                return True
        else:
            # Legacy caller without stored parameters: never abort on 1st retry
            matches += 1
            if matches >= 2:
                return True
    return False


class NodeStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


@dataclass
class DAGNode:
    step_id: int
    tool: str
    agent: str
    parameters: Dict[str, Any]
    dependencies: Set[int] = field(default_factory=set)
    dependents: Set[int] = field(default_factory=set)
    status: NodeStatus = NodeStatus.PENDING
    result: Any = None
    error: Optional[str] = None
    risk_level: Optional[str] = None
    reasoning: Optional[str] = None


class TaskDAG:
    """Directed Acyclic Graph of execution steps with topological waves and agent concurrency."""
    def __init__(self):
        self.nodes: Dict[int, DAGNode] = {}

    def add_node(self, step_id: int, tool: str, agent: str, parameters: Dict[str, Any],
                 reasoning: Optional[str] = None, risk_level: Optional[str] = None) -> DAGNode:
        dependencies = set()
        for v in parameters.values():
            if isinstance(v, dict) and "from_step" in v:
                dependencies.add(v["from_step"])
        
        # Enforce correct agent dispatching: web navigation tools must strictly route to browser_agent
        if tool in BROWSER_TOOLS:
            agent = "browser_agent"
        elif not agent or agent == "default":
            try:
                from core.tools import TOOLS
                agent = TOOLS[tool].agent if tool in TOOLS else (agent or "os_agent")
            except ImportError:
                agent = agent or "os_agent"

        node = DAGNode(
            step_id=step_id,
            tool=tool,
            agent=agent,
            parameters=dict(parameters),
            dependencies=dependencies,
            reasoning=reasoning,
            risk_level=risk_level
        )
        self.nodes[step_id] = node
        return node

    def build(self) -> None:
        """Validate dependencies and build reverse adjacency (dependents)."""
        for step_id, node in self.nodes.items():
            for dep in node.dependencies:
                if dep not in self.nodes:
                    raise ValueError(f"Step {step_id} references non-existent step {dep}")
                if dep >= step_id:
                    raise ValueError(f"Cycle or forward reference detected: {step_id} -> {dep}")
                self.nodes[dep].dependents.add(step_id)

    def compute_waves(self) -> List[List[int]]:
        """Computes topological execution waves where each wave contains independent steps."""
        in_degrees = {k: len(v.dependencies) for k, v in self.nodes.items()}
        waves = []
        visited = set()

        while len(visited) < len(self.nodes):
            current_wave = [
                step_id for step_id, deg in in_degrees.items()
                if deg == 0 and step_id not in visited
            ]
            if not current_wave:
                raise ValueError("Cyclic dependency detected in task plan")
            waves.append(sorted(current_wave))
            for step_id in current_wave:
                visited.add(step_id)
                for dependent in self.nodes[step_id].dependents:
                    in_degrees[dependent] -= 1

        return waves

    def is_step_ready(self, step_id: int) -> bool:
        node = self.nodes[step_id]
        return all(self.nodes[dep].status == NodeStatus.COMPLETED for dep in node.dependencies)

    def resolve_parameters(self, step_id: int, outputs: Dict[int, Any]) -> Dict[str, Any]:
        """Substitutes bindings {'from_step': N} with resolved outputs from prior steps."""
        resolved = {}
        for k, v in self.nodes[step_id].parameters.items():
            if isinstance(v, dict) and "from_step" in v:
                dep_id = v["from_step"]
                if dep_id not in outputs:
                    raise ValueError(f"Missing output for dependency step {dep_id}")
                resolved[k] = outputs[dep_id]
            else:
                resolved[k] = v
        return resolved


def build_plan_dag(steps: List[Any]) -> TaskDAG:
    """Builds and validates a TaskDAG from a list of plan steps (dicts or objects)."""
    dag = TaskDAG()
    for s in steps:
        if isinstance(s, dict):
            step_id = s["step"]
            tool = s["tool"]
            agent = s.get("agent")
            params = s.get("parameters", {})
            reasoning = s.get("reasoning")
            risk = s.get("risk")
        else:
            step_id = getattr(s, "step")
            tool = getattr(s, "tool")
            agent = getattr(s, "agent", None)
            params = getattr(s, "parameters", {})
            reasoning = getattr(s, "reasoning", None)
            risk = getattr(s, "risk", None)

        if tool in BROWSER_TOOLS:
            agent = "browser_agent"
        elif not agent or agent == "default":
            try:
                from core.tools import TOOLS
                agent = TOOLS[tool].agent if tool in TOOLS else "os_agent"
            except ImportError:
                agent = "os_agent"

        dag.add_node(step_id, tool, agent, params, reasoning=reasoning, risk_level=risk)
    dag.build()
    return dag


class MicroDAGExecutor:
    """Executes a TaskDAG concurrently across orthogonal agents while respecting boundaries."""
    def __init__(self, dag: TaskDAG, step_runner: Callable[[DAGNode, Dict[str, Any]], Tuple[bool, Any]],
                 max_concurrency: int = 4, cancel_check: Optional[Callable[[], bool]] = None):
        self.dag = dag
        self.step_runner = step_runner
        self.max_concurrency = max(1, max_concurrency)
        self.cancel_check = cancel_check
        self.outputs: Dict[int, Any] = {}
        self._agent_locks: Dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _get_agent_lock(self, agent: str) -> threading.Lock:
        with self._locks_guard:
            return self._agent_locks.setdefault(agent, threading.Lock())

    def execute(self) -> Dict[str, Any]:
        """Runs the DAG wave by wave. Independent steps in the same wave run in parallel.
        Steps sharing the same agent acquire that agent's lock to avoid conflicting calls.
        """
        self.dag.build()
        waves = self.dag.compute_waves()

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_concurrency) as pool:
            for wave_idx, wave_steps in enumerate(waves):
                if self.cancel_check and self.cancel_check():
                    raise ExecutionCancelled("Execution cancelled during DAG dispatch")

                if len(wave_steps) == 1:
                    step_id = wave_steps[0]
                    node = self.dag.nodes[step_id]
                    resolved_params = self.dag.resolve_parameters(step_id, self.outputs)
                    node.status = NodeStatus.RUNNING
                    agent_lock = self._get_agent_lock(node.agent)
                    with agent_lock:
                        success, out = self.step_runner(node, resolved_params)
                    if not success:
                        node.status = NodeStatus.FAILED
                        node.error = str(out)
                        return {"success": False, "failed_step": step_id, "error": str(out), "outputs": self.outputs}
                    node.status = NodeStatus.COMPLETED
                    node.result = out
                    self.outputs[step_id] = out
                else:
                    futures = {}
                    for step_id in wave_steps:
                        node = self.dag.nodes[step_id]
                        resolved_params = self.dag.resolve_parameters(step_id, self.outputs)
                        node.status = NodeStatus.RUNNING

                        def _run_node(n=node, params=resolved_params):
                            if self.cancel_check and self.cancel_check():
                                raise ExecutionCancelled()
                            agent_lock = self._get_agent_lock(n.agent)
                            with agent_lock:
                                return n, self.step_runner(n, params)

                        fut = pool.submit(_run_node)
                        futures[fut] = step_id

                    for fut in concurrent.futures.as_completed(futures):
                        try:
                            n, (success, out) = fut.result()
                            if not success:
                                n.status = NodeStatus.FAILED
                                n.error = str(out)
                                return {"success": False, "failed_step": n.step_id, "error": str(out), "outputs": self.outputs}
                            n.status = NodeStatus.COMPLETED
                            n.result = out
                            self.outputs[n.step_id] = out
                        except Exception as e:
                            step_id = futures[fut]
                            self.dag.nodes[step_id].status = NodeStatus.FAILED
                            return {"success": False, "failed_step": step_id, "error": str(e), "outputs": self.outputs}

        return {"success": True, "outputs": self.outputs}
