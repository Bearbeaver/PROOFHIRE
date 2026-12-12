"""Run the web app and private scoring engine in one Render web service.

Render's free plan doesn't include private services. The engine binds to loopback
on port 5001 while the public web app binds to Render's injected PORT.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request


ENGINE_PORT = 5001
ENGINE_URL = f"http://127.0.0.1:{ENGINE_PORT}/health"
children: list[subprocess.Popen] = []
stopping = False


def _stop(_signum, _frame):
    global stopping
    stopping = True


def _terminate_children():
    for child in children:
        if child.poll() is None:
            child.terminate()
    for child in children:
        if child.poll() is None:
            try:
                child.wait(timeout=35)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def _start(command: list[str]):
    child = subprocess.Popen(command)
    children.append(child)
    return child


def main() -> int:
    global stopping
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    env = os.environ.copy()
    env["ENGINE_URL"] = f"http://127.0.0.1:{ENGINE_PORT}"

    engine = _start([
        sys.executable, "-m", "gunicorn", "--workers", "1", "--threads", "4",
        "--timeout", "60", "--graceful-timeout", "30", "--access-logfile", "-",
        "--error-logfile", "-", "--bind", f"127.0.0.1:{ENGINE_PORT}",
        "engine.server:create_app()",
    ])

    try:
        deadline = time.monotonic() + 90
        while not stopping and engine.poll() is None and time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(ENGINE_URL, timeout=2):
                    break
            except (OSError, urllib.error.URLError):
                time.sleep(0.5)
        else:
            if not stopping:
                print("ProofScore engine failed to become healthy", file=sys.stderr, flush=True)
                return engine.poll() or 1
            return 0

        web = _start([
            sys.executable, "-m", "gunicorn", "--workers", "1", "--threads", "8",
            "--timeout", "60", "--graceful-timeout", "30", "--access-logfile", "-",
            "--error-logfile", "-", "--bind", f"0.0.0.0:{os.environ.get('PORT', '5000')}",
            "backend.app:create_app()",
        ])
        while not stopping:
            if engine.poll() is not None:
                print("ProofScore engine exited; stopping web service", file=sys.stderr, flush=True)
                return engine.returncode or 1
            if web.poll() is not None:
                print("ProofHire web service exited", file=sys.stderr, flush=True)
                return web.returncode or 1
            time.sleep(0.5)
        return 0
    finally:
        _terminate_children()


if __name__ == "__main__":
    raise SystemExit(main())

