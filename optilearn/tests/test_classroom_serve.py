"""Regression tests for #61: start_admin.bat serves HTTPS on 8443 as well as HTTP on 8000."""
import asyncio
from pathlib import Path

import uvicorn

from app import serve
from app.core.config import settings

ROOT = Path(__file__).resolve().parents[1]


def _fake_certificate(tmp_path, monkeypatch):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    cert.write_text("x")
    key.write_text("x")
    monkeypatch.setattr(settings, "SSL_CERT_PATH", str(cert))
    monkeypatch.setattr(settings, "SSL_KEY_PATH", str(key))
    monkeypatch.setattr("app.main._ensure_ssl_cert", lambda: None)


def test_http_and_https_share_one_loop_and_only_http_runs_startup(tmp_path, monkeypatch):
    _fake_certificate(tmp_path, monkeypatch)
    started = []

    async def fake_serve(self, sockets=None):
        started.append((self.config.port, self.config.lifespan, bool(self.config.ssl_certfile),
                        asyncio.get_running_loop()))
        await asyncio.sleep(0.05)

    monkeypatch.setattr(uvicorn.Server, "serve", fake_serve)
    monkeypatch.setattr(serve, "_stop_on_signal", lambda servers: None)
    asyncio.run(serve.serve_classroom())

    by_port = {port: (lifespan, ssl, loop) for port, lifespan, ssl, loop in started}
    assert set(by_port) == {settings.PORT, settings.HTTPS_PORT}
    assert by_port[settings.PORT][:2] == ("auto", False)
    assert by_port[settings.HTTPS_PORT][:2] == ("off", True)
    assert by_port[settings.PORT][2] is by_port[settings.HTTPS_PORT][2]


def test_https_failing_to_start_leaves_http_running(tmp_path, monkeypatch):
    _fake_certificate(tmp_path, monkeypatch)
    finished = []

    async def fake_serve(self, sockets=None):
        if self.config.port == settings.HTTPS_PORT:
            raise SystemExit(1)  # what uvicorn does when the port is taken
        await asyncio.sleep(0.05)
        finished.append(self.config.port)

    monkeypatch.setattr(uvicorn.Server, "serve", fake_serve)
    monkeypatch.setattr(serve, "_stop_on_signal", lambda servers: None)
    asyncio.run(serve.serve_classroom())
    assert finished == [settings.PORT]


def test_one_signal_stops_both_listeners(monkeypatch):
    handlers = {}
    monkeypatch.setattr(serve.signal, "signal", lambda sig, handler: handlers.__setitem__(sig, handler))
    servers = [serve._Listener(uvicorn.Config("app.main:app")) for _ in range(2)]
    serve._stop_on_signal(servers)
    handler = next(iter(handlers.values()))
    handler(serve.signal.SIGINT, None)
    assert all(s.should_exit for s in servers)


def test_start_admin_bat_opens_8443_and_starts_both_listeners():
    bat = (ROOT / "start_admin.bat").read_text(encoding="utf-8")
    assert 'name="OptiLearn HTTPS 8443" dir=in action=allow protocol=TCP localport=8443' in bat
    assert "python.exe -m app.serve" in bat
    assert "uvicorn app.main:app" not in bat
