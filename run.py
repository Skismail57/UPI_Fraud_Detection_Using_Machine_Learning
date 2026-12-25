#!/usr/bin/env python3
"""UPI Fraud Detection Platform - one-command local launcher.

Starts the FastAPI scoring backend and the Next.js analyst console together
and prints both URLs. Everything runs locally; no Docker required.

    python run.py                     # backend + web console
    python run.py --backend-only      # only the scoring API
    python run.py --web-only          # only the web console
    python run.py --install           # install backend + web dependencies first
    python run.py --backend-port 8000 --web-port 3000
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
WEB_DIR = ROOT / "web"


def _project_python() -> Path:
    """Prefer the project virtualenv's interpreter when it exists."""
    candidates = [
        ROOT / ".venv" / "Scripts" / "python.exe",  # Windows
        ROOT / ".venv" / "bin" / "python",  # Unix / macOS
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return Path(sys.executable)


PYTHON = str(_project_python())

_COLOURS = {"api": "\033[36m", "web": "\033[35m", "run": "\033[32m"}
_RESET = "\033[0m"


def _enable_ansi() -> bool:
    """Return True when ANSI colours can be used on this terminal."""
    if os.name != "nt":
        return sys.stdout.isatty()
    try:  # enable virtual-terminal processing on Windows consoles
        import ctypes

        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        return True
    except Exception:  # noqa: BLE001 - colours are cosmetic only
        return False


ANSI = _enable_ansi()


def log(message: str, tag: str = "run") -> None:
    """Print a prefixed launcher message."""
    if ANSI:
        print(f"{_COLOURS[tag]}[{tag}]{_RESET} {message}", flush=True)
    else:
        print(f"[{tag}] {message}", flush=True)


def _pump(stream, tag: str) -> None:
    """Forward a child process' output line by line with a prefix."""
    colour = _COLOURS[tag] if ANSI else ""
    reset = _RESET if ANSI else ""
    for raw in iter(stream.readline, b""):
        line = raw.decode("utf-8", "replace").rstrip()
        if line:
            print(f"{colour}[{tag}]{reset} {line}", flush=True)
    stream.close()


def _spawn(argv, cwd: Path, env: dict, tag: str) -> subprocess.Popen:
    """Start a child process and stream its output in a background thread."""
    proc = subprocess.Popen(
        argv,
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        shell=isinstance(argv, str),
    )
    threading.Thread(target=_pump, args=(proc.stdout, tag), daemon=True).start()
    return proc


def _terminate(proc: subprocess.Popen | None) -> None:
    """Stop a child process and, on Windows, its whole tree."""
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def wait_for_api(port: int, timeout_s: int = 60) -> bool:
    """Poll the backend health endpoint until it answers or times out."""
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return True
        except Exception:  # noqa: BLE001 - not ready yet
            time.sleep(1.0)
    return False


def warm_console(port: int, timeout_s: int = 180) -> None:
    """Best-effort: trigger the first Next.js compile so the console opens fast.

    Next.js builds routes on first request; on a cold cache that compile can
    take tens of seconds, which makes the browser tab look like it aborted.
    One background request here removes that wait for the user.
    """
    url = f"http://localhost:{port}/"
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                if response.status == 200:
                    log("web console warm (first compile complete)", "run")
                    return
        except Exception:  # noqa: BLE001 - warm-up is purely an optimisation
            time.sleep(1.5)


def install_dependencies() -> bool:
    """Install backend (pip) and web (npm) dependencies."""
    log("installing backend requirements ...")
    if subprocess.run(
        [PYTHON, "-m", "pip", "install", "-r", "requirements.txt"],
        cwd=str(BACKEND_DIR),
    ).returncode != 0:
        log("backend dependency install failed", "api")
        return False
    log("installing web dependencies (npm install) ...")
    if subprocess.run("npm install", cwd=str(WEB_DIR), shell=True).returncode != 0:
        log("web dependency install failed (is Node.js installed?)", "web")
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="UPI Fraud Detection Platform launcher")
    parser.add_argument("--backend-only", action="store_true", help="start only the API")
    parser.add_argument("--web-only", action="store_true", help="start only the web console")
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--web-port", type=int, default=3000)
    parser.add_argument("--install", action="store_true", help="install dependencies first")
    args = parser.parse_args()

    start_backend = not args.web_only
    start_web = not args.backend_only

    if args.install and not install_dependencies():
        return 1

    if start_web and not (WEB_DIR / "node_modules").is_dir():
        log("web/node_modules is missing - run 'python run.py --install' first", "web")
        return 1

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    api_base = f"http://127.0.0.1:{args.backend_port}"

    print()
    log("UPI Fraud Detection Platform", "run")
    if start_backend:
        log(f"python: {PYTHON}", "run")
    print()

    backend_proc: subprocess.Popen | None = None
    web_proc: subprocess.Popen | None = None

    try:
        if start_backend:
            log(f"starting scoring API on port {args.backend_port} ...", "api")
            backend_proc = _spawn(
                [
                    PYTHON,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(args.backend_port),
                ],
                cwd=BACKEND_DIR,
                env=env,
                tag="api",
            )

        if start_web:
            web_env = env.copy()
            web_env["NEXT_PUBLIC_API_BASE"] = api_base
            log(f"starting web console on port {args.web_port} ...", "web")
            web_proc = _spawn(
                f"npm run dev -- -p {args.web_port}",
                cwd=WEB_DIR,
                env=web_env,
                tag="web",
            )

        print()
        log("=" * 58, "run")
        if start_backend:
            if wait_for_api(args.backend_port):
                log(f"Scoring API  ->  {api_base}  (docs: {api_base}/docs)", "run")
            else:
                log("Scoring API did not become ready in time (check logs above)", "api")
        if start_web:
            log(f"Web console  ->  http://localhost:{args.web_port}", "run")
            threading.Thread(
                target=warm_console, args=(args.web_port,), daemon=True
            ).start()
        log("=" * 58, "run")
        log("press Ctrl+C to stop", "run")
        print()

        while True:
            time.sleep(1.0)
            for proc, name in ((backend_proc, "api"), (web_proc, "web")):
                if proc is not None and proc.poll() is not None:
                    log(f"{name} process exited (code {proc.returncode}) - shutting down", "run")
                    return proc.returncode or 0
    except KeyboardInterrupt:
        print()
        log("stopping ...", "run")
        return 0
    finally:
        _terminate(web_proc)
        _terminate(backend_proc)
        log("all processes stopped", "run")


if __name__ == "__main__":
    raise SystemExit(main())
