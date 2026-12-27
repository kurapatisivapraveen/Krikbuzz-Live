"""End-to-end fan chat tests. The network boundary is mocked for provider checks."""
import asyncio
import json
import os
import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event
from time import time
from unittest.mock import patch

import httpx
import jwt
from fastapi.testclient import TestClient

from auth import ensure_users
from main import app

CHAT = "/api/matches/demo/chat"
SOCKET = "/ws?matchId=demo&since=0"


async def manual_clock(application):
    await asyncio.Event().wait()


class ChatTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = str(Path(directory) / "chat.db")
        key = secrets.token_urlsafe(48)
        self.enterContext(patch.dict(os.environ, JWT_SECRET=key, DB_PATH=self.path, GEMINI_API_KEY="", OPENROUTER_API_KEY="", GROQ_API_KEY=""))
        self.enterContext(patch("main.simulate", manual_clock))
        self.headers = {}
        with closing(sqlite3.connect(self.path)) as db, db:
            ensure_users(db)
            for uid, name in [(1, "Siva"), (2, "private@example.com"), (3, "Admin")]:
                db.execute("INSERT INTO users(id,name,email,password_hash,role) VALUES(?,?,?,?,?)",
                           (uid, name, f"private{uid}@example.com", "unused", "admin" if uid == 3 else "fan"))
                token = jwt.encode({"sub": str(uid), "exp": int(time()) + 300}, key, algorithm="HS256")
                self.headers[uid] = {"Authorization": "Bearer " + token}
        self.client = TestClient(app)
        self.client.__enter__()
        self.addCleanup(self.stop)

    def stop(self):
        self.client.__exit__(None, None, None)

    def restart(self):
        self.stop()
        self.client = TestClient(app)
        self.client.__enter__()

    def send(self, text="Great shot!", uid=1):
        return self.client.post(CHAT, json={"text": text}, headers=self.headers.get(uid, {}))

    def messages(self):
        return self.client.get(CHAT).json()["messages"]

    def mock_groq(self, handler):
        # Exercise the real HTTP request builder and parser without a real API key.
        self.fake_key = secrets.token_hex(25)
        os.environ["GROQ_API_KEY"] = self.fake_key
        self.restart()
        self.enterContext(patch.object(app.state.moderator.client, "post", side_effect=handler))

    @staticmethod
    def answer(block):
        return httpx.Response(200, request=httpx.Request("POST", "https://example.invalid"),
                              json={"choices": [{"finish_reason": "stop",
                                                 "message": {"content": json.dumps({"block": block})}}]})

    def test_guest_can_read_but_not_post(self):
        self.assertEqual(self.client.get(CHAT).json(), {"messages": [], "moderation": "local"})
        self.assertEqual(self.send(uid=0).status_code, 401)
        self.assertEqual(self.client.post(CHAT, json={"text": "ok"},
                                         headers={"Authorization": "Bearer invalid"}).status_code, 401)

    def test_unknown_match(self):
        url = CHAT.replace("demo", "other")
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, json={"text": "ok"}, headers=self.headers[1]).status_code, 404)

    def test_bad_input_and_spoofing(self):
        for body in [{}, {"text": 5}, {"text": "  "}, {"text": "\u200b"}, {"text": "abc\ndef"},
                     {"text": "x" * 241}, {"text": "ok", "user_id": 3}, {"text": "ok", "name": "Admin"}]:
            result = self.client.post(CHAT, json=body, headers=self.headers[1])
            self.assertEqual(result.status_code, 422, body)
        self.assertEqual(self.messages(), [])

    def test_trim_unicode_and_no_account_details(self):
        response = self.send("  అద్భుతం 🏏  ", 2)
        self.assertEqual(response.status_code, 201)
        saved = response.json()
        self.assertEqual(saved["text"], "అద్భుతం 🏏")
        self.assertEqual(saved["name"], "Fan")
        self.assertEqual(set(saved), {"id", "matchId", "user_id", "name", "text", "createdAtMs"})
        self.assertEqual(self.messages(), [saved])
        self.assertEqual(self.send("x" * 240).status_code, 201)

    def test_local_rejection_never_stored_or_broadcast(self):
        with self.client.websocket_connect(SOCKET) as socket:
            for text in ["You IDIOT", "moron", "i hate you", "go die", "k1ll yourself", "f\u200buck"]:
                self.assertEqual(self.send(text).status_code, 422, text)
            self.assertEqual(self.messages(), [])
            self.send("Killer shot in the death overs")
            self.assertEqual(socket.receive_json()["text"], "Killer shot in the death overs")

    def test_sliding_window_is_per_account(self):
        with patch("chat.time", return_value=100):
            for i in range(5):
                self.assertEqual(self.send(str(i)).status_code, 201)
        with patch("chat.time", return_value=109.8):
            rejected = self.send()
            self.assertEqual(rejected.status_code, 429)
            self.assertEqual(rejected.headers["Retry-After"], "1")
            self.assertEqual(self.send(uid=2).status_code, 201)
        with patch("chat.time", return_value=110):
            self.assertEqual(self.send().status_code, 201)

    def test_concurrent_sends_cannot_break_limit(self):
        with ThreadPoolExecutor(max_workers=10) as pool:
            codes = list(pool.map(lambda i: self.send(str(i)).status_code, range(10)))
        self.assertEqual(sorted(codes), [201] * 5 + [429] * 5)
        self.assertEqual(len(self.messages()), 5)

    def test_restart_retains_history_and_limit(self):
        for _ in range(5):
            self.send()
        saved = self.messages()
        self.restart()
        self.assertEqual(self.messages(), saved)
        self.assertEqual(self.send().status_code, 429)

    def test_last_100_ascending_only_for_this_match(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("INSERT INTO chat_messages(match_id,user_id,text,created_at) VALUES(?,1,?,1)",
                           [("demo", str(i)) for i in range(105)] + [("other", "private room")])
        self.assertEqual([m["text"] for m in self.messages()], [str(i) for i in range(5, 105)])

    def test_chat_between_balls_keeps_replay_contiguous(self):
        def ball():
            return self.client.post("/api/matches/demo/simulate", headers=self.headers[3]).json()
        first = ball()
        with self.client.websocket_connect(SOCKET) as a, self.client.websocket_connect(SOCKET) as b:
            saved = self.send().json()
            second = ball()
            for socket in [a, b]:
                self.assertEqual(socket.receive_json(), first)
                self.assertEqual(socket.receive_json(), {"type": "chat", **saved})
                self.assertEqual(socket.receive_json(), second)
        with self.client.websocket_connect(SOCKET[:-1] + "1") as resumed:
            self.assertEqual(resumed.receive_json()["seq"], 2)
        self.assertEqual(self.messages(), [saved])

    def test_groq_allows_and_sends_no_account_metadata(self):
        def responder(url, headers, json):
            self.assertEqual(headers, {"Authorization": "Bearer " + self.fake_key})
            self.assertEqual(json["messages"][-1], {"role": "user", "content": "Great shot!"})
            self.assertNotIn("Siva", str(json))
            self.assertNotIn("@example", str(json))
            return self.answer(False)
        self.mock_groq(responder)
        self.assertEqual(self.send().status_code, 201)
        self.assertEqual(self.client.get(CHAT).json()["moderation"], "groq")
        self.assertEqual(len(self.messages()), 1)

    def test_groq_blocks_abuse_beyond_local_list(self):
        self.mock_groq(lambda *a, **kw: self.answer(True))
        self.assertEqual(self.send("Nobody wants you around").status_code, 422)
        self.assertEqual(self.messages(), [])

    def test_groq_malformed_timeout_and_quota_fail_closed(self):
        quota = httpx.Response(429, request=httpx.Request("POST", "https://example.invalid"))
        self.mock_groq([self.answer("false"), self.answer(None), quota,
                        httpx.ReadTimeout("provider"), TimeoutError(), self.answer(False)])
        for _ in range(5):
            app.state.moderator.cooldown.clear()
            result = self.send()
            self.assertEqual(result.status_code, 503)
            self.assertNotIn(self.fake_key, result.text)
        self.assertEqual(self.messages(), [])
        app.state.moderator.cooldown.clear()
        self.assertEqual(self.send().status_code, 201)

    def test_slow_moderation_does_not_delay_ball(self):
        waiting, release = Event(), Event()

        async def slow(*args, **kwargs):
            waiting.set()
            await asyncio.to_thread(release.wait, 4)
            return self.answer(False)

        self.mock_groq(slow)
        with self.client.websocket_connect(SOCKET) as ws, ThreadPoolExecutor(1) as pool:
            pending = pool.submit(self.send)
            try:
                self.assertTrue(waiting.wait(2))
                self.assertEqual(self.messages(), [])
                self.client.post("/api/matches/demo/simulate", headers=self.headers[3])
                self.assertEqual(ws.receive_json()["type"], "ball")
                self.assertFalse(pending.done())
            finally:
                release.set()
            self.assertEqual(pending.result().status_code, 201)
