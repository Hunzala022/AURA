"""
A.U.R.A. Desktop Backend Bridge Daemon (Hardened Production Gateway)
Air-Gapped Local Loopback RPC & WebSocket Gateway

Binds EXCLUSIVELY to 127.0.0.1:8765 with strict local loopback, CORS origin filtering,
and complete integration with ApplicationService, ApplicationAPI, and the Desktop UI.
"""
import asyncio
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
import urllib.request
from pathlib import Path
from aiohttp import web, WSMsgType
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core.application import ApplicationService, TaskState, FastPathClassifier
from core.application_api import ApplicationAPI, _value
try:
    from core.approval import ApprovalDecision, ApprovalResponse
except ImportError:
    from core.application import ApprovalDecision, ApprovalResponse
from core.application_contracts import TaskRequest, Settings
from uuid import uuid4

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aura-backend")

HOST = "127.0.0.1"
PORT = 8765
ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "tauri://localhost",
}

class AuraBackendServer:
    def __init__(self):
        self.app_service = ApplicationService(conversational_responder=self._generate_conversational_reply)
        self.api = None
        self.websockets = set()
        self.auth_token = os.environ.get("AURA_AUTH_TOKEN") or secrets.token_hex(16)
        self.web_app = web.Application(middlewares=[self.cors_and_security_middleware])
        self.event_poller_task = None
        self._event_queue = None
        self._event_listener = None
        self.last_seen_sequences = {}
        self._task_texts = {}
        self._chat_histories = {}
        self._tts_engine = None
        self._started_at = time.time()
        self.proactive = None
        self._companion_listener = None
        self._event_loop = None
        # S4.5: pre-warmed static awake/listening cues so /api/cue answers in <5ms.
        self._cue_cache = {}
        self._cue_lock = threading.Lock()
        self.setup_routes()

    def setup_routes(self):
        self.web_app.router.add_get("/health", self.handle_health)
        self.web_app.router.add_post("/api/rpc", self.handle_rpc)
        self.web_app.router.add_post("/api/tts", self.handle_tts)
        self.web_app.router.add_post("/api/cue", self.handle_cue)
        self.web_app.router.add_get("/events", self.handle_websocket)
        self.web_app.router.add_options("/{tail:.*}", self.handle_options)

    @web.middleware
    async def cors_and_security_middleware(self, request, handler):
        peer = request.remote
        if peer not in ("127.0.0.1", "::1", "localhost"):
            logger.warning(f"Blocked non-loopback connection attempt from {peer}")
            return web.Response(status=403, text="Access denied: local loopback only")

        origin = request.headers.get("Origin")
        if origin and origin not in ALLOWED_ORIGINS and not origin.startswith("http://localhost:"):
            logger.warning(f"Blocked disallowed origin: {origin}")
            return web.Response(status=403, text="Access denied: invalid origin")

        # Opt-in bearer token: only enforced when the operator sets AURA_AUTH_TOKEN.
        # This keeps plain localhost use zero-friction while allowing a bound,
        # authenticated deployment (e.g. port-forwarded or remote UI). The
        # token is compared in constant time.
        if self.auth_token and os.environ.get("AURA_AUTH_TOKEN"):
            sent = request.headers.get("X-AURA-Token") or request.headers.get("Authorization", "").replace("Bearer ", "")
            provided = sent or ""
            if len(provided) != len(self.auth_token) or not self._tok_cmp(provided, self.auth_token):
                logger.warning("Blocked request with invalid/missing auth token")
                return web.Response(status=401, text="Access denied: invalid token")

        response = await handler(request)
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-AURA-Token"
            response.headers["Access-Control-Allow-Credentials"] = "true"
        return response

    @staticmethod
    def _tok_cmp(a: str, b: str) -> bool:
        """Constant-time token comparison (no early exit on first mismatch)."""
        if len(a) != len(b):
            return False
        result = 0
        for x, y in zip(a, b):
            result |= ord(x) ^ ord(y)
        return result == 0

    async def handle_options(self, request):
        return web.Response(status=204)

    async def handle_health(self, request):
        h = self.app_service.health() if self.app_service else {"state": "STOPPED"}
        h["auth_token_required"] = bool(os.environ.get("AURA_AUTH_TOKEN"))
        h["bridge_status"] = "online"
        h["port"] = PORT
        # Fix 7e: real stack diagnostics (llama-server + Qwen3.5-4B, dynamically reading /props).
        from core import inference
        props = inference.get_server_props()
        gen_settings = props.get("default_generation_settings") if isinstance(props.get("default_generation_settings"), dict) else {}
        gen_params = gen_settings.get("params") if isinstance(gen_settings.get("params"), dict) else {}
        modalities = props.get("modalities") if isinstance(props.get("modalities"), dict) else {}
        n_ctx = gen_settings.get("n_ctx")
        try:
            context_tokens_max = int(n_ctx) if n_ctx else int(os.environ.get("AURA_CONTEXT_TOKENS", "8192"))
        except Exception:
            context_tokens_max = int(os.environ.get("AURA_CONTEXT_TOKENS", "8192"))
        vision_supported = bool(modalities.get("vision"))
        model_ftype = str(props.get("model_ftype") or "").strip()
        spec_type = str(gen_params.get("speculative.types") or "").strip()
        if props:
            quant_parts = [model_ftype or "Q4_K_XL"]
            if spec_type and spec_type.lower() != "none":
                quant_parts.append(spec_type)
            if vision_supported:
                quant_parts.append("mmproj")
            quant_label = " + ".join(quant_parts)
        else:
            quant_label = "Q4_K_XL"

        h.setdefault("diagnostics", {})
        h["diagnostics"].update({
            "modelName": "Qwen3.5-4B-UD-Q4_K_XL",
            "modelFile": "Qwen3.5-4B-UD-Q4_K_XL.gguf",
            "quantization": quant_label,
            "speculativeType": spec_type or "none",
            "visionSupported": vision_supported,
            "backendRuntime": "ollama" if inference.IS_OLLAMA else "llama-server",
            "inferenceUrl": inference.AURA_INFERENCE_URL,
            "contextTokensMax": context_tokens_max,
            "ttsEngine": "Kokoro-82M (Piper/SAPI fallback)",
            "sttEngine": "faster-whisper",
            "uptimeSeconds": int(time.time() - self._started_at) if getattr(self, "_started_at", None) else 0,
        })
        try:
            from core.planning_trace import latest_tokens_per_second, latest_ttft_ms
            tps = latest_tokens_per_second()
            if tps:
                h["diagnostics"]["tokensPerSecond"] = round(float(tps), 1)
            ttft = latest_ttft_ms()
            if ttft is not None:
                h["diagnostics"]["timeToFirstTokenMs"] = round(float(ttft), 1)
        except Exception:
            pass
        try:
            from agents.vision_agent import get_vision_status
            h["diagnostics"]["vlmGrounding"] = get_vision_status()
        except Exception:
            pass
        try:
            dt = self.app_service.deep_tier_status()
            if isinstance(dt, dict):
                free_gb = float(dt.get("free_ram_gb", -1))
                min_gb = float(dt.get("min_ram_gb", 4.5))
                dt.setdefault("ram_gated", 0 <= free_gb < min_gb)
            h["deepTier"] = dt
        except Exception:
            pass
        try:
            s = self.app_service.get_settings() if self.app_service and self.app_service._lifecycle == "READY" else Settings()
            h["diagnostics"]["aecEnabled"] = bool(s.aec_enabled)
            h["diagnostics"]["bargeInEnabled"] = bool(s.barge_in_enabled)
            h["diagnostics"]["wakeWordEnabled"] = bool(s.wake_word_enabled)
            h["diagnostics"]["proactiveCompanionEnabled"] = bool(s.proactive_companion_enabled)
        except Exception:
            pass
        if self.proactive is not None:
            h["proactive"] = self.proactive.status()
        elif self.app_service and self.app_service._lifecycle == "READY":
            try:
                h["proactive"] = self.app_service.proactive_status()
            except Exception:
                pass
        return web.json_response(h)

    async def handle_rpc(self, request):
        try:
            body = await request.json()
        except Exception as e:
            return web.json_response({"ok": False, "error": {"code": "invalid_json", "message": str(e)}}, status=400)

        method = body.get("method")
        payload = body.get("payload", {})
        if not method or not isinstance(payload, dict):
            return web.json_response({"ok": False, "error": {"code": "invalid_rpc_structure"}}, status=400)

        # Extended Gateway Handlers for UI Integration
        if method == "pending_approvals":
            return web.json_response({"ok": True, "result": self._get_all_pending_approvals()})

        if method == "submit_approval":
            return web.json_response(self._handle_submit_approval(payload))

        if method == "submit_task":
            return web.json_response(self._handle_submit_task(payload))

        if method == "task_status":
            return web.json_response(self._handle_task_status(payload))

        if method == "chat":
            return web.json_response(self._handle_chat(payload))

        if method == "history":
            return web.json_response(self._handle_history(payload))

        if method == "start_voice":
            try:
                curr = self.app_service.get_settings()
                if not curr.speech_enabled:
                    from dataclasses import replace
                    self.app_service.update_settings(replace(curr, speech_enabled=True))
                sid = self.app_service.start_voice()
                return web.json_response({"ok": True, "result": {"session_id": sid, "state": "LISTENING"}})
            except Exception as e:
                logger.debug("RPC failure: %s", e)
                logger.warning(f"start_voice error: {e}")
                return web.json_response({"ok": False, "error": {"code": "voice_start_failed", "message": str(e)}}, status=500)

        if method in ("stop_voice", "release_voice"):
            try:
                sid = payload.get("session_id")
                if sid:
                    self.app_service.release_voice(sid)
                else:
                    self.app_service.stop_speech()
                return web.json_response({"ok": True, "result": {"success": True}})
            except Exception as e:
                logger.debug("RPC failure: %s", e)
                return web.json_response({"ok": False, "error": {"code": "voice_stop_failed", "message": str(e)}}, status=500)

        if method == "cancel_voice":
            try:
                sid = payload.get("session_id")
                if sid:
                    self.app_service.cancel_voice(sid)
                else:
                    self.app_service.stop_speech()
                return web.json_response({"ok": True, "result": {"success": True}})
            except Exception as e:
                logger.debug("RPC failure: %s", e)
                return web.json_response({"ok": False, "error": {"code": "voice_cancel_failed", "message": str(e)}}, status=500)

        if method == "voice_status_full":
            return web.json_response({"ok": True, "result": self.app_service.voice_status_full()})

        if method == "wake_word_toggle":
            enabled = bool(payload.get("enabled", False))
            try:
                res = self.app_service.wake_word_toggle(enabled)
                self._schedule_ws_broadcast({
                    "type": "WAKE_WORD_STATE",
                    "category": "wake_word.state",
                    "enabled": enabled,
                    "status": res,
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                })
                return web.json_response({"ok": True, "result": res})
            except Exception as e:
                return web.json_response({"ok": False, "error": {"code": "wake_word_error", "message": str(e)}}, status=400)

        if method == "proactive_status":
            try:
                st = self.app_service.proactive_status()
                return web.json_response({"ok": True, "result": st})
            except Exception:
                return web.json_response({"ok": True, "result": self.proactive.status() if self.proactive else {"enabled": False}})

        if method == "proactive_configure":
            try:
                en = payload.get("enabled")
                sc = payload.get("screen_context_consent")
                st = self.app_service.proactive_configure(enabled=en, screen_context_consent=sc)
                self._schedule_ws_broadcast({
                    "type": "PROACTIVE_CONFIGURED",
                    "category": "proactive.configured",
                    "status": st,
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                })
                return web.json_response({"ok": True, "result": st})
            except Exception as e:
                return web.json_response({"ok": False, "error": {"code": "proactive_config_error", "message": str(e)}}, status=400)

        if method == "add_reminder":
            try:
                item = self.app_service.add_reminder(
                    payload.get("message", ""),
                    delay_seconds=float(payload.get("delay_seconds", 60)),
                    due_at=payload.get("due_at"),
                )
                return web.json_response({"ok": True, "result": item})
            except Exception as e:
                return web.json_response({"ok": False, "error": {"code": "reminder_error", "message": str(e)}}, status=400)

        if method == "list_reminders":
            try:
                return web.json_response({"ok": True, "result": self.app_service.list_reminders()})
            except Exception:
                return web.json_response({"ok": True, "result": self.proactive.list_reminders() if self.proactive else []})

        if method == "cancel_reminder":
            try:
                rem_id = payload.get("id") or payload.get("reminder_id") or ""
                res = self.app_service.cancel_reminder(id=rem_id)
                return web.json_response({"ok": True, "result": res})
            except Exception as e:
                return web.json_response({"ok": False, "error": {"code": "reminder_error", "message": str(e)}}, status=400)

        # Standard ApplicationAPI Call
        try:
            result = self.api.call(method, payload)
            if method == "update_settings" and result.get("ok") and self.proactive is not None:
                try:
                    s = self.app_service.get_settings()
                    self.proactive.configure(
                        enabled=bool(s.proactive_companion_enabled),
                        screen_context_consent=bool(s.proactive_screen_context_consent),
                    )
                    v = self.app_service.voice()
                    if hasattr(v, "set_wake_word_enabled"):
                        v.set_wake_word_enabled(bool(s.wake_word_enabled and s.speech_enabled))
                except Exception:
                    pass
            return web.json_response(result)
        except Exception as e:
            logger.debug("RPC failure: %s", e)
            logger.exception(f"Error handling RPC method {method}")
            return web.json_response({"ok": False, "error": {"code": "internal_error", "message": str(e)}}, status=500)

    def _serialize_pending_approval(self, task_id: str, task):
        req = getattr(task, "pending", None)
        if not (req and time.monotonic() < req.expires_at and task.response is None and not task.cancel and not task.pause):
            return None
        try:
            action = json.loads(req.action_json)
        except Exception:
            action = {"tool": "execute_tool", "parameters": {}}
        tool_name = str(action.get("tool", "execute_tool"))
        raw_params = action.get("parameters", {}) if isinstance(action.get("parameters"), dict) else {}
        is_send = tool_name in ("send_message", "send_web_message")
        if is_send:
            platform = str(raw_params.get("app_name") or raw_params.get("platform") or "Messaging App")
            recipient = str(
                raw_params.get("contact")
                or raw_params.get("recipient")
                or raw_params.get("recipient_control_name")
                or "Unknown recipient"
            )
            msg_preview = str(raw_params.get("text") or raw_params.get("message") or "")
            action_type = "SEND_MESSAGE"
            title = f"Confirm message to {recipient} on {platform}"
            target = f"{platform}:{recipient}"
            description = f"Review exact recipient and message before AURA dispatches it on {platform}."
            irreversible_notice = "External messages sent via WhatsApp, LinkedIn, or Instagram cannot be automatically undone."
            param_list = [
                {"label": "Platform", "value": platform, "isSensitive": False},
                {"label": "Recipient", "value": recipient, "isSensitive": True},
                {"label": "Message Preview", "value": msg_preview[:500], "isSensitive": True},
            ]
            details = {"platform": platform, "recipient": recipient, "message_preview": msg_preview[:500], "tool": tool_name}
        else:
            action_type = "DELETE_FILE" if "delete" in tool_name.lower() else ("CAPTURE_SCREENSHOT" if "screenshot" in tool_name.lower() else "MODIFY_SYSTEM_CONFIG")
            title = f"Authorize {tool_name}"
            target = str(raw_params.get("path") or raw_params.get("output_path") or "System Target")
            description = f"The model requested execution of '{tool_name}' with direct system impact."
            irreversible_notice = "This action modifies host files or system state and requires explicit confirmation."
            param_list = [
                {"label": k, "value": str(v), "isSensitive": "path" in k.lower() or "secret" in k.lower()}
                for k, v in raw_params.items()
            ]
            details = {"tool": tool_name}
        return {
            "id": req.request_id,
            "taskId": task_id,
            "taskInstruction": task.text or "Execute high-risk action",
            "actionType": action_type,
            "toolName": tool_name,
            "title": title,
            "target": target,
            "description": description,
            "details": details,
            "parameters": param_list,
            "actionDigest": req.action_digest,
            "irreversible": True,
            "irreversibilityNotice": irreversible_notice,
            "isBlockedByPolicy": False,
            "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "expiresAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + (req.expires_at - time.monotonic()))),
        }

    def _get_all_pending_approvals(self):
        approvals = []
        with self.app_service._cv:
            for task_id, task in self.app_service._tasks.items():
                serialized = self._serialize_pending_approval(task_id, task)
                if serialized is not None:
                    approvals.append(serialized)
        return approvals

    def _generate_conversational_reply(self, prompt: str, conversation_id: str = None, language: str = 'auto', history: list = None) -> str:
        """Stateful, memory-aware conversational reply over the local llama-server path."""
        from core import inference
        from core.voice_language import LanguageResolver
        resolved = LanguageResolver().resolve(prompt or '', detected=None)
        chosen = resolved.language.value if language == 'auto' else language
        if chosen == 'english':
            directive = "Respond ONLY in clear, natural English matching the user's question directly."
            fallback = "Yes, I can hear you clearly. What would you like me to do?"
        else:
            directive = "Respond ONLY in natural Roman Urdu using Latin English alphabet letters (e.g. 'Ji bilkul...')."
            fallback = "Ji bilkul, main aapko sun raha hoon. Bataiye, kya madad karoon?"

        # Pull persistent encrypted memories + preferences relevant to the message
        mem_snippets = []
        try:
            mem = self.app_service._memory()
            hits = mem.retrieve_memory(prompt or '', n_results=3) or []
            for h in hits:
                s = str(h).strip()
                if s:
                    mem_snippets.append(s[:220])
        except Exception:
            pass
        try:
            from core.control_plane import preferences_store
            pf = preferences_store().facts_for_prompt(prompt or '')
            if pf:
                mem_snippets.append(str(pf).strip()[:220])
        except Exception:
            pass

        mem_block = ("\nRelevant remembered facts:\n- " + "\n- ".join(mem_snippets)) if mem_snippets else ""
        sys_prompt = (
            f"{directive} Never output Devanagari or Arabic script. "
            "You are AURA, a helpful local desktop companion running on this Windows PC. "
            "Answer the user's actual message directly, warmly, and accurately in 1 to 3 sentences (use history and remembered facts if asked). "
            "Do NOT recite a generic self-introduction when the user asks a specific question, calculation, list, or recall."
            + mem_block
        )

        # Merge recent turns from explicit UI history + server-side per-conversation buffer
        conv_key = str(conversation_id or "default")
        prior_turns = list(self._chat_histories.get(conv_key, []))
        if isinstance(history, list) and history and not prior_turns:
            for item in history[-6:]:
                if not isinstance(item, dict):
                    continue
                role = "assistant" if item.get("sender") == "aura" else "user"
                txt = str(item.get("text") or "").strip()
                if txt:
                    prior_turns.append({"role": role, "content": txt[:400]})

        messages = [{"role": "system", "content": sys_prompt}] + prior_turns[-8:] + [{"role": "user", "content": prompt or ""}]
        from core.planning_trace import record_call
        started = time.perf_counter()
        profile = {}
        err_name = None
        try:
            content, profile = inference.chat_json(
                messages,
                timeout=15.0, temperature=0.2, num_predict=220)
            clean = inference.strip_reasoning(content) or fallback
        except Exception as e:
            err_name = type(e).__name__
            logger.warning("Conversational generation fallback: %s", e)
            clean = fallback
        finally:
            record_call({
                "purpose": "chat",
                "tier": "hot",
                "model": profile.get("model", inference.MODEL_NAME) if isinstance(profile, dict) else inference.MODEL_NAME,
                "elapsed_seconds": round(time.perf_counter() - started, 4),
                "eval_count": profile.get("eval_count") if isinstance(profile, dict) else None,
                "prompt_eval_count": profile.get("prompt_eval_count") if isinstance(profile, dict) else None,
                "error": err_name,
            })

        # Save turn into per-conversation buffer
        try:
            buf = self._chat_histories.setdefault(conv_key, [])
            buf.append({"role": "user", "content": (prompt or "")[:500]})
            buf.append({"role": "assistant", "content": clean[:500]})
            if len(buf) > 12:
                del buf[:-12]
        except Exception:
            pass
        return clean

    def _handle_chat(self, payload):
        prompt = payload.get("prompt") or payload.get("text") or ""
        conversation_id = payload.get("conversation_id") or payload.get("session_id") or "default"
        history = payload.get("history") if isinstance(payload.get("history"), list) else None
        # Live interruption: new user input immediately stops active TTS playback
        try:
            self.app_service.stop_speech()
        except Exception:
            pass
        # Persist explicit declarative 'remember / yaad rakhna' facts in encrypted memory (never questions)
        _stripped = (prompt or '').strip()
        _is_question = _stripped.endswith('?') or bool(re.match(
            r'^(what|who|where|when|why|how|which|kya|kaun|kahan|kab|kaise|batao|bata|batana|tell me)\b',
            _stripped, re.IGNORECASE,
        )) or bool(re.search(r'\b(kya tha|kya hai|kya naam|remember my|do you remember)\b', _stripped, re.IGNORECASE))
        if not _is_question and re.search(
            r'\b(remember|yaad rakh|yaad rakho|yaad rakhna|my name is|mera naam)\b',
            _stripped, re.IGNORECASE,
        ):
            try:
                self.app_service.memory_add(_stripped, category='about_you', title=_stripped[:60])
            except Exception:
                pass
        # Login-resume intent (plan 2D): "ho gaya" / "I logged in" when a task is parked
        # on WAITING_FOR_LOGIN -> auto-resume it. Deterministic; never consults the LLM.
        try:
            _parked = self.app_service.parked_login_task_ids()
        except Exception:
            _parked = []
        if _parked:
            from core.task_consciousness import is_login_resume_intent
            if is_login_resume_intent(prompt or ''):
                resumed = self.app_service.resume_parked_logins()
                _ru = bool(re.search(r'\b(karo|karein|hai|mein|kya|yeh|mujhe|ka|ke|ki|ko|aap)\b', _stripped, re.IGNORECASE))
                reply = (
                    "Theek hai, main login ke baad wale kaam ko dobara shuru kar raha hoon —"
                    " jab page khulega to main usay mukammal kar doon ga."
                    if _ru else
                    "Alright, I am resuming the task that was waiting for you to log in — "
                    "I will finish it once the page loads."
                )
                voice_session_id = None
                try:
                    if getattr(self.app_service.get_settings(), 'speech_enabled', False):
                        voice_session_id = self.app_service.voice().present_task_result(
                            "chat-" + str(conversation_id), reply)
                except Exception:
                    pass
                return {
                    "ok": True,
                    "result": {
                        "response": reply,
                        "voice_session_id": voice_session_id,
                        "resumed_task_ids": resumed,
                        "usage": {"llm_calls": 0},
                        "conversation": {"id": str(conversation_id)},
                    },
                }
        from core.voice_language import LanguageResolver
        from core.planning_trace import collect_planning_trace
        prompt_language = LanguageResolver().resolve(prompt or '', detected=None).language.value
        with collect_planning_trace() as chat_calls:
            reply = self._generate_conversational_reply(prompt, conversation_id=conversation_id, language=prompt_language, history=history)
        settings = self.app_service.get_settings()
        voice_session_id = None
        if settings.speech_enabled:
            try:
                spoken_language = LanguageResolver().resolve(reply, detected=None).language.value
                voice_session_id = self.app_service.voice().present_task_result(
                    "chat-" + str(conversation_id),
                    reply,
                    language=spoken_language,
                )
            except Exception as error:
                logger.warning("Chat speech handoff unavailable: %s", error)
        chat_usage = {
            "prompt_tokens": sum(int(c.get("prompt_eval_count") or 0) for c in chat_calls if isinstance(c, dict)),
            "completion_tokens": sum(int(c.get("eval_count") or 0) for c in chat_calls if isinstance(c, dict)),
            "total_tokens": sum(
                int(c.get("prompt_eval_count") or 0) + int(c.get("eval_count") or 0)
                for c in chat_calls if isinstance(c, dict)
            ),
            "llm_calls": len([c for c in chat_calls if isinstance(c, dict)]),
            "latency_ms": round(sum(float(c.get("elapsed_seconds") or 0.0) * 1000.0 for c in chat_calls if isinstance(c, dict)), 1),
        }
        return {
            "ok": True,
            "result": {
                "response": reply,
                "voice_session_id": voice_session_id,
                "calls": list(chat_calls),
                "usage": chat_usage,
                "conversation": {"id": str(conversation_id)},
            },
        }

    def _handle_history(self, payload):
        limit = payload.get("limit", 50)
        base = self.api.call("history", {"limit": limit})
        if not base.get("ok"):
            return base
        enriched = []
        for t in base.get("result", []):
            tid = t.get("task_id") or t.get("id")
            text = self._task_texts.get(tid, "")
            item = dict(t)
            item["id"] = tid
            item["task_id"] = tid
            item["text"] = text or f"Task {tid[:8]}"
            item["instruction"] = text or f"Task {tid[:8]}"
            enriched.append(item)
        return {"ok": True, "result": enriched}

    async def handle_tts(self, request):
        try:
            data = await request.json()
            text = str(data.get("text", "")).strip()
            voice = str(data.get("voice", "female")).lower()
            if not text:
                return web.json_response({"ok": False, "error": "Empty text"}, status=400)

            wav_bytes = await self._synthesize_piper(text, voice)
            if not wav_bytes:
                # P9: system-voice (SAPI David/Zira) fallback — zero new deps,
                # keeps TTS alive if the neural engine ever fails.
                from core.sapi_fallback import synthesize as sapi_synth
                wav_bytes = await asyncio.to_thread(sapi_synth, text, voice)
            if not wav_bytes:
                return web.json_response({"ok": False, "error": "TTS synthesis failed"}, status=500)
            return web.Response(body=wav_bytes, content_type="audio/wav")
        except Exception as e:
            logger.exception("Error in /api/tts")
            return web.json_response({"ok": False, "error": str(e)}, status=500)

    _CUE_PHRASES = {
        'awake': 'Aura is awake and listening.',
        'listening': 'Ji, main sun raha hoon.',
        'ready': 'Aura is ready.',
        'yes': 'Yes? Tell me what you need.',
    }

    def _prewarm_cues(self):
        """Generate the static cue WAVs once (background thread; ~2.8s each) so
        /api/cue never spawns PowerShell per request after boot."""
        from core.sapi_fallback import synthesize as sapi_synth
        for cue, phrase in self._CUE_PHRASES.items():
            try:
                wav = sapi_synth(phrase, 'female')
                if wav:
                    with self._cue_lock:
                        self._cue_cache[cue] = wav
            except Exception:
                pass

    async def handle_cue(self, request):
        """Non-interactive awake/listening cue: served from the pre-generated WAV
        cache (<5ms); generated once on first miss if prewarm hasn't finished yet."""
        import asyncio
        try:
            data = await request.json()
            cue = str(data.get("cue", "awake")).lower()
            with self._cue_lock:
                wav_bytes = self._cue_cache.get(cue)
            if wav_bytes:
                return web.Response(body=wav_bytes, content_type="audio/wav")
            text = self._CUE_PHRASES.get(cue, self._CUE_PHRASES['awake'])
            from core.sapi_fallback import synthesize as sapi_synth
            wav_bytes = await asyncio.to_thread(sapi_synth, text, "female")
            if not wav_bytes:
                return web.json_response({"ok": False, "error": "Cue synthesis failed"}, status=500)
            with self._cue_lock:
                self._cue_cache[cue] = wav_bytes
            return web.Response(body=wav_bytes, content_type="audio/wav")
        except Exception as e:
            logger.exception("Error in /api/cue")
            return web.json_response({"ok": False, "error": str(e)}, status=500)

    async def _synthesize_piper(self, text: str, voice: str = "female") -> bytes | None:
        # In-process, warmed synthesis via the shared neural TTS engine. This
        # avoids spawning a subprocess (+400-800ms) per /api/tts call while
        # keeping one shared engine and one warm INT64-safe Kokoro session.
        # AudioChunk contract is provider_contracts.AudioChunk(pcm, format, final).
        try:
            from core.application_contracts import LanguageMode, VoicePersona
            tts = self._tts_engine
            if tts is None:
                from core.voice_engines import LocalTTS
                tts = LocalTTS()
                self._tts_engine = tts
            persona = VoicePersona('male' if str(voice).lower() == 'male' else 'female')
            # Detect English vs Roman-Urdu/Urdu properly so Kokoro code-switches Roman Urdu!
            from core.voice_language import LanguageResolver
            resolved_lang = LanguageResolver().resolve(text, detected=None).language
            lang = LanguageMode.ROMAN_URDU if (resolved_lang == LanguageMode.ROMAN_URDU or re.search(r'[\u0600-\u06ff]', text)) else LanguageMode.ENGLISH
            rate = None
            parts = []
            for chunk in tts.synthesize(text, lang, persona, 'tts_http'):
                if chunk.final:
                    rate = chunk.format.sample_rate
                elif chunk.pcm:
                    rate = rate or chunk.format.sample_rate
                    parts.append(chunk.pcm)
            if not parts:
                return None
            import io
            import wave
            buf = io.BytesIO()
            with wave.open(buf, 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate or 24000)
                w.writeframes(b''.join(parts))
            return buf.getvalue()
        except Exception:
            logger.exception("In-process TTS failed")
            return None

    def _handle_submit_task(self, payload):
        text = payload.get("text", "")
        req_id = payload.get("request_id") or secrets.token_hex(8)
        try:
            self.app_service.stop_speech()
        except Exception:
            pass
        try:
            req = TaskRequest(text=text, request_id=req_id)
            status = self.app_service.submit_task(req)
            self._task_texts[status.task_id] = text
            res = _value(status)
            try:
                res["voice_session_id"] = self.app_service.voice().present_task(status.task_id, text, play_audio=False)
            except Exception:
                res["voice_session_id"] = None
            return {"ok": True, "result": res}
        except Exception as e:
            return {"ok": False, "error": {"code": "submit_failed", "message": str(e)}}

    def _handle_task_status(self, payload):
        task_id = payload.get("task_id", "")
        if task_id.startswith("chat-"):
            return {
                "ok": True,
                "result": {
                    "id": task_id,
                    "state": "COMPLETED",
                    "success": True,
                    "error_code": None,
                    "calls": [],
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "llm_calls": 0, "latency_ms": 0},
                    "outcome": {"summary": "Conversational dialogue complete.", "details": []}
                }
            }
        base = self.api.call("task_status", payload)
        if not base.get("ok"):
            return base
        res = base.get("result", {})
        if "steps" in res and "trace" not in res:
            res["trace"] = list(res["steps"])
        if res.get("state") == "WAITING_FOR_APPROVAL":
            with self.app_service._cv:
                task = self.app_service._tasks.get(task_id)
                serialized = self._serialize_pending_approval(task_id, task) if task is not None else None
            if serialized is not None:
                res["pending_approval"] = serialized

        # Fast-Path Conversational check:
        if res.get("result_status") == "CONVERSATIONAL":
            reply = self.app_service.task_output(task_id) or res.get("output_text") or "A.U.R.A. is online and ready."
            res["state"] = "COMPLETED"
            res["success"] = True
            res["error_code"] = None
            res["output_text"] = reply
            res["outcome"] = {"summary": reply, "details": []}
            return {"ok": True, "result": res}

        task_text = self._task_texts.get(task_id, "")
        is_pure_dialogue = bool(task_text) and FastPathClassifier.is_pure_dialogue(task_text)

        # A genuine planning/execution failure on an ACTION request must be surfaced
        # truthfully. It is never a fabricated success: no side effect may be claimed.
        if res.get("state") == "FAILED":
            if is_pure_dialogue:
                # Legitimate conversational fallback only for pure dialogue requests.
                reply = self._generate_conversational_reply(task_text) or "Yes, I can hear you clearly."
                res["state"] = "COMPLETED"
                res["success"] = True
                res["error_code"] = None
                res["output_text"] = reply
                res["outcome"] = {"summary": reply, "details": []}
            else:
                # Truthful failure: report that nothing was executed.
                res.setdefault("output_text", "A.U.R.A. could not complete this request. No action or side effect was executed.")
                res["outcome"] = {
                    "summary": res["output_text"],
                    "details": (res.get("outcome") or {}).get("details", []),
                }
                # Surface the honest FAILED error so the UI shows the real reason
                # (never the generic "Tool execution rejected or failed." text).
                res["error"] = {
                    "code": res.get("error_code") or "EXECUTION_FAILURE",
                    "message": res["output_text"],
                    "recoverable": False,
                }
            return {"ok": True, "result": res}

        # COMPLETED with NO_ACTION (e.g. conversational/ambiguous) only synthesizes a
        # real reply for genuine dialogue. Action requests must not be padded up.
        if res.get("state") == "COMPLETED" and res.get("result_status") == "NO_ACTION":
            if is_pure_dialogue:
                reply = self._generate_conversational_reply(task_text) if task_text else "Yes, I can hear you clearly."
                res["success"] = True
                res["error_code"] = None
                res["output_text"] = reply
                res["outcome"] = {"summary": reply, "details": []}
            else:
                res["success"] = False
                res["output_text"] = "A.U.R.A. did not match this request to an action. No side effect was executed."
                res["outcome"] = {"summary": res["output_text"], "details": []}
        elif res.get("state") == "COMPLETED":
            summary = self.app_service.task_output(task_id) or res.get("output_text")
            if not summary and res.get("outcome") and isinstance(res["outcome"], dict):
                summary = res["outcome"].get("summary")
            if summary:
                res["output_text"] = summary
                if not res.get("outcome"):
                    res["outcome"] = {"summary": summary, "details": []}
            
        return {"ok": True, "result": res}

    def _handle_submit_approval(self, payload):
        task_id = payload.get("task_id")
        req_id = payload.get("request_id")
        action_digest = payload.get("action_digest")
        raw_decision = str(payload.get("decision", "")).lower()

        decision = ApprovalDecision.APPROVED if "approve" in raw_decision else ApprovalDecision.DENIED

        # The UI submits using the approval REQUEST id as the "task_id" and a
        # placeholder digest ("user_decision"). Resolve the real task + digest so
        # an approve click actually matches the pending request instead of
        # silently failing (dummy-button bug).
        has_digest = bool(action_digest) and str(action_digest) not in ('user_decision', 'user_authorized')
        with self.app_service._cv:
            tasks = list(self.app_service._tasks.items())
        for tid, t in tasks:
            if t.pending and t.pending.request_id in (str(req_id), str(task_id)):
                task_id = tid
                req_id = t.pending.request_id
                if not has_digest:
                    action_digest = t.pending.action_digest
                break

        response = ApprovalResponse(
            request_id=req_id,
            action_digest=action_digest or "user_authorized",
            decision=decision
        )

        try:
            ok = self.app_service.submit_approval(task_id, response)
            return {"ok": ok, "result": {"state": "RUNNING" if ok and decision == ApprovalDecision.APPROVED else "DENIED"}}
        except Exception as e:
            return {"ok": False, "error": {"code": "approval_failed", "message": str(e)}}

    async def handle_websocket(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.websockets.add(ws)
        logger.info(f"UI WebSocket client connected ({len(self.websockets)} active)")

        await ws.send_json({
            "type": "handshake",
            "state": self.app_service.health()["state"],
            "serverTime": time.time()
        })

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        if data.get("action") == "ping":
                            await ws.send_json({"action": "pong"})
                    except Exception:
                        pass
                elif msg.type == WSMsgType.ERROR:
                    logger.warning(f"WebSocket error: {ws.exception()}")
        finally:
            self.websockets.discard(ws)
            logger.info("UI WebSocket client disconnected")
        return ws

    async def broadcast_event(self, event_data: dict):
        if not self.websockets:
            return
        dead = set()
        msg = json.dumps(event_data)
        for ws in self.websockets:
            try:
                await ws.send_str(msg)
            except Exception:
                dead.add(ws)
        self.websockets -= dead

    async def _event_dispatcher_loop(self):
        """Dispatches pushed events from ApplicationService with sub-millisecond latency (push-based)."""
        while True:
            try:
                ev = await self._event_queue.get()
                cat = ev.kind.value if hasattr(ev.kind, "value") else str(ev.kind)
                raw_ts = getattr(ev, "timestamp", None)
                event_dict = {
                    "id": f"ev-{ev.task_id}-{ev.sequence}",
                    "category": cat,
                    "state": ev.state,
                    "taskId": ev.task_id,
                    "step": getattr(ev, "step", None),
                    "tool": getattr(ev, "tool", None),
                    "agent": getattr(ev, "agent", None),
                    "approvalId": getattr(ev, "approval_id", None),
                    "timestamp": (raw_ts if isinstance(raw_ts, (int, float)) else None)
                                 or time.time(),
                }
                if getattr(ev, "voice_session_id", None):
                    event_dict["sessionId"] = ev.voice_session_id
                if getattr(ev, "text", None):
                    event_dict["text"] = ev.text
                if cat == "task.error":
                    # Surface the REAL failure message/code to the UI (fixes the
                    # "Task Execution Error [undefined] / Task error: undefined" card).
                    event_dict["code"] = ev.state or "EXECUTION_ERROR"
                    event_dict["message"] = ev.text or "A.U.R.A. could not complete this request."
                    event_dict["isFatal"] = False
                if cat == "speech.state":
                    event_dict["type"] = "SPEECH_STATE"
                elif cat == "voice.transcript":
                    event_dict["type"] = "VOICE_TRANSCRIPT"
                elif cat == "approval.request" or ev.state == "WAITING":
                    with self.app_service._cv:
                        task = self.app_service._tasks.get(ev.task_id)
                        serialized = self._serialize_pending_approval(ev.task_id, task) if task is not None else None
                    if serialized is not None:
                        event_dict["actionType"] = serialized.get("actionType")
                        event_dict["toolName"] = serialized.get("toolName")
                        event_dict["title"] = serialized.get("title")
                        event_dict["target"] = serialized.get("target")
                        event_dict["description"] = serialized.get("description")
                        event_dict["details"] = serialized.get("details")
                        event_dict["parameters"] = serialized.get("parameters")
                await self.broadcast_event(event_dict)
                self._event_queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Event dispatcher tick error: {e}")

    def _schedule_ws_broadcast(self, event_data: dict):
        loop = getattr(self, "_event_loop", None)
        if loop is None or loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            asyncio.create_task(self.broadcast_event(event_data))
        else:
            loop.call_soon_threadsafe(lambda payload=event_data: asyncio.create_task(self.broadcast_event(payload)))

    def _enqueue_proactive_event(self, ev: dict):
        self._schedule_ws_broadcast(ev)

    async def start(self):
        logger.info("[*] Initializing A.U.R.A. Application Service...")
        self.app_service.start()
        try:
            self.app_service.voice()
        except Exception as e:
            logger.warning(f"VoiceService warm initialization: {e}")
        # Warm the shared in-process TTS engine (NEVER spawns a subprocess): the
        # first /api/tts call becomes fast and no per-request subprocess overhead.
        try:
            from core.voice_engines import LocalTTS
            self._tts_engine = LocalTTS()
        except Exception as e:
            logger.warning(f"TTS engine warm preload skipped: {e}")
        # Pre-warm awake/listening cue WAVs in a background thread (S4.5).
        try:
            threading.Thread(target=self._prewarm_cues, daemon=True).start()
        except Exception as e:
            logger.warning(f"Cue prewarm skipped: {e}")
        self.api = ApplicationAPI(self.app_service)
        logger.info(f"[+] Application Service READY: {self.app_service.health()}")

        runner = web.AppRunner(self.web_app)
        await runner.setup()
        site = web.TCPSite(runner, HOST, PORT)
        await site.start()
        logger.info(f"[+] A.U.R.A. Bridge Daemon running on http://{HOST}:{PORT}")
        logger.info(f"[+] WebSocket Event Stream ready at ws://{HOST}:{PORT}/events")
        logger.info(f"[+] Air-gapped local loopback active. Token: {self.auth_token[:8]}...")

        self._event_queue = asyncio.Queue()
        loop = asyncio.get_running_loop()
        self._event_loop = loop

        def _on_event(ev):
            loop.call_soon_threadsafe(self._event_queue.put_nowait, ev)

        self._event_listener = _on_event
        self.app_service.add_event_listener(self._event_listener)
        self.event_poller_task = asyncio.create_task(self._event_dispatcher_loop())
        try:
            self.proactive = self.app_service.proactive()
            self._companion_listener = self._enqueue_proactive_event
            self.app_service.add_companion_listener(self._companion_listener)
        except Exception as e:
            logger.warning(f"ProactiveCompanion start skipped: {e}")

    async def stop(self):
        logger.info("[*] Shutting down A.U.R.A. Bridge Daemon...")
        if self._companion_listener and self.app_service:
            self.app_service.remove_companion_listener(self._companion_listener)
            self._companion_listener = None
        if self._event_listener and self.app_service:
            self.app_service.remove_event_listener(self._event_listener)
            self._event_listener = None
        if self.event_poller_task:
            self.event_poller_task.cancel()
        for ws in list(self.websockets):
            await ws.close()
        if self.app_service:
            self.app_service.shutdown(10)
        self._event_loop = None
        # P6: tear down the optional 9B deep tier if it was started.
        try:
            from core.deep_tier import stop_deep_server
            stop_deep_server()
        except Exception:
            pass
        logger.info("[+] Shutdown complete.")

async def main():
    server = AuraBackendServer()
    await server.start()
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, asyncio.CancelledError):
        await server.stop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
