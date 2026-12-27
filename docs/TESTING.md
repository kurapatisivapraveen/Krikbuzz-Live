# Testing and validation

## Reproduce locally
From the project root in PowerShell:
```powershell
cd .\Krikbuzz-Starter\krikbuzz-live
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe run_live_tests.py
cd ..\..\Krikbuzz-Frontend
npm.cmd ci
node --test src/engine.test.js src/chat.test.js
npm.cmd run build
```
The Python tests and isolated load wrapper use temporary databases and synthetic keys. The load test runs one loopback server and tests 50 and 90 socket clients. Do not use your live database for tests. Model responses are mocked for automated integration. The real check in README requires a private API key.

## Earlier Phase 5/6 evidence (historical, not today's run)
## Original defects

| Priority | Earlier issue | Result on retest |
|---|---|---|
| High | Stale score labelled Live | Chromium showed Offline after losing the network. On return, the browser recovered balls 15–17. A second socket interruption recovered balls 2–5 and one missed chat post. A silent socket also has a 5.5-second watchdog. |
| High | Temporary session failure removed the JWT | A dropped request and an HTTP 503 both retained the session. The browser verified it automatically after recovery. Invalid tokens and logout still cleared it. |
| High | Abusive names and a missed insult | Signup rejected the reported name. Existing inappropriate names are replaced with Fan on public rankings and in chat. The previously accepted insult and tested English, Hindi and Telugu examples triggered the local filter. Live contextual moderation remains unverified. |
| Medium | Header overflow | All six main views fit the 13 tested widths from 320 to 1366 pixels, including 851, 865 and 878. An uninterrupted 60-character name fit all 12 separately tested widths. |
| Medium | Low LIVE badge contrast | Darkened the red background. Rechecked with axe-core on mobile and desktop. The earlier contrast failure did not recur. |
| Medium | Account naming and subtab navigation | The accessible account name now comes from the visible button. Right Arrow moved to Scorecard. Home and End work. Escape restored focus to the account trigger. Scrollable ball history can receive keyboard focus. |

**Additional repair.** FastAPI now serves Swagger assets locally. Chromium loaded 14 HTTP operations without failed asset requests. The interactive GET /api/health request returned ok.

## Local results

| Check | Observed here |
|---|---|
| Python 3.12 unittest | 90 passed. Starlette warned about future TestClient changes. |
| Node tests and Vite build | 7 passed. Production build completed. |
| 50 WebSocket clients × 5 balls | Ordered, observed delays 1–8 ms |
| 90 clients × 20 balls | All 1,800 received in order. Median not recorded. 95th percentile 17 ms, maximum 25 ms. Longest ball timestamp gap 2.503 s. |
| Reconnect | Two missed balls replayed in order, then the next live delivery |
| Hosting startup with a temporary database | Served React assets, Swagger and health. Simulator advanced. Leaderboard and chat reads worked. Restart retained the sequence. |
| Failure handling | Occupied port detected. Hosted startup rejected a missing Groq key. Offline fallback matched recorded score data. Football question refused. |

These are local samples with temporary databases. No Windows desktop, public deployment, live Groq key or paid service was used. The launcher was written for Windows. Its underlying Python entry point was tested on Linux. The site checker reuses the server's fact calculation, so independently compare one scorecard by hand. A configured key alone cannot prove successful AI responses.


## Manual submission checklist
- [ ] Run locally: signup, duplicate signup, wrong password, refresh, logout, guest/fan/admin access. Admin advances one ball.
- [ ] Match: compare two tabs, check score, extras, wickets, run rate, innings restart. Pause/reconnect; no missing or duplicate sequence numbers.
- [ ] Predictions: separate fans, one pick per over, locked once first event occurs, 10/3/0 points, consistent board/history.
- [ ] Chat: clean message in both tabs, abusive content blocked, sixth rapid post rate-limited; restart and chat history.
- [ ] AI: run the private preflight and site checker. Ask team score, batting team, specific started over, most sixes and unrelated football question. Compare to recorded snapshot. Verify actual fresh AI provider lines for every observed ball; fallback is not a pass. Check model timeout and quota handling.
- [ ] UI: phone/desktop, loading, empty and error states, keyboard Tab/Enter/Escape/arrows, visible focus and screen-reader labels.
- [ ] Deploy with one worker, persistent volume and AI key; verify public HTTPS link from a second network, 50 sockets, restart persistence. Save date, commit, URL, latency and actual AI coverage.
- [ ] Rehearse 20-minute walkthrough. Optional Redis, PWA, push notifications and voice Ask are not implemented.

## Known limitations
Short local measurements do not guarantee public network or model capacity. AI is constrained to supported English questions and recorded statistics, not free-form answers. Prior release made one model request per delivery; current release batches up to six deliveries, and can produce identical wording for similar balls; strict validated alternatives avoid hallucination but are not open-ended creative prose. Free provider quotas and outages may prevent AI coverage for every ball; local fallback is clearly labelled. The simulator only supports the fictional demo; bowling identities, toss and future data are unavailable. No password recovery, email ownership verification or dedicated login throttling. sessionStorage is readable by same-origin scripts and logout does not revoke a copied JWT; use HTTPS. One worker, unbounded queue/history and SQLite restrict production scaling. Physical phones, human screen-reader testing, Windows and public hosting are separate checks.

## Final revision test results

Fresh run on 27 December 2026 (Linux, Python 3.12.16, Node 24.24.0; isolated SQLite; no real Groq key used):

| Check | Observed result |
|---|---|
| Python unittest | 94 passed, zero failures |
| Focused AI suite (included in 94) | 24 passed, including repeated-outcome per-delivery provider calls, all nine outcomes, stored-data answers and unrelated refusals |
| JavaScript node tests | 7 passed |
| Vite production build | Passed |
| 50 WebSocket clients × 5 balls | 250 ordered deliveries; 5–24 ms observed |
| 90 WebSocket clients × 20 balls | 1,800 ordered deliveries; min 1 ms, p95 19 ms, max 34 ms |
| Longest ball interval during 90-client test | 2.560 seconds |
| Reconnection | Two missed balls replayed in order, then next live ball |
| Fresh extraction HTTP smoke (before the two final test-only regressions) | Health, bundled UI assets, Swagger, advancing simulator, leaderboard, chat reads and unrelated-question refusal passed |
| Fresh browser interaction | Attempted; Chromium executable unavailable. Not passed or counted |
| Live AI provider | Not run — preflight correctly reported AI OFF without a key |
| Public deployment and official evaluator | Not run |

No public claims follow from local results. The provider tests verify request/validation behavior with simulated responses, not real model availability or performance. The existing test client emitted a deprecation warning; npm reported dependency lifecycle-script warnings, but installation and build succeeded.


## Multi-provider update (27 December 2026)

All prior tests were rerun; 101 Python tests passed (including 7 new fallback/batch tests), 7 JavaScript tests passed, and the React production build succeeded. Provider tests use fake HTTP responses to verify Gemini → Groq → OpenRouter, 429/503 cooldown, invalid key and timeout fallback, 400 rejection, all-provider fail-closed chat, invented-answer rejection and one request for six distinct commentary lines. No live API keys or real provider calls were used. Actual provider quotas, model eligibility and responses need private local validation.

Fresh local WebSocket test: 50 clients × 5 ordered deliveries, latency 1–10 ms; 90 clients × 20 deliveries = 1,800, latency 0–26 ms, maximum delivery interval 2,517 ms. Reconnect replay passed. No real provider calls were used during load testing. The previously reported browser and public deployment limitations still apply; no fresh interactive browser test was run for this update.
