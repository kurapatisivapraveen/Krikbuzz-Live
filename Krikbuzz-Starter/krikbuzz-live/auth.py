"""Account routes, reusable permissions and private local setup commands."""
import argparse
import asyncio
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from dotenv import dotenv_values
from safety import local_block
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
ALGORITHM = "HS256"
TOKEN_LIFETIME = timedelta(hours=1)
hasher = PasswordHasher()
bearer = HTTPBearer(auto_error=False, bearerFormat="JWT")
router = APIRouter(prefix="/api/auth", tags=["Accounts"])


def setting(name):
    if name in os.environ:
        return os.environ[name]
    return dotenv_values(ENV_FILE, interpolate=False).get(name) or ""


def jwt_secret():
    value = setting("JWT_SECRET").strip()
    if len(value.encode()) < 32:
        raise RuntimeError(
            "JWT_SECRET is missing or too short. Run python auth.py init-env once "
            "or set JWT_SECRET to at least 32 random bytes in your environment."
        )
    return value


def database_path():
    return setting("DB_PATH") or str(ROOT / "demo.db")


def ensure_users(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'fan' CHECK(role IN ('fan','admin')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=320)
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        try:
            address = validate_email(value.strip(), check_deliverability=False)
        except EmailNotValidError:
            raise ValueError("Enter a valid email address.") from None
        return address.normalized.casefold()


class Signup(Login):
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if not value or not value.isprintable() or local_block(value):
            raise ValueError("Enter a display name.")
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        password = value.get_secret_value()
        if len(password) < 8 or not password.strip():
            raise ValueError("Use 8 to 128 characters for the password.")
        return value


class PublicUser(BaseModel):
    id: int
    name: str
    email: str
    role: str


class Session(BaseModel):
    token: str
    user: PublicUser


def find_user(db, user_id):
    row = db.execute("SELECT id,name,email,role FROM users WHERE id=?", (user_id,)).fetchone()
    return PublicUser(id=row[0], name=row[1], email=row[2], role=row[3]) if row else None


def insert_user(db, data, password_hash, role="fan"):
    # Signup never passes a role. Only the local command can request admin.
    with db:
        result = db.execute(
            "INSERT INTO users(name,email,password_hash,role) VALUES (?,?,?,?)",
            (data.name, data.email, password_hash, role),
        )
    return find_user(db, result.lastrowid)


async def setup_auth(app):
    app.state.jwt_key = jwt_secret()
    # Limit simultaneous Argon2 memory use. SQLite stays on the event-loop thread.
    app.state.hash_slots = asyncio.Semaphore(2)
    app.state.dummy_hash = await asyncio.to_thread(hasher.hash, secrets.token_urlsafe(32))


def make_session(request, user):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user.id), "iat": now, "exp": now + TOKEN_LIFETIME},
        request.app.state.jwt_key, algorithm=ALGORITHM,
    )
    return Session(token=token, user=user)


def unauthorized(detail="Please sign in again."):
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    if credentials is None:
        raise unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials, request.app.state.jwt_key,
            algorithms=[ALGORITHM], options={"require": ["sub", "exp"]},
        )
        user_id = int(claims["sub"])
        if not 0 < user_id <= 2**63 - 1:
            raise ValueError
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise unauthorized() from None
    # A role change in the database takes effect on the next request.
    user = find_user(request.app.state.db, user_id)
    if not user:
        raise unauthorized()
    return user


async def require_admin(user: PublicUser = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(403, "Admin access required.")
    return user


@router.post("/signup", response_model=Session, status_code=201)
async def signup(data: Signup, request: Request):
    state = request.app.state
    async with state.hash_slots:
        encoded = await asyncio.to_thread(hasher.hash, data.password.get_secret_value())
    try:
        user = insert_user(state.db, data, encoded)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This email is already registered.") from None
    return make_session(request, user)


@router.post("/login", response_model=Session)
async def login(data: Login, request: Request):
    state = request.app.state
    row = state.db.execute(
        "SELECT id,password_hash FROM users WHERE email=?", (data.email,)
    ).fetchone()
    # Also do a password verification for an unknown email.
    encoded = row[1] if row else state.dummy_hash
    async with state.hash_slots:
        try:
            valid = await asyncio.to_thread(hasher.verify, encoded, data.password.get_secret_value())
        except (VerificationError, InvalidHashError):
            valid = False
    if not row or not valid:
        raise unauthorized("Incorrect email or password.")
    return make_session(request, find_user(state.db, row[0]))


@router.get("/me", response_model=PublicUser)
async def me(user: PublicUser = Depends(get_current_user)):
    return user


def create_admin():
    name = input("Admin display name: ")
    email = input("Admin email: ")
    password = getpass("New password (8–128 characters): ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    try:
        data = Signup(name=name, email=email, password=password)
    except ValidationError:
        raise SystemExit("Check the display name, email and password length.") from None
    with closing(sqlite3.connect(database_path())) as db:
        ensure_users(db)
        try:
            insert_user(db, data, hasher.hash(password), role="admin")
        except sqlite3.IntegrityError:
            raise SystemExit("Email already registered. No account was changed.") from None
    print("Admin created. Sign in using the normal login form.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Private Krikbuzz setup")
    parser.add_argument("command", choices=["init-env", "create-admin"])
    if parser.parse_args().command == "create-admin":
        create_admin()
    else:
        try:
            with ENV_FILE.open("x", encoding="utf-8") as output:
                output.write("JWT_SECRET=" + secrets.token_urlsafe(48) + "\n")
            print("Created a private .env. Keep this file out of Git.")
        except FileExistsError:
            raise SystemExit("Existing .env left untouched. Check JWT_SECRET if startup fails.")
