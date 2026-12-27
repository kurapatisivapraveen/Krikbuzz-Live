"""Launch the original WebSocket tests against an isolated loopback server."""
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, DB_PATH=str(Path(folder) / "test.db"),
                   JWT_SECRET=secrets.token_urlsafe(48), GEMINI_API_KEY="", OPENROUTER_API_KEY="", GROQ_API_KEY="")
        # Do not accidentally test a server already running on port 8000.
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = str(probe.getsockname()[1])
        base = "http://127.0.0.1:" + port
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", port,
             "--host", "127.0.0.1", "--workers", "1", "--log-level", "warning"],
            cwd=ROOT, env=env,
        )
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Isolated server did not start.")
                try:
                    with urlopen(base + "/api/health", timeout=1) as response:
                        if json.load(response) == {"status": "ok"}:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("Timed out waiting for isolated server.")
            for script in ["check_live.py", "check_90.py"]:
                subprocess.run([sys.executable, "-u", script, base], cwd=ROOT,
                               env=env, check=True, timeout=170)
        finally:
            server.terminate()
            server.wait(timeout=20)


if __name__ == "__main__":
    main()
