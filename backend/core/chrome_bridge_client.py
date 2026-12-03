"""AURA Chrome Bridge — daemon-side client for the loopback native host.

The host (spawned by Chrome when the AURA bridge extension connects) exposes a
token-gated loopback HTTP endpoint. This client lets AURA operate the user's
already-open, logged-in Chrome through that host -> extension -> page path.

Everything here is read-mostly + explicit actions; the caller (browser agent /
tools) still applies AURA's normal policy gates before invoking actions.
"""
from __future__ import annotations

import json
import urllib.request
import urllib.error

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766

_TIMEOUT_HEALTH = 0.6
_TIMEOUT_COMMAND = 30.0


class ChromeBridgeError(RuntimeError):
    pass


class ChromeBridgeUnavailable(ChromeBridgeError):
    pass


class ChromeBridgeClient:
    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, token: str | None = None):
        self.host = host
        self.port = port
        self.base = f"http://{host}:{port}"
        self.token = token

    # ---------------------------------------------------------------- transport
    def health(self, timeout: float = _TIMEOUT_HEALTH) -> dict:
        return self._request("GET", "/health", timeout=timeout, unauthed=True)

    def available(self, timeout: float = _TIMEOUT_HEALTH) -> bool:
        try:
            data = self.health(timeout=timeout)
            return bool(data.get("ok") and data.get("connected"))
        except Exception:  # noqa: BLE001
            return False

    def command(self, action: str, params: dict | None = None, timeout: float = _TIMEOUT_COMMAND) -> dict:
        body = {"action": action, "params": params or {}, "timeout": timeout}
        resp = self._request("POST", "/command", body=body, timeout=timeout)
        return resp.get("data") if isinstance(resp, dict) else resp

    def _request(self, method: str, path: str, *, body=None, timeout: float, unauthed: bool = False):
        data = None
        headers = {"X-Aura-Token": self.token} if (self.token and not unauthed) else {}
        if method == "POST":
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            payload = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(payload)
            except Exception:  # noqa: BLE001
                raise ChromeBridgeError(f"bridge HTTP {exc.code}: {payload[:300]}") from None
            if exc.code == 401:
                raise ChromeBridgeError("bridge rejected token") from None
            raise ChromeBridgeError(str(parsed.get("error") or f"bridge HTTP {exc.code}")) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise ChromeBridgeUnavailable(f"chrome bridge not reachable at {self.base}: {exc}") from None

    # ---------------------------------------------------------------- typed actions
    def get_tabs(self, timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("getTabs", timeout=timeout)

    def get_active_tab(self, timeout: float = _TIMEOUT_COMMAND) -> dict | None:
        return self.command("getActiveTab", timeout=timeout)

    def activate_tab(self, tab_id: int, timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("activateTab", {"tabId": int(tab_id)}, timeout=timeout)

    def navigate(self, tab_id: int, url: str, timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("navigate", {"tabId": int(tab_id), "url": url}, timeout=timeout)

    def query_interactive_elements(self, tab_id: int, timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("queryInteractiveElements", {"tabId": int(tab_id)}, timeout=timeout)

    def click_element(self, tab_id: int, element_id: str | None = None,
                      selector: str | None = None, timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("clickElement", {"tabId": int(tab_id), "elementId": element_id, "selector": selector}, timeout=timeout)

    def fill_text(self, tab_id: int, text: str, element_id: str | None = None,
                  selector: str | None = None, typing_delay_ms: int = 25,
                  timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("fillText", {
            "tabId": int(tab_id), "elementId": element_id, "selector": selector,
            "text": text, "typingDelayMs": typing_delay_ms,
        }, timeout=timeout)

    def scroll(self, tab_id: int, x: int = 0, y: int = 0, element_id: str | None = None,
               timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("scroll", {"tabId": int(tab_id), "x": x, "y": y, "elementId": element_id}, timeout=timeout)

    def get_login_wall_hint(self, tab_id: int, timeout: float = _TIMEOUT_COMMAND) -> dict:
        return self.command("getLoginWallHint", {"tabId": int(tab_id)}, timeout=timeout)

    def set_active(self, active: bool, timeout: float = 5.0) -> dict:
        return self.command("setActive", {"active": active}, timeout=timeout)
