# Krikbuzz Live

A mobile-first, always-live simulated cricket match centre built for India AI Open. One React/Vite client and one Python/FastAPI server with SQLite and native WebSockets. Features: live scoreboard and saved replay, account registration and roles, over predictions, live leaderboard, real-time fan chat, match-grounded Q&A and background AI commentary. The simulation is fictional, not a real cricket feed.

## Quick start (Windows)

1. Extract the ZIP to a new directory and open the folder containing `serve.py` in VS Code.
2. Stop any older server (Ctrl+C in its terminal). To preserve previous history, copy the old `demo.db` and private `.env` beside the new backend `main.py` **with the old server stopped**, before first launch; do not overwrite an existing database. Check DB_PATH if set. Do not copy a virtual environment.
3. Double-click `Start-Krikbuzz.cmd`. This creates the virtual environment, installs dependencies, initializes a private JWT secret if missing, and starts the single server. Python 3.12 recommended. Leave the terminal open.
4. Open http://127.0.0.1:8000/ and http://127.0.0.1:8000/docs only after the server starts. No npm step is needed to use the included production build.

### Manual setup (PowerShell at the project root)

```powershell
cd .\Krikbuzz-Starter\krikbuzz-live
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .\.env)) { .\.venv\Scripts\python.exe auth.py init-env }
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
```

Use `py -3.12 -m venv .venv` if needed. Start only one worker/server per database. If port 8000 is occupied, stop the old server; the launcher reports the conflict without killing any process. SQLite creates the database and missing tables automatically. The JWT signing secret must be at least 32 bytes and stay stable. The file is private.

### Connect AI (required for the full hackathon)

Stop the server. Edit the existing private backend `.env` (not `.env.example`, not an executable). Retain JWT_SECRET and add your available API keys:
```env
GEMINI_API_KEY=
GROQ_API_KEY=
OPENROUTER_API_KEY=
```
Get keys privately from https://aistudio.google.com/apikey, https://console.groq.com/keys and https://openrouter.ai/keys. Empty keys are skipped. Order is Gemini → Groq → OpenRouter. Optional model settings appear in backend .env.example; confirm the model is available in your account. Default Gemini model is gemini-helium; if your account lists a different eligible model, set GEMINI_MODEL to its exact API ID. The default OpenRouter route is free-only. Never send a key to chat, React, screenshots or GitHub. No paid service is automatically enabled.

From the backend directory, run:
```powershell
.\.venv\Scripts\python.exe check_ai.py
.\.venv\Scripts\python.exe -m uvicorn main:app --port 8000 --workers 1
```
Then in a second backend terminal:
```powershell
.\.venv\Scripts\python.exe verify_site.py --require-ai
```

The preflight checks actual AI moderation, two independent commentary calls, a grounded response and local refusal. The site checker requires AI commentary on a three-ball sample. Commentary is grouped into up to six deliveries per request by default, each with its own sequence and fact-checked line; scorecard text appears immediately and AI text may arrive about 15 seconds later plus network time. Set AI_COMMENTARY_BATCH_SIZE=1 for immediate per-ball requests, only if quota allows. Free plan quotas may still be too small for continuous operation (5,760 requests/day at full six-ball batches, before chat and Q&A). A local line does not count as AI. No real keys are included.

### Admin and React development

From backend, run ` .\.venv\Scripts\python.exe auth.py create-admin` and enter a new email/password interactively, separate from your fan account. Admin can advance one ball without starting a second simulator.

For frontend development only, keep FastAPI running and open another terminal in Krikbuzz-Frontend:
```powershell
npm.cmd ci
npm.cmd run dev
```
Vite proxies /api and /ws. To regenerate production assets run `npm.cmd run build` and restart FastAPI. Browser storage is separate for different ports.

## Documentation

- [Architecture and working flow](docs/ARCHITECTURE.md) — feature logic, data model and walkthrough.
- [API contract and Swagger](docs/API.md) — required endpoints and examples.
- [Testing and actual results](docs/TESTING.md) — regression tests, known limitations and submission checklist.
- [Deployment](docs/DEPLOYMENT.md) — GitHub, host configuration and public verification.

The source and built client are included; credentials and databases are not. The project has not been deployed. Live AI verification, public load testing and submission remain to be done.
