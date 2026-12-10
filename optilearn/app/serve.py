"""
app/serve.py — run the classroom server: HTTP on PORT and HTTPS on HTTPS_PORT.

    python -m app.serve

Phones only let a page use the microphone on a secure (https) address, so student
microphone features need the HTTPS listener. It uses the self-signed certificate the
app makes for the laptop's LAN addresses.

Both listeners run in this one process and event loop, serving the same app object, so
a live class or live quiz has one shared state whichever address a student opened.
Only the HTTP listener runs the app's startup and shutdown (database, captive portal,
model warm-up); HTTPS just serves requests, as in desktop.py.
"""
from __future__ import annotations

import asyncio
import contextlib
import signal
from collections.abc import Generator
from pathlib import Path

import uvicorn
from loguru import logger
from uvicorn.server import HANDLED_SIGNALS

from app.core.config import settings


class _Listener(uvicorn.Server):
    """A uvicorn server that leaves signal handling to serve_classroom().

    Each uvicorn server replaces the process's Ctrl+C handler with its own, so with two
    servers only the last one would stop. serve_classroom() installs one handler that
    stops both.
    """

    @contextlib.contextmanager
    def capture_signals(self) -> Generator[None, None, None]:
        yield


def _stop_on_signal(servers: list[uvicorn.Server]) -> None:
    def stop(sig: int, _frame) -> None:
        for server in servers:
            if server.should_exit and sig == signal.SIGINT:
                server.force_exit = True  # second Ctrl+C: do not wait for open connections
            server.should_exit = True

    for sig in HANDLED_SIGNALS:
        signal.signal(sig, stop)


async def _serve_https(server: uvicorn.Server) -> None:
    """Serve HTTPS; if it cannot start (port in use), keep HTTP running without it."""
    try:
        await server.serve()
    except (SystemExit, OSError) as exc:  # uvicorn exits when it cannot bind the port
        logger.warning("HTTPS on port {} could not start ({!r}); students can still use HTTP.",
                       settings.HTTPS_PORT, exc)


async def serve_classroom() -> None:
    from app.main import _ensure_ssl_cert

    http = _Listener(uvicorn.Config("app.main:app", host=settings.HOST, port=settings.PORT))
    servers: list[uvicorn.Server] = [http]

    # The certificate is normally made during startup; make it first so HTTPS can start.
    _ensure_ssl_cert()
    cert, key = Path(settings.SSL_CERT_PATH), Path(settings.SSL_KEY_PATH)
    https = None
    if cert.exists() and key.exists():
        https = _Listener(uvicorn.Config(
            "app.main:app",
            host=settings.HOST,
            port=settings.HTTPS_PORT,
            ssl_certfile=str(cert),
            ssl_keyfile=str(key),
            lifespan="off",
        ))
        servers.append(https)
    else:
        logger.warning("No SSL certificate at {}; starting without HTTPS.", cert)

    _stop_on_signal(servers)
    tasks = [asyncio.create_task(http.serve(), name="http")]
    if https is not None:
        tasks.append(asyncio.create_task(_serve_https(https), name="https"))

    # When HTTP stops (Ctrl+C or a startup error) stop HTTPS too.
    await tasks[0]
    for server in servers:
        server.should_exit = True
    await asyncio.gather(*tasks[1:], return_exceptions=True)


def main() -> None:
    # Same event loop type uvicorn would choose on its own (uvloop where installed).
    loop_factory = uvicorn.Config("app.main:app").get_loop_factory()
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        runner.run(serve_classroom())


if __name__ == "__main__":
    main()
