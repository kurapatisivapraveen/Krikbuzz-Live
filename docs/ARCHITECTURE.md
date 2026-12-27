# Architecture and working flow

## System design
```mermaid
flowchart TD
    U[Mobile / desktop React browser] <-->|HTTP REST| A[FastAPI]
    A --> H[JWT identity and role checks]
    H --> D[(SQLite)]
    S[Simulator every 2.5 seconds] --> B[Compute and commit ball + settle predictions]
    B --> D
    B --> W[WebSocket hub]
    W --> U
    B --> C[Async commentary batches]
    C --> G[Gemini / Groq / OpenRouter]
    C --> D
    C --> W
    A --> Q[Verified match facts / moderation]
    Q --> G
    Q --> D
    A --> W
```

All fans share one five-over-per-innings demo, ID demo. The server loops through games; sequence numbers never reset. Wides/no-balls add one extra but are not legal deliveries. Update run rate using legal deliveries (runs × 6 / legal). Chase ends upon reaching target, all-out or 30 legal deliveries. No bowling identities or shot directions are simulated.

## Source layout

| File | Responsibility |
|---|---|
| Backend main.py | REST routes, lifecycle, SQLite transactions, shared simulator and WebSocket fan-out |
| cricket.py | Deterministic scoring from an outcome; random outcomes by default |
| auth.py | Argon2, JWT, database roles and private admin CLI |
| predictions.py | Over window, locks, points, settlement, rankings |
| chat.py / safety.py / moderation.py | Chat storage, rate limit, names, local filter and model review |
| match_ai.py | Grounded answers, fresh per-ball commentary, background task scheduling |
| Frontend src/main.jsx / style.css | Six responsive views, UI and accessible controls |
| src/useLiveMatch.js / engine.js / chat.js | API and socket updates, sequence tracking, replay, chat deduplication |
| src/auth.js | Session restoration, expiry and Bearer requests |
| serve.py / railway.json | Single-server hosting entry point and health configuration |

## Authentication
Signup validates email, name and password (8–128 characters); normalized email is unique; public role is always fan. Argon2id stores salted hashes; costly operations use bounded worker threads. Login verifies the hash, returns the same 401 for wrong/unknown credentials, and signs a one-hour HS256 JWT (sub, iat, exp). React stores only the token in sessionStorage; /me restores the public account. Temporary network failures retry; invalid/expired tokens clear. The server checks current database roles on protected calls; fan gets 403 for simulation. Logout removes client token, but a stolen copy remains usable until expiry. No password or JWT secret goes to AI.

## Live and reconnect
```mermaid
sequenceDiagram
    participant S as Simulator
    participant DB as SQLite
    participant WS as Socket hub
    participant F as Fan
    S->>DB: Commit ball with seq
    S->>WS: Queue stored ball
    WS->>F: ball seq n
    Note over F: Network interrupted
    S->>DB: Save n+1, n+2
    F->>WS: Connect since=n
    WS->>DB: Query seq > n in order
    WS->>F: Replay missed balls
    WS->>F: Drain queued newer balls
```
Socket subscribes before replay. Only ball messages advance the contiguous sequence; duplicate balls ignored, gaps reconnect, other event types use independent identifiers. The UI detects offline/stale connections and recovers. One queue per socket prevents a slow socket blocking the simulator, but queues and history are not bounded at production scale.

## Predictions
At 1.3 overs (second over underway), predict over 3. Server derives game/innings/over, locks on first delivery including an extra, and atomically inserts at most one pick per fan/game/innings/over. Six legal balls settle the over: sum individual batRuns + extras, never cumulative score. Early incomplete overs are void (documented assumption). Leaderboard ranks current game across both innings; old history persists. Tie-break: correct picks then smaller user ID. Settlement is idempotent and recovers at startup. Broadcast rankings independently of ball cursor.

| Actual runs | Pick 0–5 | Pick 6–10 | Pick 11+ |
|---|---:|---:|---:|
| 0–5 | 10 | 3 | 0 |
| 6–10 | 3 | 10 | 3 |
| 11+ | 0 | 3 | 10 |

## Chat
Public read, authenticated send. Validate body, reject abuse, reserve one of five per-account slots per rolling ten seconds, asynchronously moderate with AI if configured, recheck limit, persist, broadcast. Local obvious abuse returns 422; AI service failure returns 503 without publishing; sixth accepted message in window returns 429. The browser merges saved history and socket messages by message ID. Public names are checked/sanitized. Guests see recent 100 messages. No provider key = local rules only, not fulfillment of the LLM criterion.

## AI
```mermaid
flowchart TD
    B[Saved delivery] --> F[Immediate scorecard line and ball event]
    B --> A[Background job for this exact seq]
    A --> G[AI receives ball-specific choices]
    G --> V{Allowed factual complete line?}
    V -->|Yes| P[Save actual provider source and broadcast commentary]
    V -->|No or timeout| F
    Q[Question] --> R{Supported whole match question?}
    R -->|No| N[Match-only refusal]
    R -->|Yes| D[Compute answer from stored snapshot]
    D --> L[Model chooses validated fact wording]
    L --> E[Return verified fact or explicit fallback]
```
The shared client in moderation.py tries configured Gemini, Groq and OpenRouter in that order. HTTP 429 respects Retry-After (or a conservative 60-second default); transient overload/connection failures activate a short cooldown. Invalid keys trigger a longer cooldown; HTTP 400 is not retried. Keys are never logged. It sends one system prompt and only the current task, not a conversation transcript. Each batch contains up to six ball-specific lists of three verified alternatives; the model returns a choice index for each exact sequence. The server verifies all indices and saves one distinct commentary record per delivery with the real source. A partial batch flushes after 15 seconds. Batches remain asynchronous; the ball feed and initial factual scorecard line never wait for AI. No outcome caching or fabricated statistics. If there is no valid response, keep the Scorecard line. Legacy groq-cache rows are excluded. Free quotas and outages may still prevent complete AI coverage.

Questions are restricted to the current game (snapshot at request start). Supported topics include teams, batting team, team score, run rate, chase, wickets, boundaries, individual batter totals and specific started overs in selected innings. The server calculates facts and lets AI choose verified wording or refusal. It rejects arbitrary text/statistics and refuses unsupported or unrelated questions. No generic world knowledge, external facts or predictions about future wins. A valid paraphrase outside the supported forms can still be refused. Answers reveal their source and snapshot in headers.

## SQLite schema
| Table | Fields and constraints |
|---|---|
| balls | seq integer primary key; JSON delivery snapshot |
| users | id, name, unique normalized email, password_hash, restricted role, created_at |
| predictions | id, user_id, match_id, game, innings, over, bucket, actual_runs, points, status, created_at, scored_at; unique user/match/game/innings/over |
| chat_messages | id, match_id, user_id, text, created_at; indexes for history and rate limits |
| commentary | seq primary key, line, source; seq refers to balls |

Database initialization is additive; no reset on startup. One process and one worker share the connection and simulator. Never run multiple simulators against the same database.

## 20-minute walkthrough
| Minutes | Demonstrate |
|---|---|
| 0–2 | Mobile/desktop app and fictional always-live match |
| 2–5 | cricket.py and main.py: legal balls, score, sequence numbers |
| 5–8 | Socket reconnect with last seq and replay |
| 8–10 | Argon2 hashing, JWT and role checks in auth.py |
| 10–13 | Prediction unique constraint, lock, scoring and live board |
| 13–16 | Chat rate limits, AI moderation, per-ball background commentary, grounded question/refusal |
| 16–18 | Swagger, test evidence, accessibility and errors |
| 18–20 | Scaling: bound queues, shared pub/sub, authoritative simulator, persistent replay and DB contention. 100,000 clients would hit memory/bandwidth, not tested. |
