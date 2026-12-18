"""tools/remote_transfer/js_osdf.py's browser login when the issuer forgets the registered
client (HTTP 401 invalid_client, seen 2026-12-18): a renewal says to log in again and drops
the client, and a login registers a new client and goes on, instead of reusing the dead one."""

import importlib.util
import io
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def js(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        "js_osdf_under_test", ROOT / "tools" / "remote_transfer" / "js_osdf.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "WEB_DIR", str(tmp_path))
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    return mod


class FakeIssuer:
    """Knows only the clients it registered itself; 'dead' was registered before a reset."""
    UNKNOWN = (401, {}, b'{"error":"invalid_client","error_description":"Unknown client"}')

    def __init__(self):
        self.clients, self.calls = set(), []

    def __call__(self, url, form=None, json_body=None, **kw):
        self.calls.append(url.rsplit("/", 1)[-1])
        if url.endswith("/register"):
            cid = f"new{len(self.clients)}"
            self.clients.add(cid)
            return 201, {}, json.dumps({"client_id": cid, "client_secret": "s"}).encode()
        if form.get("client_id") not in self.clients:
            return self.UNKNOWN
        if url.endswith("/device"):
            return 200, {}, json.dumps({"device_code": "d", "user_code": "u",
                                        "verification_uri": "https://issuer/device",
                                        "interval": 0, "expires_in": 60}).encode()
        if url.endswith("/token"):
            return 200, {}, json.dumps({"access_token": "tok", "expires_in": 3600,
                                        "refresh_token": "r2"}).encode()
        raise AssertionError(url)


def _login_file(js, tmp_path):
    state = {"issuer": "https://issuer", "scope_path": "/",
             "token_endpoint": "https://issuer/token",
             "device_authorization_endpoint": "https://issuer/device",
             "registration_endpoint": "https://issuer/register",
             "revocation_endpoint": "https://issuer/revoke",
             "client_id": "dead", "client_secret": "x", "refresh_token": "r1",
             "access_token": "old", "expires_at": 0}
    w = js.WebLogin("/fno4hic")
    w.state = state
    w._save()
    return js.WebLogin("/fno4hic")


def test_renewal_with_a_forgotten_client_asks_for_a_login(js, tmp_path, monkeypatch):
    issuer = FakeIssuer()
    monkeypatch.setattr(js, "_http", issuer)
    w = _login_file(js, tmp_path)
    assert w.refresh() is False
    assert "invalid_client" in w.last_error and "log in again" in w.last_error
    saved = json.loads(w.file.read_text())
    assert "client_id" not in saved and "client_secret" not in saved   # dropped, on disk too


def test_login_registers_a_new_client(js, tmp_path, monkeypatch):
    issuer = FakeIssuer()
    monkeypatch.setattr(js, "_http", issuer)
    w = _login_file(js, tmp_path)
    assert w.login(out=io.StringIO()) == "tok"
    saved = json.loads(w.file.read_text())
    assert saved["client_id"] == "new0" and saved["access_token"] == "tok"
    assert saved["refresh_token"] == "r2"
    assert issuer.calls[:3] == ["device", "register", "device"]       # one retry, then on


def test_token_interactive_goes_from_the_dead_client_to_a_new_login(js, tmp_path, monkeypatch):
    issuer = FakeIssuer()
    monkeypatch.setattr(js, "_http", issuer)
    w = _login_file(js, tmp_path)
    monkeypatch.setattr(js.sys, "stderr", io.StringIO())
    assert w.token(interactive=True) == "tok"
    assert json.loads(w.file.read_text())["client_id"] == "new0"
