# AURA Chrome Bridge (MV3 Extension + Native Messaging Host)

Let AURA operate the user's **already-open, logged-in Chrome** directly — no
second automation browser, no login-wall dead-ends on the isolated profile.

## Architecture

```
AURA daemon                                    Chrome
┌──────────────┐  localhost HTTP  ┌────────────────────┐
│ browser_agent│─ POST /command ─▶│ Python native host │── native msg ──▶ extension SW ──▶ page
│ chrome_bridge_client.py         │ (spawned by Chrome)│◀─ replies ───── service_worker.js
└──────────────┘  127.0.0.1:8766  └────────────────────┘
```

* The **extension** (`service_worker.js`) is a dumb executor: it only answers
  explicit commands (list tabs, activate/navigate tab, extract a bounded
  interactive-element map, click, fill text with human-like typing, scroll,
  login-wall hint, active badge). No reasoning, no cookie/password APIs.
* The **native host** (`host/aura_host_main.py`) is spawned by Chrome when the
  extension opens its port; it bridges native-messaging framing (stdio) to a
  **token-gated loopback HTTP** endpoint (`127.0.0.1:8766`) that the daemon
  drives. Keep-alive via the open port keeps the service worker alive.
* The **daemon client** (`backend/core/chrome_bridge_client.py`) is what
  `browser_agent` uses; all action requests still pass AURA's normal policy
  gates (approvals, sanitization) before invocation.

## Files

| File | Purpose |
|---|---|
| `manifest.json` | MV3 manifest; fixed extension ID via `key` |
| `service_worker.js` | Bridge executor (tabs, DOM map, click/fill/scroll, login hint) |
| `host/aura_host_main.py` | Native host + loopback HTTP server (native framing) |
| `host/com.aura.chrome_bridge.json` | Native host manifest (`allowed_origins` = fixed ext ID) |
| `host/run_aura_host.bat` | Launcher (system Python 3.11) |
| `backend/core/chrome_bridge_client.py` | Daemon-side client + typed wrappers |
| `../scripts/install_chrome_bridge.ps1` | Registers the native host in the user registry |

## Install (one time)

1. `pwsh -ExecutionPolicy Bypass -File scripts\install_chrome_bridge.ps1`
   (registers `HKCU:\Software\Google\Chrome\NativeMessagingHosts\com.aura.chrome_bridge`)
2. `chrome://extensions` → enable **Developer mode** → **Load unpacked** →
   select the `extensions\aura-chrome-bridge` folder.
3. Verify the host is up while Chrome runs:
   `Invoke-RestMethod http://127.0.0.1:8766/health`
   (requires `AURA_BRIDGE_TOKEN` when configured — default `aura-local-dev`)

## Security notes

* Native host manifest `allowed_origins` pins exactly one origin:
  `chrome-extension://dfjmggagaphfohhclcdlenlcjfgnobla/`.
* The loopback server binds to 127.0.0.1 and requires `X-Aura-Token` for
  `/command`; the token comes from `AURA_BRIDGE_TOKEN` (default for local dev).
* Page DOM returned to the daemon is untrusted data → `sanitize_content()`.
* No cookie/password APIs exist anywhere in the extension.

## Development

`python -m pytest tests/test_chrome_bridge.py` exercises the client protocol
against a mocked host and the host's native-messaging framing round-trip
without needing Chrome.
