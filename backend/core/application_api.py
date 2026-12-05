"""Strict JSON-value adapter for a trusted local UI/console session.

No network binding. Future remote transports must add authentication and origin
protection; knowing a task ID alone must never become remote authorization.
"""
from dataclasses import asdict, is_dataclass
from enum import Enum
import json
import math
from core.application import ApplicationError, ErrorCode, settings_from_dict
from core.application_contracts import TaskRequest
try:
    from core.approval import ApprovalResponse, ApprovalDecision
except ImportError:
    from core.application import ApprovalResponse, ApprovalDecision


def _value(value):
    if is_dataclass(value):return _value(asdict(value))
    if isinstance(value,Enum):return value.value
    if isinstance(value,dict):return {k:_value(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [_value(v) for v in value]
    return value


class ApplicationAPI:
    def __init__(self,service):self._service=service

    def call(self,method,payload):
        try:
            # Exact JSON types only: no callable, provider, permissions or object hooks.
            def plain(v):
                if type(v) in (str,bool,int,type(None)):return True
                if type(v) is float:return math.isfinite(v)
                if type(v) is dict:return all(type(k) is str and plain(x) for k,x in v.items())
                return False
            if type(method) is not str or type(payload) is not dict or not plain(payload):raise ValueError()
            schemas={
                'submit_task':({'text','request_id'},{'version'}),
                'task_status':({'task_id'},set()),'cancel_task':({'task_id'},set()),
                'pause_task':({'task_id'},set()),'resume_task':({'task_id'},set()),
                'submit_login_resume':({'task_id'},set()),
                'conversation_status':(set(),set()),
                'pending_approval':({'task_id'},set()),
                'submit_approval':({'task_id','request_id','action_digest','decision'},{'version'}),
                'history':(set(),{'limit'}),'history_detail':(set(),{'limit'}),
                'recent_events':(set(),{'limit'}),'get_settings':(set(),set()),
                'update_settings':({'settings'},set()),'events':({'task_id'},{'after_sequence'}),
                'set_preference':({'namespace','key','value'},set()),
                'get_preferences':(set(),{'namespace','limit'}),
                'deep_tier_status':(set(),set()),
                'chrome_bridge_status':(set(),set()),
                'memory_summary':(set(),set()),
                'memory_query':(set(),{'searchTerm','category','limit'}),
                'memory_add':({'content'},{'category','title','sourceTaskId'}),
                'memory_update':({'memory_id','content'},{'category','title'}),
                'memory_delete':({'memory_id'},set()),
                'memory_clear':(set(),{'category'}),
                'health':(set(),set()),'audio_devices':(set(),set()),'start_voice':(set(),set()),'prepare_voice':(set(),set()),
                'release_voice':({'session_id'},set()),'cancel_voice':({'session_id'},set()),
                'stop_speech':(set(),set()),'voice_status':({'session_id'},set()),
                'voice_events':({'session_id'},{'after_sequence'}),
                'voice_status_full':(set(),set()),
                'wake_word_toggle':({'enabled'},set()),
                'proactive_status':(set(),set()),
                'proactive_configure':(set(),{'enabled','screen_context_consent'}),
                'add_reminder':({'message'},{'delay_seconds','due_at'}),
                'list_reminders':(set(),set()),
                'cancel_reminder':(set(),{'id','reminder_id'}),
            }
            if method not in schemas:raise ValueError()
            required,optional=schemas[method]
            if not required<=payload.keys() or payload.keys()-required-optional:raise ValueError()
            if method=='submit_task':
                status=self._service.submit_task(TaskRequest(**payload));result=_value(status)
                try:result['voice_session_id']=self._service.voice().present_task(status.task_id,payload['text'])
                except Exception:result['voice_session_id']=None
            elif method=='submit_approval':
                args=dict(payload);task=args.pop('task_id');args['decision']=ApprovalDecision(args['decision'])
                result=self._service.submit_approval(task,ApprovalResponse(**args))
            elif method=='update_settings':
                # Patch only known fields over current validated settings.
                patch=payload['settings']
                if type(patch) is not dict:raise ValueError()
                result=self._service.update_settings(settings_from_dict({**asdict(self._service.get_settings()),**patch}))
            elif method=='task_status':
                status=self._service.task_status(**payload)
                result=_value(status)
                result['output_text']=self._service.task_output(payload.get('task_id'))
                # P8: attach real pipeline steps + progress for live streaming UI.
                try:
                    result.update(self._service.task_detail(payload.get('task_id')))
                except Exception:
                    pass
            elif method=='cancel_reminder':
                for k in ('id','reminder_id'):
                    if k in payload and payload[k] is not None and type(payload[k]) is not str:raise ValueError()
                rem_id=payload.get('id') or payload.get('reminder_id')
                if type(rem_id) is not str or not rem_id.strip():raise ValueError()
                result=self._service.cancel_reminder(id=rem_id)
            else:result=getattr(self._service,method)(**payload)
            return {'version':1,'ok':True,'result':_value(result)}
        except (ValueError,TypeError,KeyError):code=ErrorCode.INVALID_REQUEST
        except ApplicationError as exc:code=exc.code
        except Exception:code=ErrorCode.INTERNAL_FAILURE
        return {'version':1,'ok':False,'error':{'code':code.value,'message':code.value.replace('_',' ')}}


def main():
    """JSON-lines developer console; EOF/interrupt performs cooperative shutdown."""
    from core.application import ApplicationService
    service=ApplicationService()
    try:
        service.start();api=ApplicationAPI(service)
        print(json.dumps({'ready':service.health()}),flush=True)
        while True:
            try:line=input()
            except EOFError:break
            try:
                data=json.loads(line)
                if type(data) is not dict or set(data)!={'method','payload'}:raise ValueError()
                response=api.call(data['method'],data['payload'])
            except (ValueError,TypeError):response={'ok':False,'error':{'code':'invalid_request'}}
            print(json.dumps(response),flush=True)
    except KeyboardInterrupt:pass
    except ApplicationError as exc:print(json.dumps({'ok':False,'error':{'code':exc.code.value}}),flush=True)
    finally:
        while not service.shutdown(30):
            print(json.dumps({'state':'STOPPING','message':'Waiting for safe execution checkpoint'}),flush=True)


if __name__=='__main__':main()
