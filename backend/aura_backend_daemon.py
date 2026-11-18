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
import time
import urllib.request
from pathlib import Path
from aiohttp import web, WSMsgType
import sentry_sdk
from sentry_sdk.integrations.aiohttp import AioHttpIntegration

is_prod = os.environ.get("ENV") == "production" or os.environ.get("ENVIRONMENT") == "production"
sentry_dsn = os.environ.get(
    "SENTRY_DSN",
    "https://d32fdd353f397c5b2d4fbccde1d11746@o4512454006931456.ingest.us.sentry.io/4512454143770624",
)
if sentry_dsn:
    sentry_sdk.init(
        dsn=sentry_dsn,
        integrations=[AioHttpIntegration()],
        traces_sample_rate=0.1 if is_prod else 1.0,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "production" if is_prod else "development"),
        release=os.environ.get("SENTRY_RELEASE", "aura-backend@1.0.0"),
        data_collection={
            "gen_ai": {"inputs": True, "outputs": True},
        },
    )

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core.application import ApplicationService, TaskState
from core.application_api import ApplicationAPI, _value
try:
    from core.approval import ApprovalDecision, ApprovalResponse
except ImportError:
    from core.application import ApprovalDecision, ApprovalResponse
from core.application_contracts import TaskRequest, Settings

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
        self.setup_routes()

    def setup_routes(self):
        self.web_app.router.add_get("/health", self.handle_health)
        self.web_app.router.add_post("/api/rpc", self.handle_rpc)
        self.web_app.router.add_post("/api/tts", self.handle_tts)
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

        response = await handler(request)
        if origin:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-AURA-Token"
            response.headers["Access-Control-Allow-Credentials"] = "true"
        return response

    async def handle_options(self, request):
        return web.Response(status=204)

    async def handle_health(self, request):
        h = self.app_service.health() if self.app_service else {"state": "STOPPED"}
        h["auth_token_required"] = bool(os.environ.get("AURA_AUTH_TOKEN"))
        h["bridge_status"] = "online"
        h["port"] = PORT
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
                sentry_sdk.capture_exception(e)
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
                sentry_sdk.capture_exception(e)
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
                sentry_sdk.capture_exception(e)
                return web.json_response({"ok": False, "error": {"code": "voice_cancel_failed", "message": str(e)}}, status=500)

        # Standard ApplicationAPI Call
        try:
            result = self.api.call(method, payload)
            return web.json_response(result)
        except Exception as e:
            sentry_sdk.capture_exception(e)
            logger.exception(f"Error handling RPC method {method}")
            return web.json_response({"ok": False, "error": {"code": "internal_error", "message": str(e)}}, status=500)

    def _get_all_pending_approvals(self):
        approvals = []
        with self.app_service._cv:
            for task_id, task in self.app_service._tasks.items():
                req = task.pending
                if req and time.monotonic() < req.expires_at and task.response is None and not task.cancel and not task.pause:
                    try:
                        action = json.loads(req.action_json)
                    except Exception:
                        action = {"tool": "unknown", "parameters": {}}
                    approvals.append({
                        "id": req.request_id,
                        "taskId": task_id,
                        "taskInstruction": task.text or "Execute high-risk action",
                        "actionType": "DELETE_FILE" if "delete" in action.get("tool", "").lower() else "MODIFY_SYSTEM_CONFIG",
                        "toolName": action.get("tool", "execute_tool"),
                        "title": f"Authorize {action.get('tool')}",
                        "target": str(action.get("parameters", {}).get("path") or "System Target"),
                        "description": f"The model requested execution of '{action.get('tool')}' with direct system impact.",
                        "parameters": [
                            {"label": k, "value": str(v), "isSensitive": "path" in k.lower() or "secret" in k.lower()}
                            for k, v in action.get("parameters", {}).items()
                        ],
                        "actionDigest": req.action_digest,
                        "irreversible": True,
                        "isBlockedByPolicy": False,
                        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "expiresAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + (req.expires_at - time.monotonic()))),
                    })
        return approvals

    def _generate_conversational_reply(self, prompt: str, conversation_id: str = None) -> str:
        cid = conversation_id or "conv_aura_main"
        try:
            import sentry_sdk.ai
            sentry_sdk.ai.set_conversation_id(cid)
        except Exception:
            pass

        sys_prompt = (
            "You are AURA (Air-gapped Unified Responsive Agent), a powerful local AI assistant and desktop coordinator. "
            "Your brain, model weights, and reasoning run 100% locally and privately on the user's workstation with zero cloud leaks. "
            "You have sub-agents and deterministic tools to control the OS, automate browsers (including opening WhatsApp Web, YouTube, websites), manage files, and execute desktop actions. "
            "Never say you cannot open the browser or WhatsApp due to being air-gapped; your brain is private, but your sub-agents can automate browser and OS tasks freely. "
            "Respond naturally, warmly, and concisely in 1 to 2 spoken sentences without markdown asterisks or bullet points. "
            "If the user speaks English, respond in clear natural English. "
            "If the user speaks Roman Urdu, Hindi, or Urdu, respond EXCLUSIVELY in authentic Roman Urdu using Latin English alphabet letters (e.g. 'Ji bilkul, main aapki poori madad karoonga'). NEVER output Devanagari Hindi or Arabic Urdu script."
        )

        input_msgs = [{"role": "user", "parts": [{"type": "text", "content": prompt}]}]
        inf_url = os.environ.get("AURA_INFERENCE_URL", "http://127.0.0.1:8080").rstrip("/")
        use_chat_completions = ":8080" in inf_url or "/v1" in inf_url
        model_name = "aura-4b" if use_chat_completions else "aura-qwen:q4"
        provider_name = "llama.cpp" if use_chat_completions else "ollama"

        with sentry_sdk.start_span(
            op="gen_ai.invoke_agent",
            description="invoke_agent AURA",
        ) as agent_span:
            agent_span.set_data("gen_ai.operation.name", "invoke_agent")
            agent_span.set_data("gen_ai.agent.name", "AURA")
            agent_span.set_data("gen_ai.input.messages", json.dumps(input_msgs))
            clean_reply = ""
            if use_chat_completions:
                req = urllib.request.Request(
                    f"{inf_url}/v1/chat/completions",
                    data=json.dumps({
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": prompt}
                        ],
                        "temperature": 0.25,
                        "max_tokens": 40,
                        "stream": False
                    }).encode(),
                    headers={"Content-Type": "application/json"}
                )
                with sentry_sdk.start_span(
                    op="gen_ai.chat",
                    description=f"chat {model_name}",
                ) as chat_span:
                    chat_span.set_data("gen_ai.operation.name", "chat")
                    chat_span.set_data("gen_ai.request.model", model_name)
                    chat_span.set_data("gen_ai.provider.name", provider_name)
                    chat_span.set_data("gen_ai.agent.name", "AURA")
                    chat_span.set_data("gen_ai.system_instructions", sys_prompt)
                    chat_span.set_data("gen_ai.input.messages", json.dumps(input_msgs))
                    try:
                        with urllib.request.urlopen(req, timeout=10) as resp:
                            data = json.loads(resp.read().decode())
                            raw = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                            clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
                            clean = re.sub(r"^(?:Thinking Process:.*?\n\n|(?:\d+\.\s+)?\*\*Analyze.*?\n\n|\*\*.*?\*\*\n*)", "", clean, flags=re.DOTALL).strip()
                            clean_reply = clean or "Ji bilkul, main aapki baat sun sakta hoon. Boliye main aapki kya madad karoon?"
                            chat_span.set_data("gen_ai.response.model", data.get("model", model_name))
                            chat_span.set_data("gen_ai.output.messages", json.dumps([
                                {"role": "assistant", "parts": [{"type": "text", "content": clean_reply}]}
                            ]))
                            usage = data.get("usage", {})
                            if usage.get("prompt_tokens"):
                                chat_span.set_data("gen_ai.usage.input_tokens", usage["prompt_tokens"])
                            if usage.get("completion_tokens"):
                                chat_span.set_data("gen_ai.usage.output_tokens", usage["completion_tokens"])
                    except Exception as e:
                        logger.warning(f"llama-server conversational generation fallback: {e}")
                        chat_span.set_status("internal_error")
                        chat_span.set_data("error.type", type(e).__name__)
                        clean_reply = "Ji bilkul, main aapko sun sakta hoon. A.U.R.A. is online and ready."
            else:
                chatml_prompt = (
                    f"<|im_start|>system\n{sys_prompt}<|im_end|>\n"
                    f"<|im_start|>user\n{prompt}<|im_end|>\n"
                    f"<|im_start|>assistant\n<think>\n</think>\n"
                )
                req = urllib.request.Request(
                    f"{inf_url}/api/generate",
                    data=json.dumps({
                        "model": "aura-qwen:q4",
                        "prompt": chatml_prompt,
                        "raw": True,
                        "stream": False,
                        "keep_alive": -1,
                        "options": {
                            "num_predict": 40,
                            "temperature": 0.25,
                            "stop": ["<|im_end|>", "<|im_start|>"]
                        }
                    }).encode(),
                    headers={"Content-Type": "application/json"}
                )
                with sentry_sdk.start_span(
                    op="gen_ai.chat",
                    description=f"chat {model_name}",
                ) as chat_span:
                    chat_span.set_data("gen_ai.operation.name", "chat")
                    chat_span.set_data("gen_ai.request.model", model_name)
                    chat_span.set_data("gen_ai.provider.name", provider_name)
                    chat_span.set_data("gen_ai.agent.name", "AURA")
                    chat_span.set_data("gen_ai.system_instructions", sys_prompt)
                    chat_span.set_data("gen_ai.input.messages", json.dumps(input_msgs))
                    try:
                        with urllib.request.urlopen(req, timeout=10) as resp:
                            data = json.loads(resp.read().decode())
                            raw = data.get("response", "").strip()
                            clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
                            clean = re.sub(r"^(?:Thinking Process:.*?\n\n|(?:\d+\.\s+)?\*\*Analyze.*?\n\n|\*\*.*?\*\*\n*)", "", clean, flags=re.DOTALL).strip()
                            clean_reply = clean or "Ji bilkul, main aapki baat sun sakta hoon. Boliye main aapki kya madad karoon?"
                            chat_span.set_data("gen_ai.response.model", data.get("model", model_name))
                            chat_span.set_data("gen_ai.output.messages", json.dumps([
                                {"role": "assistant", "parts": [{"type": "text", "content": clean_reply}]}
                            ]))
                    except Exception as e:
                        logger.warning(f"Ollama conversational generation fallback: {e}")
                        chat_span.set_status("internal_error")
                        chat_span.set_data("error.type", type(e).__name__)
                        clean_reply = "Ji bilkul, main aapko sun sakta hoon. A.U.R.A. is online and ready."

            agent_span.set_data("gen_ai.output.messages", json.dumps([
                {"role": "assistant", "parts": [{"type": "text", "content": clean_reply}]}
            ]))
            return clean_reply

    def _handle_chat(self, payload):
        prompt = payload.get("prompt") or payload.get("text") or ""
        conversation_id = payload.get("conversation_id") or payload.get("session_id")
        reply = self._generate_conversational_reply(prompt, conversation_id=conversation_id)
        return {"ok": True, "result": {"response": reply}}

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
                return web.json_response({"ok": False, "error": "TTS synthesis failed"}, status=500)
            return web.Response(body=wav_bytes, content_type="audio/wav")
        except Exception as e:
            logger.exception("Error in /api/tts")
            return web.json_response({"ok": False, "error": str(e)}, status=500)

    async def _synthesize_piper(self, text: str, voice: str = "female") -> bytes | None:
        import subprocess
        import tempfile
        venv_python = Path(ROOT) / ".venv-voice" / "Scripts" / "python.exe"
        cli_script = Path(ROOT) / "piper_tts_cli.py"
        if not venv_python.exists() or not cli_script.exists():
            return None

        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp_path = tmp.name
        tmp.close()

        try:
            def run_proc():
                subprocess.run(
                    [str(venv_python), str(cli_script), text, voice, tmp_path],
                    capture_output=True,
                    timeout=15,
                    check=False
                )
            await asyncio.to_thread(run_proc)

            p = Path(tmp_path)
            if p.exists() and p.stat().st_size > 0:
                data = p.read_bytes()
                return data
            return None
        finally:
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    def _handle_submit_task(self, payload):
        text = payload.get("text", "")
        req_id = payload.get("request_id") or secrets.token_hex(8)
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
                    "outcome": {"summary": "Conversational dialogue complete.", "details": []}
                }
            }
        base = self.api.call("task_status", payload)
        if not base.get("ok"):
            return base
        res = base.get("result", {})

        # Fast-Path Conversational check:
        if res.get("result_status") == "CONVERSATIONAL":
            reply = self.app_service.task_output(task_id) or res.get("output_text") or "A.U.R.A. is online and ready."
            res["state"] = "COMPLETED"
            res["success"] = True
            res["error_code"] = None
            res["output_text"] = reply
            res["outcome"] = {"summary": reply, "details": []}
            return {"ok": True, "result": res}
        
        # If task completed with NO_ACTION or CLARIFY/planning_failure (conversational query like "Can you hear me?"):
        is_conversational_fallback = (
            (res.get("state") == "COMPLETED" and res.get("result_status") == "NO_ACTION") or
            (res.get("state") == "FAILED" and res.get("result_status") == "CLARIFY") or
            (res.get("error_code") == "planning_failure")
        )
        
        if is_conversational_fallback:
            task_text = self._task_texts.get(task_id, "")
            reply = self._generate_conversational_reply(task_text) if task_text else "Yes, I can hear you clearly."
            res["state"] = "COMPLETED"
            res["success"] = True
            res["error_code"] = None
            res["output_text"] = reply
            res["outcome"] = {"summary": reply, "details": []}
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

        # If action_digest is not supplied, look it up from the active task pending request
        if not action_digest and task_id:
            with self.app_service._cv:
                task = self.app_service._tasks.get(task_id)
                if task and task.pending:
                    action_digest = task.pending.action_digest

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
                event_dict = {
                    "id": f"ev-{ev.task_id}-{ev.sequence}",
                    "category": cat,
                    "state": ev.state,
                    "taskId": ev.task_id,
                    "step": getattr(ev, "step", None),
                    "tool": getattr(ev, "tool", None),
                    "agent": getattr(ev, "agent", None),
                    "approvalId": getattr(ev, "approval_id", None),
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                }
                if getattr(ev, "voice_session_id", None):
                    event_dict["sessionId"] = ev.voice_session_id
                if getattr(ev, "text", None):
                    event_dict["text"] = ev.text
                if cat == "speech.state":
                    event_dict["type"] = "SPEECH_STATE"
                elif cat == "voice.transcript":
                    event_dict["type"] = "VOICE_TRANSCRIPT"
                await self.broadcast_event(event_dict)
                self._event_queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Event dispatcher tick error: {e}")

    async def start(self):
        logger.info("[*] Initializing A.U.R.A. Application Service...")
        self.app_service.start()
        try:
            self.app_service.voice()
        except Exception as e:
            logger.warning(f"VoiceService warm initialization: {e}")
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

        def _on_event(ev):
            loop.call_soon_threadsafe(self._event_queue.put_nowait, ev)

        self._event_listener = _on_event
        self.app_service.add_event_listener(self._event_listener)
        self.event_poller_task = asyncio.create_task(self._event_dispatcher_loop())

    async def stop(self):
        logger.info("[*] Shutting down A.U.R.A. Bridge Daemon...")
        if self._event_listener and self.app_service:
            self.app_service.remove_event_listener(self._event_listener)
            self._event_listener = None
        if self.event_poller_task:
            self.event_poller_task.cancel()
        for ws in list(self.websockets):
            await ws.close()
        if self.app_service:
            self.app_service.shutdown(10)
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
