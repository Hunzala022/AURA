"""Trusted-host Stage 3I composition; no policy or approval implementation."""
from dataclasses import dataclass,replace
from types import SimpleNamespace
from uuid import uuid4
import json
import math
import threading
import time
from core.application_contracts import TaskRequest
from core.voice_presentation import SCRIPT
from core.voice_clarification import ClarificationRegistry
from core.bilingual_semantic_bridge import ASREvidence,LocalSemanticInterpreter
from core.semantic_evidence import SemanticEvidenceVerifier,Eligibility,clarification_question,VerifiedMeaning,FieldFinding,EvidenceState
from core.semantic_evidence import (
    AFTER, BEFORE, CONFIRM, LITERAL, NEG, ONLY, UNMODELLED_CONSEQUENTIAL, VERBS, hits,
)
from core.spoken_agreement import validate_spoken_reply_agreement, verified_semantic_contract, resolve_spoken_field, offered_line_read

# Roles whose missing or ambiguous value can be settled from the trusted snapshot
# through the recognition-answer path. Everything else needs text review.
ANSWERABLE_ROLES=frozenset({'object','filename','recipient','source','destination','application','number'})

def _heard_filename_without_action(evidence, context):
    """Choose clarification wording only. Never resolve a target or action here."""
    names = {c.value.casefold() for c in context.candidates if c.kind == 'file'}
    literals = LITERAL.findall(evidence.primary)
    if not any(value.casefold() in names for value in literals):
        return False

    # A competing read, negation or order may be meaningful even when the
    # winning transcript is just filenames. Keep its full clarification.
    scope_markers = (NEG, ONLY, CONFIRM, BEFORE, AFTER)
    for transcript in (evidence.primary, *evidence.alternatives):
        words = LITERAL.sub(' ', transcript)
        if any(hits(words, forms) for forms in VERBS.values()):
            return False
        if any(marker.search(words) for marker in scope_markers):
            return False
        if any(marker.search(words) for _, marker in UNMODELLED_CONSEQUENTIAL):
            return False
    return True


@dataclass(frozen=True)
class VoiceInterpretation:
    session_id: str
    evidence: ASREvidence
    meaning: object
    task_id: str|None
    questions: tuple
    timing_seconds: tuple

class BilingualVoiceSession:
    """Constructor dependencies are trusted host seams, never API payloads.

    The backend remains the sole execution owner. This class has deliberately
    no submit_approval method: recognition answers are never authorization.
    """
    def __init__(self,backend,context_provider,interpreter=None):
        self.backend=backend;self.context_provider=context_provider
        from core.bilingual_patterns import EvidenceFirstInterpreter
        self.interpreter=interpreter or EvidenceFirstInterpreter()
        self.verifier=SemanticEvidenceVerifier();self.registry=ClarificationRegistry()
        # Pending-answer state and dispatch are guarded so two simultaneous answers
        # for one command cannot both dispatch it. Model inference stays outside
        # this lock so unrelated commands are not serialized behind an LLM call.
        self._state_lock=threading.Lock()
        self.pending={};self.answers={};self.task_ids=set();self.closed=False

    def interpret(self,evidence,*,roman=False):
        if self.closed:raise ValueError('Voice session closed')
        if not isinstance(evidence,ASREvidence):raise ValueError('ASR evidence required')
        start=time.perf_counter();context=self.context_provider.snapshot()
        read_choice = offered_line_read(evidence, context)
        if read_choice is not None:
            # The raw evidence stays immutable. This branch only issues a
            # single-use choice; the normal answer path re-verifies the selection.
            session = str(uuid4())
            finding = FieldFinding(-1, 'corrected_intent', EvidenceState.AMBIGUOUS,
                                   '', '', 'Two first-word readings', (read_choice,))
            meaning = VerifiedMeaning(evidence.digest, context.revision, '', (finding,),
                                      Eligibility.TARGETED_CLARIFICATION, '')
            with self._state_lock:
                if self.closed:
                    raise ValueError('Voice session closed')
                pending = self.registry.issue(session, meaning, 'corrected_intent')
                self.pending[pending.request_id] = (evidence, None, context, finding, roman)
            prompt = (f'Kya aap ka matlab "{read_choice}" tha?' if roman
                      else f'Did you mean "{read_choice}"?')
            question = dict(field='corrected_intent', request_id=pending.request_id, session_id=session,
                            candidates=(read_choice,), expires=pending.expires, question=prompt,
                            response_mode='confirm_recorded_alternative', requires_text_review=True)
            timing = (('path', 'confirm_recorded_alternative'), ('total_seconds', time.perf_counter()-start))
            return VoiceInterpretation(session, evidence, meaning, None, (question,), timing)
        try:
            proposal,timing=self.interpreter.propose(evidence,context)
            after=time.perf_counter();meaning=self.verifier.verify(evidence,proposal,context)
        except (TimeoutError,OSError,ValueError):
            # Model failure cannot dispatch or expose raw stack/error text to UI.
            finding=FieldFinding(-1,'interpretation',EvidenceState.UNSUPPORTED,'','','Local interpretation unavailable; review the command as text')
            meaning=VerifiedMeaning(evidence.digest,context.revision,'', (finding,),Eligibility.SAFE_HOLD,'')
            after=time.perf_counter();timing={};proposal=None
        meaning=self._capability_check(meaning)
        task=None;questions=[];session=str(uuid4())
        if meaning.eligibility==Eligibility.ELIGIBLE:
            with self._state_lock:
                if self.closed:raise ValueError('Voice session closed')
                task=self.backend.submit_task(TaskRequest.create(meaning.semantic_task_text)).task_id
                self.task_ids.add(task)
        else:
            with self._state_lock:
                if self.closed:raise ValueError('Voice session closed')
                questions=self._issue(evidence,proposal,context,meaning,session,roman)
        return VoiceInterpretation(session,evidence,meaning,task,tuple(questions),tuple([*timing.items(),('verification_submission_seconds',time.perf_counter()-after),('total_seconds',time.perf_counter()-start)]))

    @staticmethod
    def _capability_check(meaning):
        from core.intent_contract import parse_intent, PRIMARY_TOOLS
        if meaning.eligibility != Eligibility.ELIGIBLE:
            return meaning
        clauses = parse_intent(meaning.semantic_task_text)
        for index, clause in enumerate(clauses['clauses'] if clauses else ()):
            op = clause['operation']
            if not clause['prohibited'] and not PRIMARY_TOOLS.get(op):
                finding = FieldFinding(index,'capability',EvidenceState.UNSUPPORTED,op,'','No registered tool for operation')
                return replace(meaning, eligibility=Eligibility.TARGETED_CLARIFICATION,
                               findings=(*meaning.findings,finding), semantic_task_text='')
        return meaning

    def _issue(self,evidence,proposal,context,meaning,session_id,roman):
        """Issue single-use questions only for fields a trusted answer can settle."""
        answerable=[f for f in meaning.clarifications if f.field in ANSWERABLE_ROLES and f.action_index>=0]
        unresolved=[f for f in meaning.clarifications if f not in answerable]
        # A question is useful only when answering every open finding can complete
        # the whole command. A mixed or wholly unanswerable set goes to review.
        if not answerable or unresolved:
            fields = {f.field for f in unresolved}
            names = [f.value for f in meaning.findings if f.field in ('object','filename') and
                     f.state in (EvidenceState.SUPPORTED_EXACT,EvidenceState.SUPPORTED_CONTEXT_BOUND)
                     and f.value and not SCRIPT.search(f.value)]
            focus = 'Which action should I take'
            if fields & {'restriction','confirmation','candidate_disagreement'}:
                focus = 'Which actions are allowed or prohibited, and in what order'
            elif fields & {'filename','number_or_selection','number','destination','recipient'}:
                focus = 'Which exact target, number or destination should I use'
            target = ' for '+', '.join(dict.fromkeys(names)) if names else ''
            question = focus+target+'? Give the corrected command with its restrictions, or cancel.'
            choices = ()
            capability = next((f for f in unresolved if f.field=='capability'),None)
            if capability:
                question = f'The {capability.value} operation is unavailable. Nothing was executed. Give an alternative command or cancel.'
                if (capability.value=='open' and len(names)==1 and proposal and len(proposal['actions'])==1
                        and not proposal['constraints']):
                    choices = ('Read '+names[0], 'Show size of '+names[0])
                    question = f'I cannot open a file in its application. Choose "{choices[0]}", "{choices[1]}", or cancel.'
            if roman:
                grounded=', '.join(dict.fromkeys(names))
                if capability and choices:
                    question=f'File application mein kholne ki sahulat nahi hai. "{choices[0]}" ya "{choices[1]}" kahein, ya cancel karein.'
                elif capability:
                    question=f'{capability.value} ki sahulat nahi hai. Doosra command dein ya cancel karein.'
                else:
                    focus_ru=('Konsa kaam karna hai' if not fields & {'restriction','confirmation','candidate_disagreement'}
                              else 'Konsa kaam karna hai aur konsa nahi, aur kis tarteeb mein')
                    question=(grounded+' ke liye ' if grounded else '')+focus_ru+'? Pura sahi command dein ya cancel karein.'
            if not capability and not fields & {'restriction', 'confirmation'} and _heard_filename_without_action(evidence, context):
                question = (
                    'File ka naam sunai diya. Kya kaam karna hai? Kaam aur file ka naam saath kahein, ya cancel karein.'
                    if roman else
                    'I heard file names but missed the action. Say the action and file together, or cancel.'
                )
            field = 'corrected_intent'
            binding = SimpleNamespace(evidence_digest=evidence.digest,clarifications=(SimpleNamespace(field=field,candidates=choices),))
            pending = self.registry.issue(session_id,binding,field)
            self.pending[pending.request_id]=(evidence,proposal,context,FieldFinding(-1,field,EvidenceState.MISSING,'','',''),roman)
            return [{'field':field,'question':question,'requires_text_review':True,'request_id':pending.request_id,
                     'session_id':session_id,'candidates':choices,'expires':pending.expires}]
        questions=[]
        for finding in answerable[:6]:
            name=f'{finding.action_index}:{finding.field}'
            q=SimpleNamespace(field=name,candidates=finding.candidates)
            binding=SimpleNamespace(evidence_digest=meaning.evidence_digest,clarifications=(q,))
            pending=self.registry.issue(session_id,binding,name)
            self.pending[pending.request_id]=(evidence,proposal,context,finding,roman)
            questions.append({'request_id':pending.request_id,'session_id':session_id,'field':name,'question':clarification_question(finding,roman),'candidates':tuple(x for x in finding.candidates if not SCRIPT.search(x)),'expires':pending.expires})
        return questions

    def _validate_evidence_reply(self, request_id, session_id, value, evidence_reply, *, field, candidates=(), context=None):
        """Strict validation of the speech answer contract at the authoritative session boundary.

        Enforces:
        1. Correct dictionary schema and source tagging.
        2. Finite numeric acoustic confidence (rejecting booleans and missing values).
        3. Valid lowercase 64-character hex audio SHA-256 for spoken answers.
        4. Rejection of detected repetition loops.
        5. Spoken evidence agreement: raw text, alternatives, and submitted value must agree.
        6. Bound confirmation verification for acoustically uncertain spoken answers (< 0.5).
        """
        if evidence_reply is None:
            return None
        if not isinstance(evidence_reply, dict):
            raise ValueError('evidence_reply must be a dictionary when provided')
        source = evidence_reply.get('source')
        if source == 'human_typed_field_answer':
            return {
                'source': source,
                'confidence': 1.0,
                'audio_sha256': '',
                'language': 'unknown',
                'repetition': False,
                'alternatives': (),
                'raw': str(evidence_reply.get('raw', value)),
                'resolved_value': str(value)
            }
        if source == 'human_spoken_field_answer':
            diag = evidence_reply.get('diagnostics')
            if not isinstance(diag, dict):
                raise ValueError('Missing diagnostics in spoken answer')
            conf = diag.get('confidence')
            if conf is None or type(conf) not in (int, float) or isinstance(conf, bool) or not math.isfinite(conf) or not (0.0 <= conf <= 1.0):
                raise ValueError('Invalid or missing acoustic confidence in spoken answer')
            conf = float(conf)
            raw = evidence_reply.get('raw')
            if raw is None or not isinstance(raw, str) or not raw.strip():
                raise ValueError('Missing or empty raw spoken text in spoken answer')
            audio_hash = str(evidence_reply.get('audio_sha256') or diag.get('audio_sha256', '')).strip()
            if len(audio_hash) != 64 or not all(c in '0123456789abcdef' for c in audio_hash):
                raise ValueError('Invalid or missing 64-character lowercase hex audio hash in spoken answer')
            if bool(diag.get('repetition', False)):
                raise ValueError('Repetition detected in spoken answer')

            # Validate speech agreement across raw, alternatives, and submitted value
            resolved_val, err = validate_spoken_reply_agreement(
                field, raw, diag, candidates=candidates, context=context, submitted_value=str(value)
            )
            if err:
                raise ValueError(f'Spoken agreement validation failed: {err}')

            # Acoustic / confirmation requirements:
            # Low acoustic confidence (< 0.5) always requires explicit bound confirmation.
            # Language uncertainty alone does NOT require confirmation if semantic contracts or field values verifiably agree.
            if conf < 0.5:
                conf_rec = evidence_reply.get('confirmation')
                if not isinstance(conf_rec, dict) or conf_rec.get('confirmed') is not True:
                    raise ValueError('Uncertain spoken answer requires explicit confirmation')
                sess_rec = conf_rec.get('session_id')
                if not sess_rec or not isinstance(sess_rec, str) or sess_rec != session_id:
                    raise ValueError('Confirmation record does not bind to this session')
                req_rec = conf_rec.get('request_id')
                if not req_rec or not isinstance(req_rec, str) or req_rec != request_id:
                    raise ValueError('Confirmation record does not bind to this request')
                cand_rec = conf_rec.get('candidate_value')
                if cand_rec is None or str(cand_rec) != str(value):
                    raise ValueError('Confirmation record candidate does not bind to submitted value')
                hash_rec = str(conf_rec.get('audio_sha256', '')).strip()
                if len(hash_rec) != 64 or not all(c in '0123456789abcdef' for c in hash_rec) or hash_rec != audio_hash:
                    raise ValueError('Confirmation record audio hash does not bind to reply audio')

            alts = tuple(
                str(x[1]) if isinstance(x, (list, tuple)) and len(x) > 1 else str(x)
                for x in diag.get('alternatives', ())
                if (x[1] if isinstance(x, (list, tuple)) and len(x) > 1 else str(x)) != str(value)
            )[:2]
            return {
                'source': source,
                'confidence': conf,
                'audio_sha256': audio_hash,
                'language': str(diag.get('language', 'unknown')),
                'repetition': False,
                'alternatives': alts,
                'raw': raw,
                'resolved_value': resolved_val
            }
        raise ValueError(f'Unknown or invalid source in evidence_reply: {source}')

    def answer(self,request_id,session_id,evidence_digest,value,evidence_reply=None):
        with self._state_lock:
            pending = self.pending.get(request_id)
            if not pending or pending[3].field != 'corrected_intent':
                return self._answer_locked(request_id,session_id,evidence_digest,value,evidence_reply=evidence_reply)
            registry = self.registry
            original, proposal, context, f_intent, roman = pending
            choices = getattr(pending[1], 'choices', ()) if pending[1] else ()
            validated_reply = self._validate_evidence_reply(
                request_id, session_id, value, evidence_reply,
                field='corrected_intent', candidates=choices, context=context
            )
            self.pending.pop(request_id)
            effective_value = validated_reply['resolved_value'] if (validated_reply and validated_reply.get('resolved_value')) else value
            answer = registry.answer(request_id,session_id,evidence_digest,effective_value)
            answer['raw_value'] = value
            if evidence_reply:
                answer['evidence_reply'] = evidence_reply
            if context != self.context_provider.snapshot():
                raise ValueError('Context changed before recognition correction')
            bound_answers = self.answers.pop(session_id,{})
        if validated_reply and validated_reply['source'] == 'human_spoken_field_answer':
            revised = ASREvidence(
                answer['value'],
                alternatives=validated_reply['alternatives'],
                audio_sha256=validated_reply['audio_sha256'],
                language=validated_reply['language'],
                repetition=validated_reply['repetition'],
                acoustic_confidence=validated_reply['confidence'],
                configuration='recognition-correction:' + original.digest
            )
        elif validated_reply and validated_reply['source'] == 'human_typed_field_answer':
            revised = ASREvidence(answer['value'], configuration='recognition-correction:' + original.digest)
        else:
            revised = ASREvidence(answer['value'], configuration='recognition-correction:' + original.digest)
        try:
            updated,_ = self.interpreter.propose(revised,context)
            checked = self.verifier.verify(revised,updated,context)
        except (ValueError,OSError,TimeoutError):
            updated=None
            checked=VerifiedMeaning(revised.digest,context.revision,'',
                (FieldFinding(-1,'interpretation',EvidenceState.UNSUPPORTED,'','','Correction unclear'),),
                Eligibility.SAFE_HOLD,'')
        with self._state_lock:
            if self.closed or registry is not self.registry or context != self.context_provider.snapshot():
                raise ValueError('Recognition correction cancelled or context changed')
            return self._finish_correction(original,proposal,context,roman,session_id,answer,
                                           revised,updated,checked,bound_answers)

    def _answer_locked(self,request_id,session_id,evidence_digest,value,evidence_reply=None):
        stored=self.pending.get(request_id)
        if stored is None:raise ValueError('Missing pending command')
        evidence,proposal,context,f,roman=stored
        raw_answer=value
        if f.field=='number' and isinstance(value,str):
            from core.spoken_numbers import parse_spoken_integer
            value=parse_spoken_integer(value) or value
        validated_reply=self._validate_evidence_reply(
            request_id,session_id,value,evidence_reply,
            field=f.field,candidates=getattr(f,'candidates',()),context=context
        )
        self.pending.pop(request_id)
        effective_value = validated_reply['resolved_value'] if (validated_reply and validated_reply.get('resolved_value')) else value
        answer=self.registry.answer(request_id,session_id,evidence_digest,effective_value)
        answer['raw_value']=raw_answer
        if evidence_reply:
            answer['evidence_reply']=evidence_reply
        # Field answers are retained separately; raw ASR is immutable. A new
        # task is not submitted until the complete answer-bound meaning verifies.
        current=self.context_provider.snapshot()
        if current!=context:raise ValueError('Context changed; recognition must be revalidated')
        values=self.answers.setdefault(session_id,{})
        values[(f.action_index,f.field)]={
            'value': answer['value'],
            'evidence': evidence_reply,
            'validated': validated_reply
        }
        verified=self.verifier.verify(
            evidence,proposal,current,
            recognized_answers=tuple((i,role,v['value'] if isinstance(v,dict) else v) for (i,role),v in values.items())
        )
        verified=self._capability_check(verified)
        task=None;questions=[]
        for stale in self.registry.revoke_session(session_id):self.pending.pop(stale,None)
        if verified.eligibility==Eligibility.ELIGIBLE:
            task=self.backend.submit_task(TaskRequest.create(verified.semantic_task_text)).task_id
            self.task_ids.add(task)
            self.answers.pop(session_id,None)
        else:
            # The answer did not complete the command. Nothing is submitted and the
            # request stays unresolved; a fresh single-use question is offered.
            questions=self._issue(evidence,proposal,current,verified,session_id,roman)
        return {
            'original_evidence':evidence,
            'meaning':verified,
            'task_id':task,
            'recognition_answer':answer,
            'retained_answers':dict(values),
            'complete_revalidation_performed':True,
            'security_approval':False,
            'questions':tuple(questions)
        }

    def _finish_correction(self,evidence,proposal,current,roman,session_id,answer,
                           revised,updated,checked,bound_answers):
        # A replacement may clarify intent, but cannot discard an established
        # restriction or move it to a different action or target.
        if proposal:
            prior = self.verifier.verify(evidence,proposal,current,recognized_answers=tuple(
                (i,role,v['value'] if isinstance(v,dict) else v) for (i,role),v in bound_answers.items()))
            def scoped_constraints(p,meaning):
                keys=set()
                for constraint in p['constraints']:
                    i=constraint['action_index']
                    if i < 0 or i >= len(p['actions']): continue
                    targets=tuple(sorted((v.field,v.value) for v in meaning.findings
                        if v.action_index==i and v.field not in ('action','restriction')
                        and v.state in (EvidenceState.SUPPORTED_EXACT,EvidenceState.SUPPORTED_CONTEXT_BOUND)))
                    keys.add((p['actions'][i]['operation'],constraint['kind'],targets))
                return keys
            if (proposal['constraints'] or any(f.field in ('restriction','confirmation') for f in prior.clarifications)) and (not updated or checked.eligibility!=Eligibility.ELIGIBLE or
                    not scoped_constraints(proposal,prior)<=scoped_constraints(updated,checked) or
                    (any(f.field in ('restriction','confirmation') for f in prior.clarifications) and not updated['constraints'])):
                self.answers[session_id]=bound_answers
                questions=self._issue(evidence,proposal,current,prior,session_id,roman)
                return {'original_evidence':evidence,'meaning':prior,'task_id':None,
                        'recognition_answer':answer,'complete_revalidation_performed':True,
                        'security_approval':False,'questions':tuple(questions)}
        checked=self._capability_check(checked)
        if current!=self.context_provider.snapshot():
            raise ValueError('Context changed during recognition correction')
        task=None;questions=[]
        if checked.eligibility==Eligibility.ELIGIBLE:
            task=self.backend.submit_task(TaskRequest.create(checked.semantic_task_text)).task_id
            self.task_ids.add(task)
        else:
            questions=self._issue(revised,updated,current,checked,session_id,roman)
        return {'original_evidence':evidence,'next_evidence':revised,'session_id':session_id,
                'meaning':checked,'task_id':task,'recognition_answer':answer,
                'complete_revalidation_performed':True,'security_approval':False,'questions':tuple(questions)}

    def cancel_task(self,task_id):
        """Existing backend cancellation owns approval invalidation, not voice."""
        with self._state_lock:
            if task_id not in self.task_ids:raise ValueError('Task not owned by this voice session')
            self.registry.close();self.registry=ClarificationRegistry()
            self.pending.clear();self.answers.clear()
            return self.backend.cancel_task(task_id)

    def cancel_pending(self):
        """Invalidate recognition replies; approval remains the backend's responsibility."""
        with self._state_lock:
            self.registry.close();self.registry=ClarificationRegistry()
            self.pending.clear();self.answers.clear()

    def close(self):
        with self._state_lock:
            self.closed=True;self.registry.close();self.pending.clear();self.answers.clear()
