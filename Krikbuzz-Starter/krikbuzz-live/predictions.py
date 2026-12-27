"""Prediction windows and scoring for the single, continuously looping demo."""
import json
import sqlite3
from typing import Literal

from fastapi import HTTPException
from safety import public_name
from pydantic import BaseModel, ConfigDict, Field

from cricket import OVERS, TEAMS

BUCKETS = ("0-5", "6-10", "11+")


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    innings: int = Field(strict=True, ge=1, le=2)
    over: int = Field(strict=True, ge=1, le=OVERS)
    bucket: Literal["0-5", "6-10", "11+"]


def ensure_predictions(db):
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            match_id TEXT NOT NULL,
            game INTEGER NOT NULL CHECK(game > 0),
            innings INTEGER NOT NULL CHECK(innings IN (1,2)),
            over INTEGER NOT NULL CHECK(over > 0),
            bucket TEXT NOT NULL CHECK(bucket IN ('0-5','6-10','11+')),
            actual_runs INTEGER CHECK(actual_runs >= 0),
            points INTEGER NOT NULL DEFAULT 0 CHECK(points IN (0,3,10)),
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','scored','void')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            scored_at TEXT,
            UNIQUE(user_id,match_id,game,innings,over)
        );
        CREATE INDEX IF NOT EXISTS predictions_round
          ON predictions(match_id,game,innings,over,status);
        CREATE INDEX IF NOT EXISTS predictions_history
          ON predictions(user_id,match_id,id);
    """)


def runs_bucket(runs):
    return "0-5" if runs <= 5 else "6-10" if runs <= 10 else "11+"


def points_for(bucket, runs):
    distance = abs(BUCKETS.index(bucket) - BUCKETS.index(runs_bucket(runs)))
    return (10, 3, 0)[distance]


def eligible(last):
    # The ball's over is one-based even if it is a wide with no legal balls yet.
    if not last:
        return (1, 1, 1)
    game, innings, over = last["game"], last["innings"], last["over"]
    if not last["finished"] and over < OVERS:
        return (game, innings, over + 1)
    if innings == 1:
        return (game, 2, 1)
    return (game + 1, 1, 1)


def key(ball):
    return ball["game"], ball["innings"], ball["over"]


def submit(db, user_id, pick, expected_game=None):
    # The lock covers both the authoritative last-ball read and the insert.
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM balls ORDER BY seq DESC LIMIT 1").fetchone()
        game, innings, over = eligible(json.loads(row[0]) if row else None)
        if (pick.innings, pick.over) != (innings, over) or (
            expected_game is not None and expected_game != game
        ):
            raise HTTPException(409, "That over is locked or unavailable. Check the upcoming over.")
        try:
            result = db.execute("""
                INSERT INTO predictions(user_id,match_id,game,innings,over,bucket)
                VALUES (?, 'demo', ?, ?, ?, ?)
            """, (user_id, game, innings, over, pick.bucket))
        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
                raise
            raise HTTPException(409, "You already predicted this over.") from None
        return personal(db, user_id, result.lastrowid)[0]


def personal(db, user_id, pick_id=None):
    query = """SELECT id,game,innings,over,bucket,actual_runs,points,status,created_at,scored_at
               FROM predictions WHERE match_id='demo' AND user_id=?"""
    params = [user_id]
    if pick_id is not None:
        query += " AND id=?"
        params.append(pick_id)
    cursor = db.execute(query + " ORDER BY id DESC", params)
    fields = [column[0] for column in cursor.description]
    return [dict(zip(fields, row)) for row in cursor]


def settle(db, slot, runs):
    # NULL means this over ended early or never took place. Final rows are immutable.
    if runs is None:
        db.execute("""UPDATE predictions SET status='void', points=0, scored_at=CURRENT_TIMESTAMP
                      WHERE match_id='demo' AND game=? AND innings=? AND over=? AND status='pending'""",
                   slot)
        return
    db.executemany("""
        UPDATE predictions SET status='scored', actual_runs=?, points=?, scored_at=CURRENT_TIMESTAMP
        WHERE match_id='demo' AND game=? AND innings=? AND over=? AND status='pending' AND bucket=?
    """, [(runs, points_for(bucket, runs), *slot, bucket) for bucket in BUCKETS])


def settle_delivery(db, ball):
    """Called inside the transaction that inserts this delivery."""
    complete = ball["legal"] == ball["over"] * 6
    if not complete and not ball["finished"]:
        return False
    slot = key(ball)
    if complete:
        # Only read the contiguous tail for this over. Never add cumulative scores.
        runs = 0
        for (data,) in db.execute("SELECT data FROM balls ORDER BY seq DESC"):
            event = json.loads(data)
            if key(event) != slot:
                break
            runs += event["batRuns"] + event["extras"]
        settle(db, slot, runs)
    if ball["finished"]:
        # Voids both a partial last over and an upcoming over that never started.
        db.execute("""UPDATE predictions SET status='void', points=0, scored_at=CURRENT_TIMESTAMP
                      WHERE match_id='demo' AND game=? AND innings=? AND status='pending'""",
                   slot[:2])
    return True


def recover(db, last):
    """On restart, reconcile pending predictions only. Leave open slots alone."""
    if not last:
        return
    pending = db.execute("""SELECT DISTINCT game,innings,over FROM predictions
                            WHERE match_id='demo' AND status='pending'""").fetchall()
    if not pending:
        return
    totals = {slot: [0, 0] for slot in pending}
    for (data,) in db.execute("SELECT data FROM balls ORDER BY seq DESC"):
        event = json.loads(data)
        slot = key(event)
        if slot < min(pending):
            break
        if slot in totals:
            totals[slot][0] += event["batRuns"] + event["extras"]
            totals[slot][1] += int(event["outcome"] not in ("Wd", "Nb"))
    with db:
        for slot, (runs, legal) in totals.items():
            if legal == 6:
                settle(db, slot, runs)
            elif slot < key(last) or (last["finished"] and slot[:2] <= key(last)[:2]):
                settle(db, slot, None)


def leaderboard(db, game):
    rows = db.execute("""
        SELECT u.id, u.name, SUM(p.points) AS total, SUM(p.points=10) AS correct, COUNT(*)
        FROM predictions p JOIN users u ON u.id=p.user_id
        WHERE p.match_id='demo' AND p.game=? AND p.status='scored'
        GROUP BY u.id ORDER BY total DESC, correct DESC, u.id ASC
    """, (game,))
    return [
        {"rank": position, "user_id": uid, "name": public_name(name),
         "points": points, "correct": correct, "total_predictions": count}
        for position, (uid, name, points, correct, count) in enumerate(rows, 1)
    ]


def snapshot(db, last):
    current = last["game"] if last else 1
    game, innings, over = eligible(last)
    votes = dict.fromkeys(BUCKETS, 0)
    votes.update(db.execute("""
        SELECT bucket,COUNT(*) FROM predictions
        WHERE match_id='demo' AND game=? AND innings=? AND over=? GROUP BY bucket
    """, (game, innings, over)))
    return {
        "matchId": "demo", "game": current, "through": last["seq"] if last else 0,
        "leaderboard": leaderboard(db, current),
        "upcoming": {"game": game, "innings": innings, "over": over, "team": TEAMS[innings-1]},
        "votes": votes,
    }
