"""Regression test for #50: desktop.py must serve HTTP and HTTPS from one event loop.

Module-level asyncio primitives (model_scheduler semaphores, ASR/tutor locks) bind to
the first loop that waits on them, so two uvicorn servers on two loops break each other.
"""
import asyncio
import importlib
import subprocess
import threading

import uvicorn


def test_http_and_https_servers_share_one_event_loop(tmp_path, monkeypatch):
    desktop = importlib.import_module("desktop")
    from app.core.config import settings

    cert = tmp_path / "cert.pem"
    key = tmp_path / "key.pem"
    cert.write_text("x")
    key.write_text("x")
    monkeypatch.setattr(settings, "SSL_CERT_PATH", str(cert))
    monkeypatch.setattr(settings, "SSL_KEY_PATH", str(key))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)  # no netsh firewall calls

    loops = []
    http_started = threading.Event()

    async def fake_serve(self, sockets=None):
        loops.append((self.config.port, asyncio.get_running_loop()))
        if self.config.port == settings.PORT:
            http_started.set()
        await asyncio.sleep(0.5)

    monkeypatch.setattr(uvicorn.Server, "serve", fake_serve)

    http = threading.Thread(target=desktop.start_server, daemon=True)
    http.start()
    assert http_started.wait(10), "HTTP server never started"
    https = threading.Thread(target=desktop.start_https_server, daemon=True)
    https.start()
    https.join(10)
    http.join(10)

    ports = [p for p, _ in loops]
    assert settings.PORT in ports and settings.HTTPS_PORT in ports, ports
    assert len({id(loop) for _, loop in loops}) == 1, "HTTP and HTTPS ran on different event loops"
