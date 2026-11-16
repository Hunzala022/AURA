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

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core.application import ApplicationService, TaskState
from core.application_api import ApplicationAPI, _value
from core.approval import ApprovalDecision, ApprovalResponse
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
        self.app_service = ApplicationService()
        self.api = None
        self.websockets = set()
        self.auth_token = os.environ.get("AURA_AUTH_TOKEN") or secrets.token_hex(16)
        self.web_app = web.Application(middlewares=[self.cors_and_security_middleware])
        self.event_poller_task = None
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
                sid = self.app_service.start_voice()
                return web.json_response({"ok": True, "result": {"session_id": sid, "state": "LISTENING"}})
            except Exception as e:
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
                return web.json_response({"ok": False, "error": {"code": "voice_cancel_failed", "message": str(e)}}, status=500)

        # Standard ApplicationAPI Call
        try:
            result = self.api.call(method, payload)
            return web.json_response(result)
        except Exception as e:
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

    def _generate_conversational_reply(self, prompt: str) -> str:
        sys_prompt = (
            "You are AURA (Air-gapped Unified Responsive Agent), a powerful local AI assistant and desktop coordinator. "
            "Your brain, model weights, and reasoning run 100% locally and privately on the user's workstation with zero cloud leaks. "
            "You have sub-agents and deterministic tools to control the OS, automate browsers (including opening WhatsApp Web, YouTube, websites), manage files, and execute desktop actions. "
            "Never say you cannot open the browser or WhatsApp due to being air-gapped; your brain is private, but your sub-agents can automate browser and OS tasks freely. "
            "Respond naturally, warmly, and concisely in 1 to 2 spoken sentences without markdown asterisks or bullet points. "
            "If the user speaks English, respond in clear natural English. "
            "If the user speaks Roman Urdu, Hindi, or Urdu, respond EXCLUSIVELY in authentic Roman Urdu using Latin English alphabet letters (e.g. 'Ji bilkul, main aapki poori madad karoonga'). NEVER output Devanagari Hindi or Arabic Urdu script."
        )
        # Prefill closed think tags with raw: True to completely eliminate 8s reasoning delays
        chatml_prompt = (
            f"<|im_start|>system\n{sys_prompt}<|im_end|>\n"
            f"<|im_start|>user\n{prompt}<|im_end|>\n"
            f"<|im_start|>assistant\n<think>\n</think>\n"
        )
        inf_url = os.environ.get("AURA_INFERENCE_URL", "http://127.0.0.1:8080").rstrip("/")
        if ":8080" in inf_url or "/v1" in inf_url:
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
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode())
                    raw = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
                    clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
                    clean = re.sub(r"^(?:Thinking Process:.*?\n\n|(?:\d+\.\s+)?\*\*Analyze.*?\n\n|\*\*.*?\*\*\n*)", "", clean, flags=re.DOTALL).strip()
                    return clean or "Ji bilkul, main aapki baat sun sakta hoon. Boliye main aapki kya madad karoon?"
            except Exception as e:
                logger.warning(f"llama-server conversational generation fallback: {e}")
                return "Ji bilkul, main aapko sun sakta hoon. A.U.R.A. is online and ready."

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
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                raw = data.get("response", "").strip()
                clean = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
                clean = re.sub(r"^(?:Thinking Process:.*?\n\n|(?:\d+\.\s+)?\*\*Analyze.*?\n\n|\*\*.*?\*\*\n*)", "", clean, flags=re.DOTALL).strip()
                return clean or "Ji bilkul, main aapki baat sun sakta hoon. Boliye main aapki kya madad karoon?"
        except Exception as e:
            logger.warning(f"Ollama conversational generation fallback: {e}")
            return "Ji bilkul, main aapko sun sakta hoon. A.U.R.A. is online and ready."

    def _handle_chat(self, payload):
        prompt = payload.get("prompt") or payload.get("text") or ""
        reply = self._generate_conversational_reply(prompt)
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

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name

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

            # Bind typed task submission to Voice Service status presentation channel
            try:
                voice_session_id = self.app_service.voice().present_task(status.task_id, text)
                res['voice_session_id'] = voice_session_id
            except Exception as e:
                logger.debug(f"Voice presentation skipped for task {status.task_id}: {e}")
                res['voice_session_id'] = None
            asyncio.create_task(self.broadcast_event({
                "id": f"ev-{secrets.token_hex(4)}",
                "category": "task.state",
                "state": "QUEUED",
                "taskId": status.task_id,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            }))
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
            res["outcome"] = {"summary": reply, "details": []}
            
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

    async def _event_monitor_loop(self):
        """Continuously polls task events and streams changes to WebSocket clients."""
        while True:
            try:
                await asyncio.sleep(0.3)
                if not self.websockets or not self.app_service:
                    continue

                with self.app_service._cv:
                    tasks_snapshot = list(self.app_service._tasks.items())

                for task_id, task in tasks_snapshot:
                    last_seq = self.last_seen_sequences.get(task_id, 0)
                    if task.sequence > last_seq:
                        try:
                            batch = self.app_service.events(task_id, after_sequence=last_seq)
                            for ev in batch.events:
                                await self.broadcast_event({
                                    "id": f"ev-{task_id}-{ev.sequence}",
                                    "category": "task.state",
                                    "state": ev.state,
                                    "taskId": task_id,
                                    "step": ev.step,
                                    "tool": ev.tool,
                                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                                })
                            self.last_seen_sequences[task_id] = batch.cursor
                        except Exception:
                            pass

                # Voice Service Session & Transcript Event Monitoring
                try:
                    voice_svc = getattr(self.app_service, '_voice', None)
                    if voice_svc and not voice_svc.closed:
                        with voice_svc.lock:
                            sessions_snapshot = list(voice_svc.sessions.items())
                        for sid, sess in sessions_snapshot:
                            last_vseq = self.last_seen_sequences.get(f"voice-{sid}", 0)
                            if sess.sequence > last_vseq:
                                try:
                                    v_events = voice_svc.events(sid, after_sequence=last_vseq)
                                    for ev in v_events.get('events', ()):
                                        await self.broadcast_event({
                                            "id": f"ev-voice-{sid}-{ev.sequence}",
                                            "category": "speech.state",
                                            "type": "SPEECH_STATE",
                                            "state": ev.state,
                                            "sessionId": sid,
                                            "taskId": sess.task_id,
                                            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                                        })
                                        if sess.raw or sess.visible:
                                            await self.broadcast_event({
                                                "id": f"ev-trans-{sid}-{ev.sequence}",
                                                "category": "voice.transcript",
                                                "type": "VOICE_TRANSCRIPT",
                                                "text": sess.visible or sess.raw,
                                                "sessionId": sid,
                                                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                                            })
                                    self.last_seen_sequences[f"voice-{sid}"] = v_events.get('cursor', sess.sequence)
                                except Exception:
                                    pass
                except Exception:
                    pass
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Event monitor tick: {e}")

    async def start(self):
        logger.info("[*] Initializing A.U.R.A. Application Service...")
        self.app_service.start()
        self.api = ApplicationAPI(self.app_service)
        logger.info(f"[+] Application Service READY: {self.app_service.health()}")

        runner = web.AppRunner(self.web_app)
        await runner.setup()
        site = web.TCPSite(runner, HOST, PORT)
        await site.start()
        logger.info(f"[+] A.U.R.A. Bridge Daemon running on http://{HOST}:{PORT}")
        logger.info(f"[+] WebSocket Event Stream ready at ws://{HOST}:{PORT}/events")
        logger.info(f"[+] Air-gapped local loopback active. Token: {self.auth_token[:8]}...")

        self.event_poller_task = asyncio.create_task(self._event_monitor_loop())

    async def stop(self):
        logger.info("[*] Shutting down A.U.R.A. Bridge Daemon...")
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
