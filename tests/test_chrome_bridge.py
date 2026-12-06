"""Phase 2: AURA Chrome Bridge — client protocol + host framing unit tests.

Uses a mocked loopback host (http.server in a thread) so no Chrome/extensions
are needed; verifies health, token gating, command success/error paths, and
native-messaging framing round-trip of the host module.
"""
import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / 'backend'
HOST_DIR = ROOT / 'extensions' / 'aura-chrome-bridge' / 'host'
for p in (BACKEND, HOST_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


TOKEN = 'test-token'


class _FakeBridgeServer:
    """Scripted /health + /command responses with token check."""

    def __init__(self, *, ok_data=None, error=None, http_code=200, token=TOKEN):
        self.closed = False
        self.ok_data = ok_data or {'count': 2, 'tabs': []}
        self.error = error
        self.http_code = http_code
        self.token = token

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):  # noqa: N802
                if self.path.startswith('/health'):
                    self._json(200, {'ok': True, 'connected': True, 'pid': 1})
                else:
                    self._json(404, {'ok': False, 'error': 'not found'})

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get('Content-Length', '0'))
                body = json.loads(self.rfile.read(length))
                self.server.requests.append(body)
                if self.headers.get('X-Aura-Token') != self.server.token:
                    self._json(401, {'ok': False, 'error': 'invalid bridge token'})
                    return
                if self.server.error:
                    self._json(self.server.http_code, {'ok': False, 'error': self.server.error})
                    return
                self._json(200, {'ok': True, 'data': self.server.ok_data})

            def _json(self, code, obj):
                payload = json.dumps(obj).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        srv.token = token
        srv.ok_data = ok_data
        srv.error = error
        srv.http_code = http_code
        srv.requests = []
        self.requests = srv.requests
        self.server = srv
        self.port = srv.server_address[1]
        self.thread = threading.Thread(target=srv.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()


@pytest.fixture()
def client():
    from core.chrome_bridge_client import ChromeBridgeClient
    return ChromeBridgeClient(host='127.0.0.1', port=0, token=TOKEN)


def test_bridge_health_and_available(fake_host):
    from core.chrome_bridge_client import ChromeBridgeClient
    c = ChromeBridgeClient(host='127.0.0.1', port=fake_host.port, token=TOKEN)
    assert c.health()['ok'] is True
    assert c.available() is True


def test_bridge_unavailable_when_no_server():
    from core.chrome_bridge_client import ChromeBridgeClient, ChromeBridgeUnavailable
    c = ChromeBridgeClient(host='127.0.0.1', port=1, token=TOKEN)
    assert c.available() is False
    with pytest.raises(ChromeBridgeUnavailable):
        c.command('getTabs')


def test_bridge_command_success_and_token_gate(fake_host):
    from core.chrome_bridge_client import ChromeBridgeClient, ChromeBridgeError
    ok = ChromeBridgeClient(host='127.0.0.1', port=fake_host.port, token=TOKEN)
    data = ok.get_tabs()
    assert data == {'count': 2, 'tabs': []}
    assert fake_host.requests[-1]['action'] == 'getTabs'

    # wrong token -> 401 -> ChromeBridgeError
    bad = ChromeBridgeClient(host='127.0.0.1', port=fake_host.port, token='wrong')
    with pytest.raises(ChromeBridgeError):
        bad.command('navigate')


def test_bridge_command_http_error_surface(fake_err_host):
    from core.chrome_bridge_client import ChromeBridgeClient, ChromeBridgeError
    c = ChromeBridgeClient(host='127.0.0.1', port=fake_err_host.port, token=TOKEN)
    with pytest.raises(ChromeBridgeError, match='boom'):
        c.command('clickElement')


# ---------------------------------------------------------------- host framing
def test_host_native_framing_roundtrip():
    from aura_host_main import _encode, _read
    payload = {'seq': 7, 'action': 'ping', 'params': {}}
    stream = io.BytesIO(_encode(payload))
    assert _read(stream) == payload
    # EOF
    assert _read(io.BytesIO(b'')) is None
    # truncated body
    stream2 = io.BytesIO(_encode(payload)[:6])
    assert _read(stream2) is None


# ------------------------------------------------- application RPC status
def test_chrome_bridge_status_rpc_graceful_offline(monkeypatch):
    """chrome_bridge_status RPC must never crash when the host is absent."""
    from core.application import ApplicationService
    from core.application_api import ApplicationAPI
    from core.chrome_bridge_client import ChromeBridgeUnavailable

    class NoBridge:
        base = 'http://127.0.0.1:8766'

        def __init__(self, token=None, **kwargs):
            self.token = token

        def health(self):
            raise ChromeBridgeUnavailable('not running')

        def get_tabs(self, timeout=5):
            raise AssertionError('must not be called when disconnected')

    monkeypatch.setattr('core.chrome_bridge_client.ChromeBridgeClient', NoBridge)
    svc = ApplicationService()
    api = ApplicationAPI(svc)
    res = api.call('chrome_bridge_status', {})
    assert res['ok'] is True
    r = res['result']
    assert r['available'] is False and r['connected'] is False
    assert r['tabs'] is None
    assert 'bridge not installed' in r['error']
    svc.shutdown(5)


def test_chrome_bridge_status_rpc_connected_tabs(monkeypatch):
    """When the host is up, the RPC surfaces connected + a bounded tab view."""
    from core.application import ApplicationService
    from core.application_api import ApplicationAPI

    class BridgeUp:
        base = 'http://127.0.0.1:8766'

        def __init__(self, token=None, **kwargs):
            self.token = token

        def health(self):
            return {'ok': True, 'connected': True, 'pid': 1234}

        def get_tabs(self, timeout=5):
            return {'count': 1, 'tabs': [{'url': 'https://web.whatsapp.com/'}]}

    monkeypatch.setattr('core.chrome_bridge_client.ChromeBridgeClient', BridgeUp)
    svc = ApplicationService()
    api = ApplicationAPI(svc)
    res = api.call('chrome_bridge_status', {})
    assert res['ok'] is True
    r = res['result']
    assert r['available'] is True and r['connected'] is True
    assert r['host_pid'] == 1234
    assert r['tabs'] == {'count': 1, 'tabs': [{'url': 'https://web.whatsapp.com/'}]}
    svc.shutdown(5)


@pytest.fixture()
def fake_host():
    srv = _FakeBridgeServer(ok_data={'count': 2, 'tabs': []})
    yield srv
    srv.stop()


@pytest.fixture()
def fake_err_host():
    srv = _FakeBridgeServer(error='boom', http_code=500)
    yield srv
    srv.stop()
