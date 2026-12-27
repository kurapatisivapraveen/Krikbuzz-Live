"""Launch with one worker. One shared simulator serves all fans."""
import asyncio
import json
import sqlite3
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from time import time

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi.openapi.docs import get_swagger_ui_html
import match_ai
from fastapi.staticfiles import StaticFiles

import chat
import predictions
from moderation import Moderator
from auth import get_current_user, database_path, ensure_users, require_admin, router, setup_auth
from cricket import OVERS, PLAYERS, TEAMS, next_ball

ROOT = Path(__file__).resolve().parent
BUILD = ROOT.parents[1] / 'Krikbuzz-Frontend' / 'dist'
fans = set()


def history(db, since):
    rows = db.execute("SELECT data FROM balls WHERE seq > ? ORDER BY seq", (since,))
    return [json.loads(row[0]) for row in rows]


def game_cursor(db, last):
    """Find the row just before this game, including for older starter databases."""
    if last:
        for seq, data in db.execute("SELECT seq, data FROM balls ORDER BY seq DESC"):
            if json.loads(data)["game"] != last["game"]:
                return seq
    return 0


def publish(event):
    for queue in fans:
        queue.put_nowait(event)


def publish_board(app, reason):
    # One public snapshot is shared across all fans. It never consumes a ball seq.
    data = predictions.snapshot(app.state.db, app.state.last)
    event = {"type": "leaderboard", "reason": reason, **data}
    publish(event)


def advance_ball(app):
    # Called on the same event loop, without await between reading and saving.
    previous = app.state.last
    ball = next_ball(previous)
    ball["commentary"] = match_ai.local_comment(ball)
    ball["sentAtMs"] = int(time() * 1000)
    with app.state.db as db:
        db.execute("INSERT INTO balls VALUES (?, ?)", (ball["seq"], json.dumps(ball)))
        closed = predictions.settle_delivery(db, ball)
    if app.state.last and app.state.last["game"] != ball["game"]:
        app.state.since = app.state.last["seq"]
    app.state.last = ball
    # Each fan has a separate queue, so one slow socket cannot delay others.
    for queue in fans:
        queue.put_nowait(ball)
    if closed:
        publish_board(app, "settled")
    elif not previous or predictions.key(ball) != predictions.key(previous):
        publish_board(app, "window")
    app.state.commentator.submit(ball)
    return ball


async def simulate(app):
    while True:
        advance_ball(app)
        await asyncio.sleep(2.5)


@asynccontextmanager
async def lifespan(app):
    await setup_auth(app)
    db = sqlite3.connect(database_path())
    ensure_users(db)
    db.execute("CREATE TABLE IF NOT EXISTS balls(seq INTEGER PRIMARY KEY, data TEXT NOT NULL)")
    predictions.ensure_predictions(db)
    chat.ensure_chat(db)
    app.state.pending_chat = {}
    app.state.moderator = Moderator()
    app.state.commentator = match_ai.Commentator(db, app.state.moderator, publish)
    row = db.execute("SELECT data FROM balls ORDER BY seq DESC LIMIT 1").fetchone()
    app.state.db = db
    app.state.last = json.loads(row[0]) if row else None
    app.state.since = game_cursor(db, app.state.last)
    predictions.recover(db, app.state.last)
    task = asyncio.create_task(simulate(app))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
        await app.state.commentator.close()
        db.close()
        await app.state.moderator.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, title="Krikbuzz Live")
app.include_router(router)


@app.get("/docs", include_in_schema=False)
async def swagger():
    return get_swagger_ui_html(
        openapi_url="/openapi.json", title="Krikbuzz Live API",
        swagger_js_url="/swagger/swagger-ui-bundle.js",
        swagger_css_url="/swagger/swagger-ui.css",
        swagger_favicon_url="/swagger/favicon-32x32.png",
        swagger_ui_parameters={"validatorUrl": None},
    )


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.endswith("/chat"):
        return JSONResponse({"detail": "Send only text, with 1 to 240 visible characters."}, status_code=422)
    if not request.url.path.startswith("/api/auth/"):
        return await request_validation_exception_handler(request, exc)
    # Do not echo password values or rejected request fields in a 422 response.
    error = exc.errors()[0]
    field = error["loc"][-1] if error["loc"] else None
    messages = {
        "email": "Enter a valid email address.",
        "name": "Enter a respectful display name of 1 to 60 characters.",
        "password": "Enter your password (up to 128 characters).",
    }
    if request.url.path.endswith("/signup"):
        messages["password"] = "Use a nonblank password of 8 to 128 characters."
    message = messages.get(field, "Invalid body or unexpected field.")
    return JSONResponse({"detail": message}, status_code=422)


@app.post("/api/matches/{match_id}/simulate", tags=["Matches"])
async def simulate_one(match_id: str, admin=Depends(require_admin)):
    if match_id != "demo":
        raise HTTPException(404, "Unknown match")
    return advance_ball(app)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/matches")
async def matches():
    # New viewers need just this game's deliveries. Returning viewers keep their own seq.
    return [{
        "id": "demo", "name": " vs ".join(TEAMS), "latest": app.state.last,
        "teams": TEAMS, "lineups": PLAYERS, "oversPerInnings": OVERS,
        "gameSince": app.state.since,
    }]


@app.get("/api/matches/{match_id}/balls")
async def balls(match_id: str, since: int = Query(0, ge=0)):
    if match_id != "demo":
        raise HTTPException(404, "Unknown match")
    return {"balls": history(app.state.db, since)}


def check_match(match_id):
    if match_id != "demo":
        raise HTTPException(404, "Unknown match")


@app.post("/api/matches/{match_id}/predictions", status_code=201, tags=["Predictions"])
async def add_prediction(match_id: str, pick: predictions.Pick,
                         user=Depends(get_current_user),
                         x_prediction_game: int | None = Header(default=None)):
    check_match(match_id)
    saved = predictions.submit(app.state.db, user.id, pick, x_prediction_game)
    publish_board(app, "vote")
    return saved


@app.get("/api/matches/{match_id}/predictions/me", tags=["Predictions"])
async def my_predictions(match_id: str, user=Depends(get_current_user)):
    check_match(match_id)
    return {"predictions": predictions.personal(app.state.db, user.id)}


@app.get("/api/matches/{match_id}/leaderboard", tags=["Predictions"])
async def get_leaderboard(match_id: str):
    check_match(match_id)
    return predictions.snapshot(app.state.db, app.state.last)


@app.get("/api/matches/{match_id}/chat", tags=["Fan chat"])
async def recent_chat(match_id: str):
    check_match(match_id)
    return {"messages": chat.history(app.state.db, match_id),
            "moderation": app.state.moderator.mode}


@app.post("/api/matches/{match_id}/chat", status_code=201, tags=["Fan chat"])
async def post_chat(match_id: str, body: chat.Message, user=Depends(get_current_user)):
    check_match(match_id)
    saved = await chat.send(app.state, match_id, user, body.text)
    event = {"type": "chat", **saved}
    publish(event)
    return saved


@app.post("/api/matches/{match_id}/ask", tags=["Match AI"])
async def ask_match(match_id: str, body: match_ai.Question):
    check_match(match_id)
    # Snapshot at request time. Neither a previous demo game nor any chat enters this list.
    rows = history(app.state.db, app.state.since)
    reply, source = await match_ai.answer(app.state.moderator, body.question, rows)
    last = rows[-1] if rows else {}
    return JSONResponse({"answer": reply}, headers={
        "X-Answer-Source": source, "X-Match-Seq": str(last.get("seq", 0)),
        "X-Match-Game": str(last.get("game", 0)), "Cache-Control": "no-store",
    })


@app.get("/api/matches/{match_id}/commentary", tags=["Match AI"])
async def match_commentary(match_id: str):
    check_match(match_id)
    state = app.state
    return {"lines": state.commentator.recent(state.since),
            "game": state.last["game"] if state.last else 1}


@app.websocket("/ws")
async def live(socket: WebSocket, matchId: str, since: int = Query(0, ge=0)):
    if matchId != "demo":
        await socket.close(code=1008)
        return
    await socket.accept()
    queue = asyncio.Queue()
    fans.add(queue)
    try:
        # Subscribe first. While we send history, new deliveries wait in the queue.
        for event in history(app.state.db, since):
            await socket.send_json(event)
            since = event["seq"]
        while True:
            event = await queue.get()
            if event["type"] in ("leaderboard", "chat", "commentary"):
                await socket.send_json(event)
            elif event["seq"] > since:
                await socket.send_json(event)
                since = event["seq"]
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        fans.discard(queue)


# Register new routes ABOVE this line. The website handles all remaining paths.
website = BUILD if (BUILD / "index.html").is_file() else ROOT / "static"
app.mount("/", StaticFiles(directory=website, html=True), name="website")
