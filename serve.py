"""One process serves the built React UI, FastAPI and the demo simulator."""
import os
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "Krikbuzz-Starter" / "krikbuzz-live"


def main():
    hosted = "PORT" in os.environ or "RAILWAY_SERVICE_ID" in os.environ
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0" if hosted else "127.0.0.1"
    if not (ROOT / "Krikbuzz-Frontend/dist/index.html").is_file():
        raise SystemExit("Missing React build. See README.md for build instructions.")
    if hosted:
        db = Path(os.environ.get("DB_PATH", ""))
        if not db.is_absolute() or not db.parent.is_dir() or db.is_dir():
            raise SystemExit("Set DB_PATH to a file on a mounted volume, e.g. /data/demo.db.")
        if not any(os.environ.get(k, "").strip() for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY")):
            raise SystemExit("Set GEMINI_API_KEY, GROQ_API_KEY or OPENROUTER_API_KEY in the hosting service variables for live AI.")
        if not os.environ.get("JWT_SECRET", "").strip():
            raise SystemExit("Set JWT_SECRET in the hosting service variables.")
    else:
        with socket.socket() as probe:
            try:
                probe.bind((host, port))
            except OSError as error:
                raise SystemExit(
                    f"Cannot open port {port}. Stop the old Krikbuzz server with Ctrl+C "
                    f"in its terminal, then retry. No process was stopped. ({error})"
                ) from error
        print(f"Once startup completes, open http://{host}:{port}/", flush=True)
    sys.path.insert(0, str(BACKEND))
    import uvicorn
    uvicorn.run("main:app", host=host, port=port, workers=1)


if __name__ == "__main__":
    main()
