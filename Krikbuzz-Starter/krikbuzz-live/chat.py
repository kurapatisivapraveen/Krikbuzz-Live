"""One public room per match. Only authenticated fans/admins can post."""
import math
import unicodedata
from time import time

from fastapi import HTTPException
from safety import public_name
from pydantic import BaseModel, ConfigDict, Field, field_validator

LIMIT = 5
WINDOW = 10


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=240)

    @field_validator("text")
    @classmethod
    def visible_text(cls, text):
        if (any(unicodedata.category(c) in ("Cc", "Cs") for c in text)
                or not any(c.isprintable() and not c.isspace() for c in text)):
            raise ValueError("Enter a visible, single-line message.")
        return text


def ensure_chat(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY,
            match_id TEXT NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id),
            text TEXT NOT NULL CHECK(length(text) BETWEEN 1 AND 240),
            created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS chat_history ON chat_messages(match_id,id);
        CREATE INDEX IF NOT EXISTS chat_limits ON chat_messages(match_id,user_id,created_at);
    """)


def public_message(mid, match, uid, name, text, created):
    return {"id": mid, "matchId": match, "user_id": uid,
            "name": public_name(name),
            "text": text, "createdAtMs": int(created * 1000)}


def history(db, match):
    rows = db.execute("""
        SELECT c.id, c.match_id, c.user_id, u.name, c.text, c.created_at
        FROM chat_messages c JOIN users u ON u.id=c.user_id
        WHERE c.match_id=? ORDER BY c.id DESC LIMIT 100
    """, (match,)).fetchall()
    return [public_message(*row) for row in reversed(rows)]


def check_limit(db, match, uid, now, pending=0):
    recent = db.execute("""
        SELECT created_at FROM chat_messages
        WHERE match_id=? AND user_id=? AND created_at>? ORDER BY created_at
    """, (match, uid, now - WINDOW)).fetchall()
    if len(recent) + pending >= LIMIT:
        wait = max(1, math.ceil(recent[0][0] + WINDOW - now)) if recent else 1
        raise HTTPException(429, f"Chat limit reached. Try again in {wait} s.",
                            headers={"Retry-After": str(wait)})


async def send(state, match, user, text):
    # Reserve a slot before awaiting the model. Other requests and balls can run.
    db = state.db
    key = (match, user.id)
    pending = state.pending_chat
    check_limit(db, match, user.id, time(), pending.get(key, 0))
    pending[key] = pending.get(key, 0) + 1
    try:
        await state.moderator.check(text)
        # Recheck and commit atomically, with no network calls in the transaction.
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = time()
            check_limit(db, match, user.id, now)
            result = db.execute("""
                INSERT INTO chat_messages(match_id,user_id,text,created_at) VALUES(?,?,?,?)
            """, (match, user.id, text, now))
        return public_message(result.lastrowid, match, user.id, user.name, text, now)
    finally:
        pending[key] -= 1
        if not pending[key]:
            del pending[key]
