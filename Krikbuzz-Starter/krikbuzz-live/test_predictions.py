"""Deterministic delivery tests against the real API and a temporary database."""
import asyncio
import os
import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from time import time
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient

from auth import ensure_users
from cricket import next_ball
from main import app
from predictions import BUCKETS, eligible, points_for, runs_bucket, settle

BASE = "/api/matches/demo"
POST = BASE + "/predictions"
MINE = POST + "/me"
BOARD = BASE + "/leaderboard"


async def manual_clock(application):
    # The live test wrapper tests the real timer. Here we choose exact outcomes.
    await asyncio.Event().wait()


class RuleTests(unittest.TestCase):
    def test_all_nine_pairs(self):
        for runs, expected in [(4, [10, 3, 0]), (7, [3, 10, 3]), (12, [0, 3, 10])]:
            self.assertEqual([points_for(b, runs) for b in BUCKETS], expected)

    def test_boundaries(self):
        self.assertEqual([runs_bucket(r) for r in (0, 5, 6, 10, 11)],
                         ["0-5", "0-5", "6-10", "6-10", "11+"])

    def test_window_at_one_point_three(self):
        b = None
        for _ in range(9):
            b = next_ball(b, 0)
        self.assertEqual(b["overs"], "1.3")
        self.assertEqual(eligible(b), (1, 1, 3))


class PredictionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "isolated.db")
        key = secrets.token_urlsafe(48)
        self.enterContext(patch.dict(os.environ, JWT_SECRET=key, DB_PATH=self.path, GEMINI_API_KEY="", OPENROUTER_API_KEY="", GROQ_API_KEY=""))
        self.enterContext(patch("main.simulate", manual_clock))
        self.auth = {}
        # Phase 2 tests exercise real signup/login. These fixtures still require valid JWTs.
        with closing(sqlite3.connect(self.path)) as db, db:
            ensure_users(db)
            for uid, role in [(1, "fan"), (2, "fan"), (3, "admin")]:
                db.execute("INSERT INTO users(id,name,email,password_hash,role) VALUES(?,?,?,?,?)",
                           (uid, "Fan " + str(uid), f"private{uid}@example.com", "unused", role))
                token = jwt.encode({"sub": str(uid), "exp": int(time()) + 600}, key, algorithm="HS256")
                self.auth[uid] = {"Authorization": "Bearer " + token}
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.stop)

    def stop(self):
        self.client.__exit__(None, None, None)

    def restart(self):
        self.stop()
        self.client = TestClient(app)
        self.client.__enter__()

    def pick(self, uid=1, innings=1, over=1, bucket="0-5", **extras):
        data = {"innings": innings, "over": over, "bucket": bucket, **extras}
        return self.client.post(POST, json=data, headers=self.auth.get(uid, {}))

    def me(self, uid=1):
        return self.client.get(MINE, headers=self.auth[uid]).json()["predictions"]

    def board(self):
        return self.client.get(BOARD).json()

    def deliver(self, *outcomes):
        for outcome in outcomes:
            with patch("main.next_ball", side_effect=lambda last: next_ball(last, outcome)):
                result = self.client.post(BASE + "/simulate", headers=self.auth[3])
            self.assertEqual(result.status_code, 200)
        return result.json()

    def test_success_and_real_aggregate_votes(self):
        self.deliver(0)
        r = self.pick(over=2)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["status"], "pending")
        self.assertEqual(self.board()["votes"], {"0-5": 1, "6-10": 0, "11+": 0})

    def test_missing_jwt(self):
        self.assertEqual(self.pick(uid=0).status_code, 401)
        self.assertEqual(self.client.get(MINE).status_code, 401)

    def test_invalid_jwt(self):
        self.auth[0] = {"Authorization": "Bearer invalid"}
        self.assertEqual(self.pick(uid=0).status_code, 401)

    def test_invalid_bucket(self):
        for b in ["invalid", "0–5", "11", 5]:
            self.assertEqual(self.pick(bucket=b).status_code, 422)

    def test_invalid_innings(self):
        for n in [0, 3, True, "1"]:
            self.assertEqual(self.pick(innings=n).status_code, 422)

    def test_invalid_over(self):
        for n in [0, 6, 1.3, "2"]:
            self.assertEqual(self.pick(over=n).status_code, 422)

    def test_unknown_match(self):
        data = dict(innings=1, over=1, bucket="0-5")
        self.assertEqual(self.client.post(POST.replace("demo", "x"), json=data,
                                          headers=self.auth[1]).status_code, 404)
        self.assertEqual(self.client.get(BOARD.replace("demo", "x")).status_code, 404)
        self.assertEqual(self.client.get(MINE.replace("demo", "x"), headers=self.auth[1]).status_code, 404)

    def test_reject_identity_points_and_game(self):
        for field in ("user_id", "points", "game"):
            self.assertEqual(self.pick(**{field: 2}).status_code, 422)
        self.assertFalse(self.me())

    def test_duplicate(self):
        self.assertEqual(self.pick().status_code, 201)
        self.assertEqual(self.pick(bucket="11+").status_code, 409)
        self.assertEqual(len(self.me()), 1)

    def test_concurrent_duplicate(self):
        gate = Barrier(2)
        def vote(bucket):
            gate.wait(timeout=10)
            return self.pick(bucket=bucket).status_code
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(vote, ["0-5", "11+"])), [201, 409])
        self.assertEqual(len(self.me()), 1)

    def test_late_and_future(self):
        self.deliver(*([1]*6))
        self.assertEqual(self.pick().status_code, 409)
        self.assertEqual(self.pick(over=3).status_code, 409)
        self.assertEqual(self.pick(innings=2).status_code, 409)
        self.assertEqual(self.pick(over=2).status_code, 201)

    def test_lock_first_delivery(self):
        self.deliver(1)
        self.assertEqual(self.pick().status_code, 409)
        self.assertEqual(self.pick(over=2).status_code, 201)

    def test_lock_first_wide(self):
        self.assertEqual(self.deliver("Wd")["legal"], 0)
        self.assertEqual(self.pick().status_code, 409)

    def test_lock_first_no_ball(self):
        self.deliver(*([1]*6), "Nb")
        self.assertEqual(self.pick(over=2).status_code, 409)
        self.assertEqual(self.pick(over=3).status_code, 201)

    def test_extras_without_cumulative_score(self):
        self.deliver(*([4]*6))
        self.pick(over=2, bucket="6-10")
        self.deliver("Wd","Nb",4,0,0,0,0,0)
        result = self.me()[0]
        self.assertEqual((result["actual_runs"], result["points"]), (6, 10))

    def test_only_six_legal_balls_complete(self):
        self.pick()
        self.deliver(1,1,1,"Wd","Nb",0,"W")
        self.assertEqual(self.me()[0]["status"], "pending")
        self.deliver(0)
        self.assertEqual(self.me()[0]["status"], "scored")

    def test_admin_triggered_settlement(self):
        for user, bucket in enumerate(BUCKETS,1):
            self.pick(uid=user, bucket=bucket)
        self.deliver(6,6,0,0,0,0)
        self.assertEqual([self.me(i)[0]["points"] for i in [1,2,3]], [0,3,10])

    def test_no_rescoring(self):
        self.pick()
        self.deliver(*([0]*6))
        before = self.me()
        with closing(sqlite3.connect(self.path)) as db, db:
            settle(db, (1,1,1), 45)
            settle(db, (1,1,1), None)
        self.assertEqual(self.me(), before)
        self.assertEqual(self.board()["leaderboard"][0]["points"], 10)

    def test_ranking_and_totals(self):
        self.pick()
        self.pick(2, bucket="6-10")
        self.deliver(*([1]*6))
        self.pick(2, over=2, bucket="11+")
        self.deliver(*([1]*6))
        rows = self.board()["leaderboard"]
        self.assertEqual([r["points"] for r in rows], [13,3])
        self.assertEqual((rows[0]["total_predictions"],rows[0]["correct"]), (2,1))
        self.assertEqual(set(rows[0]), {"name","user_id","rank","total_predictions","correct","points"})

    def test_tie_break(self):
        self.pick(2)
        self.pick(1)
        self.deliver(*([0]*6))
        self.assertEqual([r["user_id"] for r in self.board()["leaderboard"]], [1,2])

    def test_empty_board(self):
        self.assertEqual(self.board()["leaderboard"], [])

    def test_history(self):
        self.pick()
        self.deliver(*([0]*6))
        self.pick(over=2)
        self.assertEqual([r["status"] for r in self.me()], ["pending", "scored"])

    def test_private_history(self):
        self.pick(2)
        self.assertEqual(self.me(), [])
        r = self.client.get(MINE+"?user_id=2",headers=self.auth[1])
        self.assertEqual(r.json()["predictions"], [])

    def test_innings_change(self):
        self.pick(bucket="6-10")
        self.deliver(*([1]*25))
        self.assertEqual(self.pick(innings=2).status_code, 201)
        self.deliver(*([1]*5), *([0]*6))
        self.assertEqual(self.board()["leaderboard"][0]["points"], 20)

    def test_game_rollover(self):
        self.pick()
        self.deliver(*([1]*30), *([0]*25))
        self.assertEqual(self.pick().json()["game"], 2)
        self.deliver(*([0]*5), 1)
        self.assertEqual(self.board()["game"], 2)
        self.assertEqual(self.board()["leaderboard"], [])
        self.assertEqual([r["game"] for r in self.me()], [2,1])
        self.assertEqual(self.pick().status_code, 409)

    def test_restart(self):
        self.pick()
        self.deliver(*([1]*6))
        self.pick(over=2)
        before = self.me()
        self.restart()
        self.assertEqual(self.me(), before)
        self.assertEqual(self.pick(over=2).status_code, 409)

    def test_recover_unsettled(self):
        self.pick()
        self.deliver(*([1]*6))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE predictions SET status='pending', actual_runs=NULL, points=0, scored_at=NULL")
        self.restart()
        self.assertEqual(self.me()[0]["points"], 3)
        self.assertEqual(self.me()[0]["actual_runs"], 6)

    def test_incomplete_chase_voids_future_and_partial(self):
        self.deliver(*([0]*30))
        self.pick(innings=2)
        self.deliver(0)
        self.pick(innings=2,over=2)
        self.deliver("Wd")
        self.assertEqual([r["status"] for r in self.me()], ["void", "void"])
        self.assertFalse(self.board()["leaderboard"])
        self.assertEqual(self.pick().json()["game"],2)

    def test_early_wickets_void(self):
        self.deliver(*(["W"]*6))
        self.pick(over=2)
        self.deliver(*(["W"]*4))
        self.assertEqual(self.me()[0]["status"], "void")
        self.assertEqual(self.pick(innings=2).status_code, 201)

    def test_live_leaderboard(self):
        self.pick()
        self.deliver(*([1]*5))
        with self.client.websocket_connect("/ws?matchId=demo&since=5") as ws:
            self.deliver(1)
            self.assertEqual(ws.receive_json()["seq"],6)
            event = ws.receive_json()
            self.assertEqual(event["type"],"leaderboard")
            self.assertNotIn("seq", event)
            self.assertEqual(event["leaderboard"],self.board()["leaderboard"])
            self.assertNotIn("private1@",str(event))

    def test_replay_order_around_leaderboard(self):
        self.pick()
        self.deliver(*([1]*6))
        with self.client.websocket_connect("/ws?matchId=demo&since=2") as ws:
            self.deliver(1,2)
            events = [ws.receive_json() for _ in range(7)]
            self.assertEqual([e["seq"] for e in events if e["type"]=="ball"],[3,4,5,6,7,8])
            self.assertEqual(events[5]["type"], "leaderboard")
