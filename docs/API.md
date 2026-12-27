# API contract

Base local URL: http://127.0.0.1:8000. Swagger UI: /docs (bundled assets). Public match ID: demo. JSON bodies use Content-Type application/json; protected requests use Authorization: Bearer TOKEN. Never share real tokens or passwords.

| Method and path | Access | Response / purpose |
|---|---|---|
| GET /api/health | Public | {"status":"ok"} |
| POST /api/auth/signup | Public | 201 token + user; fan only |
| POST /api/auth/login | Public | 200 token + user |
| GET /api/matches | Public | Match list, latest snapshot, gameSince |
| GET /api/matches/demo/balls?since=0 | Public | {"balls":[...]} ordered after seq |
| POST /api/matches/demo/predictions | Authenticated | 201 saved pick |
| GET /api/matches/demo/leaderboard | Public | leaderboard, game, through, upcoming, votes |
| POST /api/matches/demo/chat | Authenticated | 201 saved message |
| POST /api/matches/demo/ask | Public | {"answer":"..."} |
| POST /api/matches/demo/simulate | Admin | 200 saved delivery |
| GET /api/auth/me | Authenticated | Public account fields |
| GET /api/matches/demo/predictions/me | Authenticated | Private prediction history |
| GET /api/matches/demo/chat | Public | recent messages and moderation mode |
| GET /api/matches/demo/commentary | Public | current game's fresh AI lines |

WebSocket /ws?matchId=demo&since=0. Each ball has type=ball and strictly increasing integer seq. Other message types: leaderboard, chat, commentary; commentary identifies ballSeq, not seq. Replay missed balls before new balls, including across innings/game boundary.

## Examples (illustrative, not test results)
Signup: `{"email":"fan@example.com","password":"<private test password>","name":"Fan"}`
Login: `{"email":"fan@example.com","password":"<private test password>"}`
Response: `{"token":"<signed JWT>","user":{"id":1,"name":"Fan","email":"fan@example.com","role":"fan"}}`

Ball:
```json
{"type":"ball","matchId":"demo","seq":1,"game":1,"innings":1,"team":"Hyderabad","outcome":"4","batRuns":4,"extras":0,"runs":4,"wickets":0,"overs":"0.1"}
```
Additional snapshot fields include striker, partner, legal, over, runRate, finished, target, batter, commentary and timestamp.

Prediction: `{"innings":1,"over":3,"bucket":"6-10"}`. Accepted buckets exactly "0-5", "6-10", "11+". Use the actual upcoming slot returned by leaderboard. Optional X-Prediction-Game header detects stale UI. Example result: `{"id":1,"game":1,"innings":1,"over":3,"bucket":"6-10","actual_runs":null,"points":0,"status":"pending"}`. Private history includes timestamps. Leaderboard example entry: `{"rank":1,"user_id":1,"name":"Fan","points":10,"correct":1,"total_predictions":1}`.

Chat: `{"text":"Great shot!"}`. Saved record includes id, matchId, user_id, name, text, createdAtMs. The server sets the identity; guests cannot send. Moderation mode local, gemini, groq, openrouter or multi; a configured key does not prove the provider is reachable.

Ask: `{"question":"Which team is batting?"}`. Response `{"answer":"Hyderabad are batting."}` when supported by current snapshot. Headers X-Answer-Source (gemini/groq/openrouter/local/fallback/refused), X-Match-Seq, X-Match-Game. Unknown facts and unrelated questions get a refusal with 200. No fabricated numbers.

Commentary: `{"type":"commentary","ballSeq":1,"game":1,"line":"FOUR! Kiran adds a boundary. Hyderabad 4/0.","source":"groq"}`. No seq field, because it does not advance the cursor.

## Status codes
200 normal response; 201 created; 401 missing/invalid/expired credentials; 403 current role forbidden; 404 unknown match; 409 duplicate account/pick or late/stale over; 422 invalid payload or blocked chat; 429 chat limit; 503 provider moderation unavailable (message not sent). Invalid or expired session cannot access protected endpoints.

## Swagger manual check
1. Start app, visit /docs. Execute health and match list as guest.
2. Signup a new fan, then login. Copy only raw token from response; click Authorize and paste (Swagger adds Bearer). Execute /me.
3. Try fan simulate, expect 403; unauthenticated simulate 401. Create admin using private CLI in README, login with admin token, execute simulate once; second tab should see new saved ball.
4. Retrieve leaderboard, submit current upcoming over, retry same pick (409). Wait for over to finish and check private history + board.
5. Post a friendly chat message and verify a second session. Post an insult (422). In local test mode send six within ten seconds (sixth 429).
6. Ask score, team batting, specific over, top scorer and unrelated football question. Verify response source and snapshot against stored balls. Retrieve commentary and check fresh actual AI provider sources with configured key.
