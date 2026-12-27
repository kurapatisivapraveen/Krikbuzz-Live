"""Deterministic provider failure and batch coverage tests; no live keys."""
import asyncio
import json
import os
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

import match_ai
from cricket import next_ball
from moderation import Moderator, FORMAT, POLICY


def response(status=200, body=None, headers=None):
    return httpx.Response(status, request=httpx.Request("POST", "https://example.invalid"),
                          headers=headers, json={"choices": [{"finish_reason": "stop",
                                                              "message": {"content": json.dumps(body)}}]})


class ProviderFallback(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY="fake-gemini", GROQ_API_KEY="fake-groq",
                                     OPENROUTER_API_KEY="fake-router", AI_COMMENTARY_BATCH_SIZE="6"))
        self.provider = Moderator()
        self.addAsyncCleanup(self.provider.close)
        self.post = self.enterContext(patch.object(self.provider.client, "post", new_callable=AsyncMock))

    async def test_429_503_switch_and_cooldown(self):
        self.post.side_effect = [response(429, headers={"Retry-After":"90"}), response(503),
                                 response(body={"block":False}), response(body={"block":True})]
        self.assertFalse(await self.provider.ai_block("Great shot"))
        self.assertEqual(self.provider.source, "openrouter")
        self.assertTrue(await self.provider.ai_block("A test insult"))
        hosts = [c.args[0] for c in self.post.await_args_list]
        self.assertIn("googleapis.com", hosts[0])
        self.assertIn("groq.com", hosts[1])
        self.assertIn("openrouter.ai", hosts[2])
        self.assertEqual(hosts[2], hosts[3])

    async def test_invalid_key_and_timeout_switch(self):
        self.post.side_effect = [response(401), httpx.ReadTimeout("test"), response(body={"block":False})]
        self.assertFalse(await self.provider.ai_block("Hello"))
        self.assertEqual(self.provider.source, "openrouter")

    async def test_bad_request_not_retried(self):
        self.post.return_value = response(400)
        with self.assertRaises(httpx.HTTPStatusError):
            await self.provider.complete(POLICY, "hello", FORMAT)
        self.assertEqual(self.post.await_count, 1)

    async def test_all_overloaded_chat_remains_private(self):
        self.post.side_effect = [response(429)] * 3
        with self.assertRaises(HTTPException) as exc:
            await self.provider.check("Hello")
        self.assertEqual(exc.exception.status_code, 503)
        self.assertEqual(self.post.await_count, 3)

    async def test_invented_answer_falls_back_and_reports_real_provider(self):
        rows = [next_ball(None,4)]
        self.post.side_effect = [response(body={"line":"999 runs"}), response(body={"line":"This match — Kiran leads with 4 runs."})]
        answer, source = await match_ai.answer(self.provider, "top scorer", rows)
        self.assertEqual(source, "groq")
        self.assertIn("4 runs", answer)

    async def test_missing_keys_skipped(self):
        with patch.dict(os.environ, GEMINI_API_KEY="", GROQ_API_KEY="", OPENROUTER_API_KEY="fake-router"):
            other = Moderator()
            self.addAsyncCleanup(other.close)
            self.assertEqual([p[0] for p in other.providers], ["openrouter"])

    async def test_six_separate_lines_in_one_request(self):
        events = []
        with closing(sqlite3.connect(":memory:")) as db:
            c = match_ai.Commentator(db, self.provider, events.append)
            rows = []
            for _ in range(6):
                rows.append(next_ball(rows[-1] if rows else None, 4))
            self.post.return_value = response(body={str(b["seq"]): 0 for b in rows})
            for ball in rows:
                c.submit(ball)
            await asyncio.gather(*c.tasks)
            self.assertEqual(self.post.await_count,1)
            self.assertEqual([e["ballSeq"] for e in events], [b["seq"] for b in rows])
            self.assertTrue(all(e["source"] == "gemini" for e in events))
            self.assertTrue(all(f"{b['runs']}/{b['wickets']}" in e["line"] for b,e in zip(rows, events)))
            self.assertEqual(len(c.recent(0)), 6)
            await c.close()
