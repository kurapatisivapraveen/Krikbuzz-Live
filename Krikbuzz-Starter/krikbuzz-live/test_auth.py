"""Integration tests use a fresh temporary database and generated credentials."""
import os
import secrets
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from time import time
from unittest.mock import patch

import jwt
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

import auth
from main import app

SIMULATE = "/api/matches/demo/simulate"
ME = "/api/auth/me"


def headers(token):
    return {"Authorization": "Bearer " + token}


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = str(Path(folder.name) / "accounts.db")
        cls.key = secrets.token_urlsafe(48)
        env = patch.dict(os.environ, DB_PATH=cls.path, JWT_SECRET=cls.key, GEMINI_API_KEY="", OPENROUTER_API_KEY="", GROQ_API_KEY="")
        env.start()
        cls.addClassCleanup(env.stop)
        cls.client = TestClient(app).__enter__()
        cls.addClassCleanup(cls.client.__exit__, None, None, None)

    def setUp(self):
        self.email = secrets.token_hex(8) + "@example.com"
        self.password = secrets.token_urlsafe(16)
        self.form = dict(name="Ravi", email=self.email, password=self.password)

    def signup(self, **fields):
        return self.client.post("/api/auth/signup", json={**self.form, **fields})

    def login(self, **fields):
        data = {"email": self.email, "password": self.password, **fields}
        return self.client.post("/api/auth/login", json=data)

    def make_admin(self):
        with patch("builtins.input", side_effect=["Manager", self.email]), \
             patch("auth.getpass", return_value=self.password), patch("builtins.print"):
            auth.create_admin()
        return self.login().json()

    def test_signup_contract_and_argon2(self):
        response = self.signup()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(set(data), {"token", "user"})
        self.assertEqual(set(data["user"]), {"id", "name", "email", "role"})
        self.assertEqual(data["user"]["role"], "fan")
        with closing(sqlite3.connect(self.path)) as db:
            encoded, created = db.execute(
                "SELECT password_hash,created_at FROM users WHERE email=?", (self.email,)
            ).fetchone()
            self.assertTrue(created)
            self.assertTrue(PasswordHasher().verify(encoded, self.password))

    def test_duplicate_and_unique_constraint(self):
        self.signup()
        self.assertEqual(self.signup(email=self.email.upper()).status_code, 409)
        with closing(sqlite3.connect(self.path)) as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO users(name,email,password_hash) SELECT name,email,password_hash "
                       "FROM users WHERE email=?", (self.email,))

    def test_normalization(self):
        user = self.signup(email=" "+self.email.upper()+" ", name="  Ravi ").json()["user"]
        self.assertEqual(user["email"], self.email)
        self.assertEqual(user["name"], "Ravi")
        self.assertEqual(self.login(email=self.email.upper()).json()["user"], user)

    def test_login(self):
        user = self.signup().json()["user"]
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"], user)
        self.assertTrue(response.json()["token"])

    def test_bad_login_is_generic(self):
        unknown = self.login()
        self.signup()
        wrong = self.login(password=secrets.token_urlsafe(18))
        self.assertEqual((unknown.status_code, wrong.status_code), (401, 401))
        self.assertEqual(unknown.json(), wrong.json())

    def test_signed_token(self):
        data = self.signup().json()
        claims = jwt.decode(data["token"], self.key, algorithms=["HS256"])
        self.assertEqual(claims["sub"], str(data["user"]["id"]))
        self.assertGreater(claims["exp"], time())

    def test_missing_bearer(self):
        self.assertEqual(self.client.get(ME).status_code, 401)
        self.assertEqual(self.client.post(SIMULATE).status_code, 401)

    def test_invalid_bearer(self):
        token = self.signup().json()["token"]
        signature = token.split(".")[-1]
        altered = token.rsplit(".", 1)[0] + "." + ("B" if signature[0] == "A" else "A") + signature[1:]
        for value in ("invalid", altered):
            self.assertEqual(self.client.get(ME, headers=headers(value)).status_code, 401)
            self.assertEqual(self.client.post(SIMULATE, headers=headers(value)).status_code, 401)

    def test_expiration_required(self):
        uid = self.signup().json()["user"]["id"]
        for fields in [{}, {"exp": int(time()) - 60}]:
            token = jwt.encode({"sub": str(uid), **fields}, self.key, algorithm="HS256")
            self.assertEqual(self.client.get(ME, headers=headers(token)).status_code, 401)
            self.assertEqual(self.client.post(SIMULATE, headers=headers(token)).status_code, 401)

    def test_fan_forbidden(self):
        token = self.signup().json()["token"]
        self.assertEqual(self.client.post(SIMULATE, headers=headers(token)).status_code, 403)

    def test_private_admin_can_advance_and_broadcast(self):
        data = self.make_admin()
        self.assertEqual(data["user"]["role"], "admin")
        seq = self.client.get("/api/matches").json()[0]["latest"]["seq"]
        with self.client.websocket_connect(f"/ws?matchId=demo&since={seq}") as ws:
            result = self.client.post(SIMULATE, headers=headers(data["token"]))
            self.assertEqual(result.status_code, 200)
            event = ws.receive_json()
            while event["seq"] < result.json()["seq"]:
                event = ws.receive_json()
            self.assertEqual(event, result.json())
            self.assertGreater(event["seq"], seq)
        saved = self.client.get(f"/api/matches/demo/balls?since={seq}").json()["balls"]
        self.assertEqual(saved.count(event), 1)

    def test_public_admin_signup_denied(self):
        for extra in [{"role": "admin"}, {"is_admin": True}, {"user": {"role": "admin"}}]:
            self.assertEqual(self.signup(**extra).status_code, 422)
        self.assertEqual(self.login().status_code, 401)

    def test_me_returns_public_identity(self):
        data = self.signup().json()
        response = self.client.get(ME, headers=headers(data["token"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), data["user"])

    def test_public_scoreboard_and_match(self):
        for path in ["/", "/api/health", "/api/matches", "/api/matches/demo/balls?since=0"]:
            self.assertEqual(self.client.get(path).status_code, 200)
        with self.client.websocket_connect("/ws?matchId=demo&since=0") as ws:
            self.assertEqual(ws.receive_json()["type"], "ball")

    def test_no_password_exposure(self):
        signup = self.signup()
        me = self.client.get(ME, headers=headers(signup.json()["token"]))
        for response in [signup, self.login(), me, self.signup(role="admin"),
                         self.signup(password_hash=self.password), self.signup(name=" ")]:
            for forbidden in (self.password, "password_hash", "$argon2"):
                self.assertNotIn(forbidden, response.text)

    def test_invalid_fields(self):
        for fields in (dict(name="  "), dict(email="oops"), dict(password="short"),
                       dict(password=" "*12), dict(password="x"*129)):
            self.assertEqual(self.signup(**fields).status_code, 422)

    def test_current_database_role_wins(self):
        data = self.make_admin()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE users SET role='fan' WHERE email=?", (self.email,))
        request_headers = headers(data["token"])
        self.assertEqual(self.client.get(ME, headers=request_headers).json()["role"], "fan")
        self.assertEqual(self.client.post(SIMULATE, headers=request_headers).status_code, 403)

    def test_cli_will_not_promote_existing_account(self):
        self.signup()
        with self.assertRaises(SystemExit):
            self.make_admin()
        self.assertEqual(self.login().json()["user"]["role"], "fan")

    def test_missing_configuration(self):
        with patch.dict(os.environ, JWT_SECRET=""), self.assertRaisesRegex(RuntimeError, "JWT_SECRET"):
            auth.jwt_secret()
