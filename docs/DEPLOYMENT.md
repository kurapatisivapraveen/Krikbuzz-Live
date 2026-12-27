# Publish one service on Railway

This is one hosting option. Use one always-on Python service with persistent storage and WebSocket support. Check costs and usage limits first. Railway Free can sleep, so continuous simulation is not guaranteed there. Do not assume trial credits last through judging. Never enter payment details unless you decide to pay.

## Prepare the code

1. First check the app locally following [README.md](../README.md). Create an empty private GitHub repository named krikbuzz-live. Skip the initial README and license. Preserve your existing Git history if you already have a repository.
2. In PowerShell at the extracted folder containing serve.py, run the following for a new repository. Git must be installed.

```powershell
git init -b main
git add .
git status --short
git ls-files Krikbuzz-Frontend/dist/index.html
```

3. Check the final command printed the path. Include the complete dist folder. If Git ignored it globally, run git add -f Krikbuzz-Frontend/dist after inspecting its contents. Check the staged list for secrets, .env, databases and virtual environments. Only the blank .env.example belongs in Git. Stop if anything private is staged.
4. Replace YOUR_USERNAME with your GitHub username. Run only when ready to send the code to your own repository.

```powershell
git commit -m "Prepare Krikbuzz Live for single-service hosting"
git remote add origin https://github.com/YOUR_USERNAME/krikbuzz-live.git
git push -u origin main
```

## Configure the host

1. In [Railway](https://railway.com/), create a project from your GitHub repo. Grant access just to this repo. Use the repository root, where railway.json lives. An initial launch before configuration may fail. The startup checks intentionally require JWT_SECRET, DB_PATH and at least one AI provider key.
2. Attach a persistent volume to this service at /data. Keep one replica and one worker. Disable sleeping if available. The local demo.db stays on your laptop. Your hosted game and accounts start fresh.
3. Generate a separate private signing secret on Windows. This puts a random value on your clipboard. Paste it only into the service's JWT_SECRET variable, then clear your clipboard.

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))" | Set-Clipboard
```

4. Set these service variables. Do not type quotes around the values.

| Variable | Value |
|---|---|
| JWT_SECRET | The random value you just generated, kept stable across restarts |
| GEMINI_API_KEY | Your private Google AI Studio key (primary) |
| GROQ_API_KEY | Your private Groq key (fallback) |
| OPENROUTER_API_KEY | Optional free OpenRouter key (fallback) |
| GEMINI_MODEL | Optional exact model ID from AI Studio |
| DB_PATH | /data/demo.db |

5. Apply changes and deploy. The host supplies PORT. The root requirements.txt installs Python dependencies. The start command is python serve.py and health check is /api/health. If the build reports missing imports, set the build command to python -m pip install -r requirements.txt. Check logs before proceeding.
6. Under service Settings → Networking, generate a public domain. Open its HTTPS address in a private browser on your phone using mobile data. Check /api/health and /docs. The website, API and WebSocket use the same domain.
7. If you need a hosted admin, open a private interactive shell inside the running service, at the repository root. Run python Krikbuzz-Starter/krikbuzz-live/auth.py create-admin and follow the prompts. Use a new email. Keep passwords private. An account created locally cannot grant access to the server.

## Check the actual submission URL

From a new PowerShell terminal at the extracted project root, replace the example URL with your own domain, without a final slash. Only run this against your own service. Check provider limits first.

```powershell
Set-Location .\Krikbuzz-Starter\krikbuzz-live
$site = "https://YOUR-DOMAIN"
.\.venv\Scripts\python.exe verify_site.py $site --require-ai
.\.venv\Scripts\python.exe check_90.py $site --clients 50 --balls 10
```

Use synchronized clocks. Check every delivery is ordered and latency stays below 1 second. Save the actual results and follow [TESTING.md](TESTING.md). Restart the service once before submission, then log back into a test account and confirm the match history survived. Share the public HTTPS app link in your submission. Check repository access separately if judges need the source.

[Railway configuration](https://docs.railway.com/config-as-code/reference) · [Volumes](https://docs.railway.com/volumes) · [Networking](https://docs.railway.com/networking/public-networking) · [Plans](https://docs.railway.com/pricing/plans)
