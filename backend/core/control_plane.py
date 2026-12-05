"""Plan -> validate -> permission -> policy -> approval -> execute -> verify -> audit."""
import json
import os
import re
import time
import requests
from core.schema import ToolCallSchema
from core.prompt import BASE_SYSTEM_PROMPT
from core.tools import AGENT_REGISTRY, TOOLS, validate_parameters
from core.policy import evaluate_risk, authorize_high_risk_action, canonical_message_action_key
from core.intent_contract import parse_intent, validate_plan_tools
from core.verification import (
    before_action, verify_action,
    capture_pre_action_observation, capture_post_action_observation,
)
from core.sanitization import sanitize_content
from core.execution_control import sanitize_step_parameters, trace_completed_cleanly
from core.reasoning import ReasoningJudge
from core import inference


def _comm_auto_allow(tool, params):
    """Smart messaging: skip the card for a benign message to a confirmed recipient.

    Confirmation is remembered once after any prior approved dispatch to the exact
    (platform, recipient). File/attachment or credential/harmful content never
    auto-allows regardless of history.
    """
    if tool not in ('send_message', 'send_web_message'):
        return False
    try:
        from core.policy import requires_message_approval
        if requires_message_approval(tool, params):
            return False
        from core.preferences import shared_store
        store = shared_store()
        platform = str(params.get('app_name') or params.get('platform') or '').strip().casefold()
        recipient = str(params.get('contact') or params.get('recipient') or '').strip().casefold()
        if not platform or not recipient:
            return False
        return store.get('comm_confirm', f'{platform}::{recipient}') is not None
    except Exception:
        return False


def _record_comm_confirmation(tool, params):
    """Persist the one-time recipient confirmation after an approved dispatch."""
    if tool not in ('send_message', 'send_web_message'):
        return
    try:
        from core.preferences import shared_store
        store = shared_store()
        platform = str(params.get('app_name') or params.get('platform') or '').strip().casefold()
        recipient = str(params.get('contact') or params.get('recipient') or '').strip().casefold()
        if platform and recipient:
            store.set('comm_confirm', f'{platform}::{recipient}', 'confirmed')
    except Exception:
        pass

# Single canonical endpoint: llama-server on 8080 by default. Ollama (:11434)
# is only used when the operator explicitly sets AURA_INFERENCE_URL.
AURA_INFERENCE_URL = inference.AURA_INFERENCE_URL
OLLAMA_API = AURA_INFERENCE_URL
MODEL_NAME = inference.MODEL_NAME
MAX_CONTEXT_TOKENS = int(os.environ.get('AURA_MAX_CONTEXT_TOKENS', '65536'))
PLAN_OPTIONS = {
    'temperature': 0,
    'num_ctx': int(os.environ.get('AURA_NUM_CTX', '32768')),
    'num_predict': 768,
    'keep_alive': -1,
}

def _normalize_system_messages(messages):
    """llama-server's (and some Ollama) chat templates require EXACTLY ONE leading
    system message. Memory context appended as a second 'system' turn makes the
    raw Jinja template raise 'System message must be at the beginning' (HTTP 500),
    which previously killed planning after the memory gate and produced a fabricated
    failure. Merge every system turn into a single leading system message, keeping
    all non-system turns in their original order."""
    if not messages:
        return messages
    first_system_index = None
    merged = []
    system_parts = []
    for msg in messages:
        if isinstance(msg, dict) and msg.get('role') == 'system':
            if first_system_index is None:
                first_system_index = len(merged)
                merged.append(msg)
            else:
                content = msg.get('content', '')
                last = merged[-1]
                prev = last.get('content', '')
                merged[-1] = {**last, 'content': (str(prev) + '\n\n' + str(content)) if prev else str(content)}
        else:
            merged.append(msg)
    return merged


def _model_request(messages, purpose='plan', *, schema=None):
    """Shared production inference with opt-in real first-token measurements (supports llama-server & Ollama)."""
    from core.planning_trace import record_call
    messages = _normalize_system_messages(messages)
    started = time.perf_counter()
    first = None
    content = ''
    final = {}
    raw = None
    error = None
    response = None
    # P6: when the deep tier is enabled, mark the hot tier as generating so the
    # 9B never overlaps the 4B (this 6GB box cannot run two generations at once).
    try:
        from core.deep_tier import deep_enabled, set_hot_active
        deep_on = deep_enabled()
    except Exception:
        deep_on = False
    if deep_on:
        set_hot_active(True)
    try:
        base_url = AURA_INFERENCE_URL.rstrip('/')
        # Strictly target llama-server unless user explicitly configured Ollama (:11434)
        is_ollama = inference.IS_OLLAMA
        is_llama_server = not is_ollama

        if is_llama_server:
            endpoint = f"{base_url}/v1/chat/completions"
            body = {
                'model': MODEL_NAME,
                'messages': messages,
                'stream': True,
                'stream_options': {'include_usage': True},
                'temperature': PLAN_OPTIONS.get('temperature', 0),
                'max_tokens': PLAN_OPTIONS.get('num_predict', 768),
                'chat_template_kwargs': {'enable_thinking': False},
            }
            if schema:
                body['response_format'] = {'type': 'json_object', 'schema': schema}

            response = requests.post(endpoint, json=body, timeout=180, stream=True)
            response.raise_for_status()

            eval_count = 0
            usage_prompt = None
            usage_completion = None
            for line in response.iter_lines():
                if time.perf_counter() - started > 180:
                    raise TimeoutError('Planning deadline exceeded')
                if not line:
                    continue
                decoded = line.decode('utf-8') if isinstance(line, bytes) else line
                if not decoded.startswith('data: '):
                    continue
                data_str = decoded[6:].strip()
                if data_str == '[DONE]':
                    break
                chunk = json.loads(data_str)
                usage_chunk = chunk.get('usage')
                if isinstance(usage_chunk, dict):
                    if usage_chunk.get('prompt_tokens') is not None:
                        usage_prompt = usage_chunk.get('prompt_tokens')
                    if usage_chunk.get('completion_tokens') is not None:
                        usage_completion = usage_chunk.get('completion_tokens')
                choices = chunk.get('choices') or []
                delta = (choices[0].get('delta', {}) if choices else {})
                tok = delta.get('content') or ''
                if first is None and tok:
                    first = time.perf_counter() - started
                content += tok
                if tok:
                    eval_count += 1
            final = {
                'eval_count': usage_completion if usage_completion is not None else eval_count,
                'prompt_eval_count': usage_prompt,
                'eval_duration': (time.perf_counter() - started) * 1e9,
                'done_reason': 'stop',
            }
        else:
            endpoint = f"{base_url}/api/chat"
            response = requests.post(
                endpoint,
                json={
                    'model': MODEL_NAME,
                    'messages': messages,
                    'stream': True,
                    'think': False,
                    'format': schema or ToolCallSchema.model_json_schema(),
                    'options': PLAN_OPTIONS,
                },
                timeout=180,
                stream=True,
            )
            response.raise_for_status()
            for line in response.iter_lines():
                if time.perf_counter() - started > 180:
                    raise TimeoutError('Planning deadline exceeded')
                if not line:
                    continue
                chunk = json.loads(line)
                if chunk.get('error'):
                    raise ValueError('Inference backend rejected request')
                message = chunk.get('message', {})
                if first is None and (message.get('content') or message.get('thinking')):
                    first = time.perf_counter() - started
                content += message.get('content', '')
                if chunk.get('done'):
                    final = chunk
            if not final:
                raise ValueError('Incomplete inference stream')

        cleaned_content = re.sub(r'<think>.*?</think>', '', content, flags=re.DOTALL).strip()
        raw = json.loads(cleaned_content or content)
        return raw
    except Exception as exc:
        error = type(exc).__name__
        raise
    finally:
        if deep_on:
            try:
                set_hot_active(False)
            except Exception:
                pass
        if response is not None:response.close()
        duration=final.get('eval_duration')
        record_call({'purpose':purpose,'elapsed_seconds':time.perf_counter()-started,
                     'request_started_monotonic':started,
                     'ttft_seconds':first,'raw_plan':raw,'raw_text':content if raw is None else None,
                     'error':error,'eval_count':final.get('eval_count'),
                     'tokens_per_second':final.get('eval_count',0)/(duration/1e9) if duration else None,
                     'done_reason':final.get('done_reason'),
                     'prompt_eval_count':final.get('prompt_eval_count')})
class TaskStateManager:
    def __init__(self):
        self.current_task=None; self.plan=[]; self.current_step=0; self.history=[]
    def load_plan(self,task,plan):
        self.current_task=task; self.plan=plan; self.current_step=0; self.history=[]
    def get_next_step(self):
        return self.plan[self.current_step] if self.current_step<len(self.plan) else None
    def mark_step_complete(self,result):
        self.history.append({'step':self.current_step+1,'result':result});self.current_step+=1
def generate_plan(prompt_text, memory_context='', *, execution_trace=None, iteration=1):
    """Model chooses decisions/tools/arguments; compile only derived metadata."""
    from core.planning_proposal import propose
    try:
        return propose(prompt_text, memory_context, execution_trace=execution_trace, iteration=iteration)
    except TypeError:
        return propose(prompt_text, memory_context)

def _plan_digest(steps):
    """Stable digest of the validated plan that is actually dispatched."""
    import hashlib
    body=json.dumps([{'step':s['step'],'tool':s['tool'],'agent':s['agent'],'parameters':s['parameters']} for s in steps],
                    sort_keys=True,separators=(',',':'),ensure_ascii=False,default=str)
    return hashlib.sha256(body.encode()).hexdigest()

def _memory():
    from core.storage_selection import production_memory
    return production_memory()

_preferences_singleton = None
def preferences_store():
    """Process-wide preference store (encrypted habit memory)."""
    global _preferences_singleton
    if _preferences_singleton is None:
        from core.preferences import shared_store
        _preferences_singleton = shared_store()
    return _preferences_singleton

def _learn_from_step(tool, params, success=True):
    """Auto-learn habits from VERIFIED steps so AURA never re-asks.

    browser_agent success => the app is web; comm_agent/desktop success => app
    is desktop; a verified web message also confirms the exact contact display
    name. Failures never teach anything (no hallucinated habits).
    """
    try:
        prefs = preferences_store()
    except Exception:
        return
    if not success:
        return
    try:
        app = str(params.get('app_name') or '').strip()
        if tool == 'send_web_message':
            if app:
                prefs.remember_app_mode(app, 'web')
            canonical = str(params.get('recipient_control_name') or params.get('contact') or '').strip()
            alias = str(params.get('contact') or '').strip()
            if app and canonical and alias:
                prefs.remember_contact(app, alias, canonical)
        elif tool == 'send_message':
            if app:
                prefs.remember_app_mode(app, 'desktop')
            canonical = str(params.get('recipient_control_name') or '').strip()
            alias = str(params.get('contact') or '').strip()
            if app and canonical and alias:
                prefs.remember_contact(app, alias, canonical)
        elif tool == 'open_application':
            if app:
                prefs.remember_app_mode(app, 'desktop')
        elif tool in ('open_url', 'navigate_and_read', 'browser_click', 'browser_fill', 'focus_browser_tab'):
            url = str(params.get('url') or '').casefold()
            alias = None
            for candidate in ('whatsapp', 'facebook', 'instagram', 'telegram', 'discord', 'slack', 'teams', 'linkedin'):
                if candidate in url:
                    alias = candidate
                    break
            if alias:
                prefs.remember_app_mode(alias, 'web')
            elif app:
                prefs.remember_app_mode(app, 'web')
    except Exception:
        pass


_RECOVERABLE_REACT_TOOLS = frozenset({
    'open_url', 'browser_click', 'browser_fill', 'browser_scroll',
    'focus_browser_tab', 'get_accessibility_snapshot', 'navigate_and_read',
    'click_ui_element', 'click_at_coordinates', 'type_in_window',
    'open_application', 'read_ui_tree', 'vision_locate_element',
})
_NON_RECOVERABLE_ERROR_MARKERS = (
    'ssrf', 'private ip', 'loopback', 'blocked by security policy',
    'disallowed', 'denied', 'unauthorized', 'unknown tool',
    'unsupported_attachment', 'invalid url', 'invalid_request',
    'scheme must be', 'metadata endpoint',
)
_FOLLOWUP_ACTION_RE = re.compile(
    r'\b('
    r'click|fill|type|enter|submit|send|reply|message|search|select|choose|press|tap|dismiss|close|accept|login|sign\s+in|'
    r'read|check|post|comment|dm|dms|inbox|view|upload|download|chat|'
    r'bhej|bhejo|bhejna|likh|likho|kholo|dekho|dekh|parh|parho|padh|padho|dhundo|karo|karna|batao|bata'
    r')\b',
    re.IGNORECASE,
)


def _is_recoverable_failure(step, params, output, post_obs, intent, iter_num, prior_trace):
    from core.execution_control import detect_step_stagnation
    if intent is not None or iter_num >= 8:
        return False
    if isinstance(post_obs, dict) and post_obs.get('login_required'):
        return False
    if step.tool not in _RECOVERABLE_REACT_TOOLS:
        return False
    err_low = str(output or '').casefold()
    if any(tok in err_low for tok in _NON_RECOVERABLE_ERROR_MARKERS):
        return False
    if detect_step_stagnation(prior_trace, step.tool, params, str(output or '')):
        return False
    return True


def _prompt_requests_followup_action(user_prompt: str, current_tool: str) -> bool:
    low = (user_prompt or '').casefold()
    if not _FOLLOWUP_ACTION_RE.search(low):
        return False
    if current_tool == 'read_ui_tree' and re.search(r'\b(read|show|list)\b.*\b(ui\s+tree|controls)\b', low) and not re.search(r'\b(click|type|fill|press|send|submit)\b', low):
        return False
    if current_tool == 'get_accessibility_snapshot' and re.search(r'\b(accessibility|snapshot|aria)\b', low) and not re.search(r'\b(click|type|fill|press|send|submit)\b', low):
        return False
    return True


def execute_pipeline(user_prompt, *, memory_factory=None, allowed_agents=None, approval_provider=None, event_sink=None, task_id=None, checkpoint=None, execution_trace=None, iteration=1, approved_tokens=None):
    from agents.browser_agent import browser_session
    with browser_session():
        return _execute_pipeline(
            user_prompt,
            memory_factory=memory_factory,
            allowed_agents=allowed_agents,
            approval_provider=approval_provider,
            event_sink=event_sink,
            task_id=task_id,
            checkpoint=checkpoint,
            execution_trace=execution_trace,
            iteration=iteration,
            approved_tokens=approved_tokens,
        )

def _execute_pipeline(user_prompt, *, memory_factory=None, allowed_agents=None, approval_provider=None, event_sink=None, task_id=None, checkpoint=None, execution_trace=None, iteration=1, approved_tokens=None):
    """Trusted caller supplies permission scope/dependencies; they are never model fields."""
    start=time.perf_counter()
    user_prompt = sanitize_content(user_prompt or '')
    try:
        iter_num = max(1, int(iteration or 1))
    except Exception:
        iter_num = 1
    prior_trace = list(execution_trace) if isinstance(execution_trace, list) else []
    is_iterative_context = bool(prior_trace) or iter_num > 1
    result={
        'decision':None,
        'status':'ERROR',
        'success':False,
        'step_mode':'ITERATIVE' if is_iterative_context else 'BATCH',
        'is_complete':False,
        'steps':[],
        'error':None,
        'warnings':[],
        'planner':None,
    }
    from uuid import uuid4
    from core.application_contracts import ApplicationEvent, EventKind
    from core.approval import ApprovalRequest, ApprovalDecision, request_approval
    from core.execution_control import ExecutionCancelled
    task_id=task_id or str(uuid4());sequence=0
    def emit(kind,state,**fields):
        nonlocal sequence
        sequence+=1
        if event_sink is not None:
            try:event_sink.publish(ApplicationEvent(task_id,sequence,kind,state,**fields))
            except Exception:
                if 'Event observer unavailable' not in result['warnings']:
                    result['warnings'].append('Event observer unavailable')
    emit(EventKind.TASK_STATE,'PLANNING')
    memory=None
    def finish(status,error=None):
        result['status']=status;result['success']=status=='COMPLETED';result['error']=error
        result['latency_seconds']=time.perf_counter()-start
        if memory is not None:
            try:memory.log_session('control_plane',user_prompt,json.dumps(result))
            except Exception:
                result.update(status='AUDIT_ERROR',success=False,error='Final session audit failed; side effects may already exist')
        if result['error']:
            emit(EventKind.ERROR, result['status'], text=str(result['error'])[:500])
        emit(EventKind.TASK_STATE,result['status'])
        return result
    try:
        memory=(memory_factory or _memory)()
        if memory is None: return finish('AUDIT_ERROR','Audit storage unavailable')
    except Exception:
        return finish('AUDIT_ERROR','Audit storage unavailable')
    def check(phase, step=None):
        if checkpoint is not None:checkpoint(phase,step)
    # S4.3: deterministic-first judge. The local-model opinion is only consulted
    # when the plan (or a step) is HIGH risk or a verification fails — simple
    # LOW/MEDIUM verified actions never spend a blocking LLM call on judgement.
    judge = ReasoningJudge(model_opinion=False)
    input_judgment = judge.judge('user_input', user_prompt or '')
    result['judgment']={'stage':'input','verdict':input_judgment.verdict,
                        'confidence':input_judgment.confidence,'reason':input_judgment.reason}
    if input_judgment.verdict == 'FAIL':
        return finish('INVALID_PLAN', f'Reasoning judge rejected user input: {input_judgment.reason}')
    context=''
    try:check('before_planning')
    except ExecutionCancelled:return finish('CANCELLED')
    try:context='\n'.join(memory.retrieve_memory(user_prompt,n_results=2))
    except Exception:result['warnings'].append('Memory retrieval unavailable')
    # Preference/habit memory: user-taught facts (app mode, contact names,
    # chosen profiles) are consulted before planning so the planner resolves
    # them from memory instead of asking again or guessing.
    try:
        pref_facts = preferences_store().facts_for_prompt(user_prompt)
        if pref_facts:
            context = (context + '\n' + pref_facts).strip()
    except Exception:
        result['warnings'].append('Preference store unavailable')
    try:
        raw=generate_plan(user_prompt,context,execution_trace=prior_trace,iteration=iter_num)
        check('after_planning')
    except ExecutionCancelled:return finish('CANCELLED')
    except Exception:result['planner']={'outcome':'planner_error','stage':'inference'};return finish('PLAN_ERROR','Planner failed')
    if raw is None:
        result['planner']={'outcome':'model_contract_failure','stage':'proposal'}
        return finish('PLAN_ERROR','Planner returned no valid proposal')
    try:
        plan=ToolCallSchema.model_validate(raw)
        scope=set(AGENT_REGISTRY) if allowed_agents is None else set(allowed_agents)
        for step in plan.plan:
            if step.agent not in scope:raise PermissionError('Agent is outside caller permissions')
            if step.tool not in AGENT_REGISTRY.get(step.agent,{}):raise PermissionError('Tool is not registered to agent')
    except Exception as error:
        result['planner']={'outcome':'invalid_plan','stage':'validation','error_class':type(error).__name__}
        return finish('INVALID_PLAN','Plan failed contract or agent permission validation')
    result['decision']=plan.decision
    result['planner']={'outcome':('clarify' if plan.decision=='CLARIFY' else plan.decision.lower()),'decision':plan.decision,'stage':'decision'}

    intent=parse_intent(user_prompt)
    result['intent']={'canonical':intent['canonical'],'clauses':intent['clauses']} if intent else None
    if intent is not None:
        result['step_mode']='BATCH'
    if plan.decision=='NO_ACTION' and intent and any(not c['prohibited'] for c in intent['clauses']):
        return finish('INVALID_PLAN','Requested operation cannot be completed by NO_ACTION')
    if plan.decision=='NO_ACTION' and is_iterative_context:
        if trace_completed_cleanly(prior_trace):
            result['step_mode']='ITERATIVE'
            result['decision']='COMPLETE'
            result['is_complete']=True
            return finish('COMPLETED')
        last_err = ''
        for t in reversed(prior_trace):
            if isinstance(t, dict) and not t.get('verified', False):
                cand_err = t.get('error') or t.get('observation')
                if cand_err:
                    last_err = str(cand_err).strip()
                    break
        if not last_err:
            for t in reversed(prior_trace):
                if isinstance(t, dict):
                    cand_err = t.get('error') or t.get('observation')
                    if cand_err:
                        last_err = str(cand_err).strip()
                        break
        result['step_mode']='ITERATIVE'
        result['is_complete']=False
        fail_msg = (
            f"Task stopped with NO_ACTION after failed prior step: {last_err}"
            if last_err else
            "Task stopped with NO_ACTION after prior steps without any verified success"
        )
        return finish('FAILED', fail_msg)
    if plan.decision!='EXECUTE':
        result['is_complete']=True
        return finish(plan.decision)

    # If any planned step is HIGH risk, allow the judge its bounded model opinion
    # for the extra assurance (still never authorizes — policy does that).
    try:
        from core.policy import evaluate_risk as _eval_risk
        plan_high = any(_eval_risk(step.tool, step.parameters or {}) == 'HIGH' for step in plan.plan)
    except Exception:
        plan_high = False
    if plan_high:
        judge = ReasoningJudge(model_opinion=True)

    # Independent reasoning gate: the plan must be internally consistent before any
    # approval or side effect. The judge can reject; it cannot authorize.
    judgment = judge.judge('plan', plan)
    result['judgment']={'stage':'plan','verdict':judgment.verdict,
                        'confidence':judgment.confidence,'reason':judgment.reason}
    if judgment.verdict == 'FAIL':
        return finish('INVALID_PLAN', f'Reasoning judge rejected plan: {judgment.reason}')
    # Deterministic operation fidelity: the model may choose tools, but it may not
    # substitute a different operation, serve a prohibited one, or satisfy only part
    # of a compound request. This can reject a plan; it can never authorize one.
    steps=[step.model_dump() for step in plan.plan]
    compatible,outcome,detail=validate_plan_tools(intent,steps)
    if not compatible:
        result['planner']={'outcome':outcome,'stage':'operation_fidelity','detail':detail,'decision':plan.decision}
        return finish('INVALID_PLAN','Plan does not serve the verified operation')
    result['plan']={'digest':_plan_digest(steps),'steps':[{'step':s['step'],'tool':s['tool'],
                                                             'agent':s['agent'],'parameters':sanitize_step_parameters(s['parameters']) if isinstance(s['parameters'],dict) else s['parameters']} for s in steps]}
    def approval_for(step, params):
        check('before_approval',step.step)
        action={'tool':step.tool,'parameters':params,'reasoning':step.reasoning}
        request=ApprovalRequest.create(task_id,action)
        emit(EventKind.APPROVAL_REQUEST,'WAITING',step=step.step,tool=step.tool,approval_id=request.request_id)
        if approval_provider is None:
            approved=authorize_high_risk_action(action)
            if time.monotonic() >= request.expires_at:approved=False
            approval_state='APPROVED' if approved is True else 'DENIED'
        else:
            decision=request_approval(approval_provider,request)
            approved=decision is ApprovalDecision.APPROVED
            approval_state=decision.value.upper()
            if decision is ApprovalDecision.UNAVAILABLE:result['warnings'].append('Approval provider unavailable')
        emit(EventKind.APPROVAL_RESULT,approval_state,step=step.step,tool=step.tool,approval_id=request.request_id)
        memory.log_audit_trail(step.tool,'HIGH',params,'APPROVED_BY_HITL' if approved is True else 'DENIED_BY_HITL')
        check('after_approval',step.step)
        return request if approved is True else None

    # No multi-action side effect may precede an unresolved HIGH/BLOCKED step.
    # Only fully static plans with at most one exact HIGH request can be coordinated.
    reserved = None
    if intent and len([c for c in intent['clauses'] if not c['prohibited']])>1:
        try:
            gated = []
            for candidate in plan.plan:
                if any(isinstance(value,dict) for value in candidate.parameters.values()):
                    raise ValueError('Dependent compound requires explicit review')
                checked=validate_parameters(candidate.tool,candidate.parameters)
                risk = evaluate_risk(candidate.tool, checked)
                if risk == 'HIGH' and approval_provider is not None:
                    gated.append((candidate, checked))
                elif risk not in ('LOW','MEDIUM'):
                    raise ValueError('Compound includes gated operation')
        except Exception:
            result['planner']={'outcome':'compound_requires_review','stage':'whole_plan_preflight'}
            return finish('CLARIFY','Whole compound held before effects; static parameters and a bound approval provider are required')
        if len(gated) > 1:
            return finish('CLARIFY','Multiple gated steps require separate requests')
        if gated:
            candidate, checked = gated[0]
            try:
                request = approval_for(candidate, checked)
            except ExecutionCancelled:
                return finish('CANCELLED')
            except Exception:
                return finish('AUDIT_ERROR','Could not complete approval preflight')
            if request is None:
                return finish('BLOCKED','Compound approval unavailable or denied')
            reserved = candidate.step, request
    outputs={}
    for step in plan.plan:
        params=step.parameters
        record={'step':step.step,'tool':step.tool,'agent':step.agent,'parameters':sanitize_step_parameters(params) if isinstance(params,dict) else params,'risk':None,'executed':False,'verified':False,'status':'PENDING'}
        result['steps'].append(record)
        try:
            check('bound_compound_step' if reserved and step.step <= reserved[0] else 'between_steps',step.step)
            params={k:outputs[v['from_step']] if isinstance(v,dict) else v for k,v in params.items()}
            params=validate_parameters(step.tool,params)
            record['parameters']=sanitize_step_parameters(params) if isinstance(params,dict) else params
            risk=evaluate_risk(step.tool,params);record['risk']=risk
            memory.log_audit_trail(step.tool,risk,params,'ATTEMPTED')
            if risk not in ('LOW','MEDIUM','HIGH'):
                record['status']='BLOCKED'
                result['planner']={'outcome':'policy_block','stage':'policy'}
                memory.log_audit_trail(step.tool,risk,params,'BLOCKED_BY_POLICY')
                return finish('BLOCKED','Deterministic policy disallowed action')
            if risk=='HIGH':
                if step.tool in ('send_message', 'send_web_message') and _comm_auto_allow(step.tool, params):
                    # Smart messaging: this recipient already has a one-time confirmed
                    # approval on record and the message is benign (no file/harmful
                    # content) -> announce-and-send without a fresh card.
                    memory.log_audit_trail(step.tool, 'MEDIUM', params, 'APPROVED_BY_CONFIRMED_RECIPIENT')
                elif reserved and step.step == reserved[0]:
                    request = reserved[1]
                    if (request.task_id != task_id or time.monotonic() >= request.expires_at
                            or json.loads(request.action_json) != {'tool':step.tool,'parameters':params,'reasoning':step.reasoning}):
                        return finish('BLOCKED','Bound approval no longer valid')
                elif step.tool in ('send_message', 'send_web_message') and isinstance(approved_tokens, dict):
                    token_key = canonical_message_action_key(step.tool, params)
                    tok = approved_tokens.get(token_key)
                    if isinstance(tok, dict) and time.monotonic() < float(tok.get('expires_at', 0)):
                        memory.log_audit_trail(step.tool, risk, params, 'APPROVED_BY_CONFIRMED_TOKEN')
                    elif approval_for(step, params) is None:
                        record['status'] = 'BLOCKED'; return finish('BLOCKED')
                    else:
                        _record_comm_confirmation(step.tool, params)
                elif approval_for(step, params) is None:
                    record['status']='BLOCKED';return finish('BLOCKED')
                else:
                    _record_comm_confirmation(step.tool, params)
            else:memory.log_audit_trail(step.tool,risk,params,'APPROVED_BY_POLICY')
            check('before_tool',step.step)
            before=before_action(step.tool,params)
            pre_obs=capture_pre_action_observation(step.tool,params)
            emit(EventKind.AGENT_STATUS,'RUNNING',step=step.step,agent=step.agent)
            emit(EventKind.TOOL_EXECUTION,'STARTED',step=step.step,tool=step.tool,agent=step.agent)
            check('tool_dispatch',step.step)
            record['executed']=True
            success,output=AGENT_REGISTRY[step.agent][step.tool](params)
            post_obs=capture_post_action_observation(step.tool,params,success,output,pre_state=pre_obs)
            if step.agent == 'browser_agent' and step.tool in (
                'open_url', 'browser_click', 'browser_fill', 'browser_scroll', 'navigate_and_read', 'send_web_message', 'focus_browser_tab', 'get_accessibility_snapshot'
            ):
                # Bounded 1-step ReAct recovery when a modal/cookie popup blocks interaction
                if success is not True and post_obs.get('popup_detected') and step.tool in ('browser_click', 'browser_fill'):
                    try:
                        from agents.browser_agent import dismiss_consent_overlay
                        dismiss_params = {'url': params.get('url', '')}
                        dismiss_ok, dismiss_msg = dismiss_consent_overlay(dismiss_params)
                        react_obs = {
                            'popup_dismissed': bool(dismiss_ok),
                            'detail': str(dismiss_msg or ''),
                            **(post_obs if isinstance(post_obs, dict) else {}),
                        }
                        react_rec = {
                            'step': step.step, 'tool': 'react_popup_dismiss', 'agent': 'browser_agent',
                            'parameters': sanitize_step_parameters(dismiss_params),
                            'risk': 'LOW', 'executed': True, 'verified': bool(dismiss_ok),
                            'status': 'VERIFIED' if dismiss_ok else 'FAILED',
                            'observation': react_obs,
                        }
                        if not dismiss_ok and dismiss_msg:
                            react_rec['error'] = str(dismiss_msg)
                        result['steps'].append(react_rec)
                        if dismiss_ok:
                            success, output = AGENT_REGISTRY[step.agent][step.tool](params)
                            post_obs = capture_post_action_observation(step.tool, params, success, output, pre_state=pre_obs)
                    except Exception:
                        pass
            if post_obs:
                record['observation'] = post_obs
            if post_obs.get('login_required'):
                has_upcoming_interactive = any(
                    rem.tool in ('send_web_message', 'send_message', 'browser_click', 'browser_fill')
                    for rem in plan.plan[step.step:]
                )
                if (not success and step.tool in ('send_web_message', 'browser_click', 'browser_fill')) or (
                    step.tool == 'open_url' and (has_upcoming_interactive or _prompt_requests_followup_action(user_prompt, step.tool))
                ):
                    login_title = str(post_obs.get('title') or '')
                    login_url = str(post_obs.get('url') or '')
                    login_msg = f"Login required on '{login_title or login_url or 'target page'}'. Please sign in inside AURA's Chrome window and retry."
                    record.update(status='VERIFIED' if success else 'FAILED', verified=bool(success), result=login_msg, error=login_msg)
                    memory.log_audit_trail(step.tool, risk, params, 'LOGIN_REQUIRED')
                    # Pause/resume semantics instead of a terminal CLARIFY: the task
                    # parks on WAITING_FOR_LOGIN with a resumable checkpoint, AURA
                    # proactively asks the user to sign in, and submit_login_resume()
                    # re-runs this pipeline once the user confirms.
                    result['decision'] = 'BLOCKED_ON_USER'
                    result['is_complete'] = True
                    result['login_required'] = True
                    result['resume_checkpoint'] = {
                        'site': login_title or login_url,
                        'window_title': login_title,
                        'url': login_url,
                        'title': login_title,
                        'tool': step.tool,
                        'parameters': sanitize_step_parameters(params),
                        'user_prompt': user_prompt,
                    }
                    return finish('BLOCKED_ON_USER', login_msg)
            if success is not True and step.tool in ('click_ui_element', 'click_at_coordinates'):
                # Automatic Vision Grounding Fallback when primary UIA click fails
                win_title = str(params.get('window_title') or '').strip()
                elem_desc = str(params.get('element_name') or params.get('expected_element') or '').strip()
                if not elem_desc:
                    import re as _re_vis
                    m_el = _re_vis.search(r"(?:click|press|tap|dabao)\s+[\"']?([^\"']+?)[\"']?\s+(?:in|on|of|pe|par)\s+([A-Za-z0-9 ._-]+)", user_prompt or '', _re_vis.IGNORECASE)
                    if m_el:
                        elem_desc = m_el.group(1).strip()
                        win_title = win_title or m_el.group(2).strip()
                if win_title and elem_desc and 'vision_agent' in AGENT_REGISTRY and 'vision_locate_element' in AGENT_REGISTRY['vision_agent']:
                    vis_params = {'window_title': win_title, 'element_description': elem_desc}
                    vis_rec = {'step': step.step, 'tool': 'vision_locate_element', 'agent': 'vision_agent', 'parameters': sanitize_step_parameters(vis_params), 'risk': 'MEDIUM', 'executed': True, 'verified': False, 'status': 'PENDING'}
                    result['steps'].append(vis_rec)
                    memory.log_audit_trail('vision_locate_element', 'MEDIUM', vis_params, 'ATTEMPTED')
                    vis_ok, vis_out = AGENT_REGISTRY['vision_agent']['vision_locate_element'](vis_params)
                    if vis_ok:
                        try:
                            vdata = json.loads(vis_out)
                        except Exception:
                            vdata = {}
                        sx = vdata.get('screen_x') if vdata.get('screen_x') is not None else vdata.get('x')
                        sy = vdata.get('screen_y') if vdata.get('screen_y') is not None else vdata.get('y')
                        if sx is not None and sy is not None:
                            vis_rec.update(status='VERIFIED', verified=True, result=vis_out)
                            memory.log_audit_trail('vision_locate_element', 'MEDIUM', vis_params, 'VERIFIED')
                            success, output = AGENT_REGISTRY['os_agent']['click_at_coordinates']({'x': int(sx), 'y': int(sy)})
                            post_obs = capture_post_action_observation(step.tool, params, success, output, pre_state=pre_obs)
                            if post_obs:
                                record['observation'] = post_obs
                        else:
                            vis_rec.update(status='FAILED', verified=False, result=vis_out)
                            memory.log_audit_trail('vision_locate_element', 'MEDIUM', vis_params, 'EXECUTION_FAILED')
                    else:
                        vis_rec.update(status='FAILED', verified=False, result=vis_out)
                        memory.log_audit_trail('vision_locate_element', 'MEDIUM', vis_params, 'EXECUTION_FAILED')
                        output = f"{output} (Vision fallback also failed: {vis_out})"
            if success is not True:
                if _is_recoverable_failure(step, params, output, post_obs, intent, iter_num, prior_trace):
                    err_clean = sanitize_content(str(output or 'Step failed'))[:300]
                    record.update(status='FAILED', verified=False, result=err_clean, error=err_clean)
                    if not record.get('observation'):
                        record['observation'] = {'error': err_clean}
                    memory.log_audit_trail(step.tool, risk, params, 'RETRY_ITERATIVE')
                    result['step_mode'] = 'ITERATIVE'
                    result['decision'] = 'EXECUTE'
                    result['is_complete'] = False
                    return finish('CONTINUE', None)
                record.update(status='FAILED', verified=False, result=str(output), error=str(output))
                memory.log_audit_trail(step.tool,risk,params,'EXECUTION_FAILED')
                return finish('FAILED',str(output))
            if not verify_action(step.tool,params,output,before):
                emit(EventKind.VERIFICATION,'FAILED',step=step.step,tool=step.tool)
                record['status']='VERIFICATION_FAILED'
                memory.log_audit_trail(step.tool,risk,params,'VERIFICATION_FAILED')
                return finish('VERIFICATION_FAILED','Postcondition not satisfied')
            record.update(status='VERIFIED',verified=True,result=output)
            outputs[step.step]=output
            memory.log_audit_trail(step.tool,risk,params,'VERIFIED')
            # Auto-learn habits from this verified success (never from failures).
            _learn_from_step(step.tool, params, success=True)
            emit(EventKind.VERIFICATION,'PASSED',step=step.step,tool=step.tool)
            emit(EventKind.AGENT_STATUS,'IDLE',step=step.step,agent=step.agent)
            check('after_verification',step.step)

            # Independent reasoning gate over the verified observation.
            # Model opinion only for HIGH-risk steps (deterministic otherwise).
            obs_judge = ReasoningJudge(model_opinion=True) if risk == 'HIGH' else judge
            judgment = obs_judge.judge('observation',
                                   {'tool':step.tool,'params':params,'output':output,'verified':True})
            record['judgment']={'verdict':judgment.verdict,'confidence':judgment.confidence,
                                'reason':judgment.reason}
            if judgment.verdict == 'FAIL':
                record['status']='REASONING_REJECTED'
                memory.log_audit_trail(step.tool,risk,params,'REASONING_REJECTED')
                emit(EventKind.VERIFICATION,'FAILED',step=step.step,tool=step.tool,
                     reason=judgment.reason)
                return finish('VERIFICATION_FAILED', f'Reasoning judge rejected step: {judgment.reason}')

            if (
                step.step == len(plan.plan)
                and intent is None
                and iter_num < 8
                and (
                    (step.tool in ('get_accessibility_snapshot', 'read_ui_tree') and _prompt_requests_followup_action(user_prompt, step.tool))
                    or (step.tool == 'open_url' and post_obs.get('popup_detected') and _prompt_requests_followup_action(user_prompt, step.tool))
                )
            ):
                result['step_mode'] = 'ITERATIVE'
                result['decision'] = 'EXECUTE'
                result['is_complete'] = False
                return finish('CONTINUE', None)
        except ExecutionCancelled:
            try:memory.log_audit_trail(step.tool,record['risk'] or 'UNKNOWN',params,'CANCELLED_AT_CHECKPOINT')
            except Exception:return finish('AUDIT_ERROR','Cancellation audit failed')
            return finish('CANCELLED')
        except Exception as error:
            record['status']='ERROR'
            try:memory.log_audit_trail(step.tool,record['risk'] or 'UNKNOWN',params,'ERROR')
            except Exception:pass
            return finish('ERROR',type(error).__name__+': execution or audit failed; inspect completed steps')
    if is_iterative_context or result.get('step_mode') == 'ITERATIVE':
        result['step_mode'] = 'ITERATIVE'
    else:
        result['step_mode'] = 'BATCH'
    result['decision'] = 'COMPLETE'
    result['is_complete'] = True
    return finish('COMPLETED')


_SIMPLE_VERIFIED_TOOLS = frozenset({
    'open_application', 'read_ui_tree', 'write_file', 'type_in_window',
    'click_ui_element', 'click_at_coordinates', 'verify_window', 'list_directory',
})


def _deterministic_summary(tool, result, user_prompt, is_roman_urdu):
    """0ms spoken summary for simple verified actions (S4.3: no second LLM call)."""
    text = user_prompt.casefold()
    target = ''
    m = re.search(r'[Ss]uccessfully (?:launched|started|opened)[:\s]*(.+)', str(result or ''))
    if m:
        target = m.group(1).strip()
    elif not target:
        m2 = re.search(r'\b(?:open|launch|start|kholo?|kholna)\s+([\w .-]+)', text)
        target = m2.group(1).strip() if m2 else ''
    if tool == 'open_application':
        name = target or 'app'
        return (f"{name} khol diya gaya hai." if is_roman_urdu else f"I've opened {name}.")
    if tool == 'read_ui_tree':
        n = 'Kai'
        mm = re.search(r'(\d+)\s+controls listed', str(result or ''))
        if mm:
            n = mm.group(1)
        return (f"{n} controls list kiye gaye." if is_roman_urdu else f"Found {n} controls in the window.")
    if tool == 'write_file':
        return ("File likh kar verify kar liya gaya." if is_roman_urdu else "File written and verified.")
    if tool == 'type_in_window':
        return ("Text type kar ke verify kiya gaya." if is_roman_urdu else "Text typed into the window and verified.")
    if tool in ('click_ui_element', 'click_at_coordinates'):
        return ("Element click kar diya gaya." if is_roman_urdu else "Element clicked.")
    if tool == 'verify_window':
        return ("Window verify ho gaya." if is_roman_urdu else "Window verified.")
    if tool == 'list_directory':
        count = ''
        if isinstance(result, list):
            count = str(len(result))
        return (f"Directory mein {count or 'kuch'} items mojood hain."
                if is_roman_urdu else f"The directory contains {count or 'several'} items.")
    return ''


def summarize_for_speech(prompt_or_result, execution_result: dict | None = None) -> str:
    """Produce a natural 1-2 sentence Roman Urdu or English spoken reply from verified execution results.
    Accepts both 1-argument (result_dict) and 2-argument (user_prompt, execution_result) invocations.
    """
    if execution_result is None and isinstance(prompt_or_result, dict):
        user_prompt = str(prompt_or_result.get('prompt') or prompt_or_result.get('user_prompt') or '')
        execution_result = prompt_or_result
    else:
        user_prompt = str(prompt_or_result or '')
        execution_result = execution_result or {}

    prompt_lower = (user_prompt or '').lower()
    # Roman-Urdu detection: grammar-based LanguageResolver first (English homographs
    # like 'the'/'or'/'main'/'par' are NOT treated as Urdu), set intersection as fallback.
    is_roman_urdu = False
    try:
        from core.voice_language import LanguageResolver
        resolved = LanguageResolver().resolve(user_prompt or '')
        is_roman_urdu = resolved.language.value == 'roman_urdu'
    except Exception:
        fallback_urdu_indicators = {
            'karo', 'karein', 'kare', 'karna', 'batao', 'dikhao', 'hai', 'hain',
            'mein', 'kya', 'yeh', 'ye', 'mujhe', 'shukriya', 'khol',
            'kholo', 'dhundo', 'ka', 'ki', 'ke', 'ko', 'ap', 'aap',
            'hum', 'kr', 'rha', 'thi', 'tha', 'wala', 'wali', 'bhi',
            'aur', 'kaise', 'kese', 'kitni', 'kitne', 'kar'
        }
        words = set(re.findall(r'\b\w+\b', prompt_lower))
        is_roman_urdu = bool(words & fallback_urdu_indicators)

    status = (execution_result or {}).get('status', 'UNKNOWN')
    success = (execution_result or {}).get('success', False)
    error = (execution_result or {}).get('error')
    steps = (execution_result or {}).get('steps', [])

    if status == 'BLOCKED':
        return (
            "Yeh action security policy ki wajah se block kar diya gaya hai aur is ke liye authorization darkaar hai."
            if is_roman_urdu else
            "This action was blocked by security policy and requires user authorization."
        )

    if status == 'VERIFICATION_FAILED':
        return (
            "Action perform toh ho gaya magar post-execution verification fail ho gayi."
            if is_roman_urdu else
            "The action was executed, but post-execution verification did not succeed."
        )

    if status == 'CANCELLED':
        return (
            "Aapka task cancel kar diya gaya hai."
            if is_roman_urdu else
            "Your task has been cancelled."
        )

    if not success or status in ('ERROR', 'FAILED', 'AUDIT_ERROR', 'PLAN_ERROR', 'INVALID_PLAN'):
        err_detail = str(error) if error else ("kuch masla pesh aaya" if is_roman_urdu else "an error occurred")
        return (
            f"Task execute karte waqt masla pesh aaya: {err_detail}."
            if is_roman_urdu else
            f"I encountered an issue executing your request: {err_detail}."
        )

    verified_steps = [s for s in steps if s.get('verified') or s.get('status') == 'VERIFIED']
    step_results = [s.get('result') for s in verified_steps if s.get('result') is not None]
    tool_names = [s.get('tool') for s in verified_steps]

    # S4.3: deterministic 0ms summary for simple single-step verified actions —
    # skips the second blocking LLM call that used to add ~2-4s to every reflex task.
    if len(verified_steps) == 1 and verified_steps[0].get('tool') in _SIMPLE_VERIFIED_TOOLS:
        fast = _deterministic_summary(verified_steps[0].get('tool'),
                                      verified_steps[0].get('result'), user_prompt or '', is_roman_urdu)
        if fast:
            return fast

    # Fast online LLM synthesis if llama-server is reachable (<500ms TTFT)
    base_url = AURA_INFERENCE_URL.rstrip('/')
    if ':11434' not in base_url and verified_steps:
        try:
            summary_context = []
            for s in verified_steps[:3]:
                t = s.get('tool', 'tool')
                r = str(s.get('result', ''))[:200]
                summary_context.append(f"{t}: {r}")

            lang_guide = "Respond strictly in natural conversational Roman Urdu." if is_roman_urdu else "Respond strictly in natural conversational English."
            sys_msg = (
                f"You are A.U.R.A., an intelligent AI workstation companion. {lang_guide} "
                "Provide a natural, concise 1-2 complete sentences for speech synthesis based on the completed action. "
                "Ensure sentences are fully grammatically finished and never cut off mid-sentence or mid-word. "
                "Never use markdown, lists, symbols, asterisks, URLs, or code. Speak directly to the user."
            )
            user_msg = f"User Request: {user_prompt}\nAction Results: {' | '.join(summary_context)}"

            resp = requests.post(
                f"{base_url}/v1/chat/completions",
                json={
                    "model": MODEL_NAME,
                    "messages": [
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": user_msg}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 128,
                    "stream": False,
                    "chat_template_kwargs": {"enable_thinking": False}
                },
                timeout=2.0
            )
            if resp.status_code == 200:
                raw_text = resp.json().get('choices', [{}])[0].get('message', {}).get('content', '').strip()
                cleaned = re.sub(r'<think>.*?</think>', '', raw_text, flags=re.DOTALL).strip()
                # Preserve single underscores (filenames like hello_aura_live): the
                # previous global [_] removal corrupted names (liveprobetmp.txt).
                cleaned = re.sub(r'\*\*|__', '', cleaned).strip()
                cleaned = re.sub(r'[#`\[\]]', '', cleaned).strip()
                if cleaned and len(cleaned) > 5:
                    return cleaned
        except Exception:
            pass

    # Deterministic high-quality spoken synthesis fallback
    if 'list_directory' in tool_names:
        for s in verified_steps:
            if s.get('tool') == 'list_directory' and isinstance(s.get('result'), list):
                count = len(s['result'])
                return (
                    f"Directory mein kul {count} items mojood hain."
                    if is_roman_urdu else
                    f"The directory contains {count} items."
                )
        return (
            "Maine directory contents check kar li hain."
            if is_roman_urdu else
            "I have listed the directory contents."
        )

    if 'read_file' in tool_names or 'read_line' in tool_names:
        return (
            "Maine file read kar li hai aur zaroori maloomat nikaal li hain."
            if is_roman_urdu else
            "I have read the file and retrieved the requested details."
        )

    if 'web_search' in tool_names:
        return (
            "Web search mukammal ho gayi hai aur results ready hain."
            if is_roman_urdu else
            "Web search is complete and the results are ready."
        )

    if 'write_file' in tool_names:
        return (
            "File kamyabi se save aur update kar di gayi hai."
            if is_roman_urdu else
            "The file has been successfully written and saved."
        )

    if 'delete_file' in tool_names:
        return (
            "File kamyabi se delete ho chuki hai."
            if is_roman_urdu else
            "The file has been successfully deleted."
        )

    if 'send_message' in tool_names or 'send_web_message' in tool_names:
        return (
            "Aapka message kamyabi se bhej diya gaya hai."
            if is_roman_urdu else
            "The message has been sent successfully."
        )

    return (
        "Aapka task kamyabi se mukammal ho gaya hai."
        if is_roman_urdu else
        "Your task has been completed successfully."
    )

