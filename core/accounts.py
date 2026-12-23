"""
PhysioLens — Local Account System
===================================
A professional sign-in flow that runs 100% locally:

  * Guest mode   — "Try without login": full measurement, nothing
                   is attached to a profile; sessions are stored
                   under the owner name "guest".
  * Accounts     — register / login with a password hashed using
                   PBKDF2-HMAC-SHA256 (600k iterations, per-user
                   salt) in a local SQLite database
                   (data/physiolens.db). No server, no cloud,
                   no password ever leaves the machine.

The same store backs both entry points: main.py asks on the
console at startup; dashboard.py renders the same flow in the
browser. Sessions and reports record their owner so history can
be filtered per user.
"""

import hashlib
import os
import re
import secrets
import sqlite3
import time

_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data", "physiolens.db",
)

GUEST = "guest"
_ITERATIONS = 600_000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _connect():
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(_DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username      TEXT PRIMARY KEY,
            display_name  TEXT NOT NULL,
            email         TEXT NOT NULL,
            pw_hash       TEXT NOT NULL,
            pw_salt       TEXT NOT NULL,
            created_at    REAL NOT NULL
        )
        """
    )
    return conn


def _hash(password: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"),
        bytes.fromhex(salt_hex), _ITERATIONS,
    ).hex()


def register(username: str, display_name: str, email: str, password: str):
    """
    Create an account. Returns (True, username) or (False, error).
    Usernames are stored lower-cased; minimum password length 8.
    """
    username = (username or "").strip().lower()
    display_name = (display_name or "").strip()
    email = (email or "").strip()

    if not re.fullmatch(r"[a-z0-9_.\-]{3,24}", username):
        return False, "Username: 3–24 chars, letters/digits/_ . - only."
    if not display_name:
        return False, "Please enter your name."
    if not _EMAIL_RE.match(email):
        return False, "Please enter a valid email address."
    if len(password or "") < 8:
        return False, "Password must be at least 8 characters."

    salt = secrets.token_hex(16)
    conn = _connect()
    try:
        if conn.execute("SELECT 1 FROM users WHERE username = ?",
                        (username,)).fetchone():
            return False, "That username is already taken."
        conn.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
            (username, display_name, email, _hash(password, salt),
             salt, time.time()),
        )
        conn.commit()
        return True, username
    finally:
        conn.close()


def authenticate(username: str, password: str):
    """
    Verify credentials. Returns (True, user_dict) or (False, error).
    Uses a constant-time comparison of the derived hash.
    """
    username = (username or "").strip().lower()
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT username, display_name, email, pw_hash, pw_salt "
            "FROM users WHERE username = ?", (username,),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return False, "No account with that username."
    candidate = _hash(password or "", row[4])
    if not secrets.compare_digest(candidate, row[3]):
        return False, "Incorrect password."
    return True, {"username": row[0], "display_name": row[1], "email": row[2]}


def guest_user() -> dict:
    """The built-in guest identity used by 'Try without login'."""
    return {"username": GUEST, "display_name": "Guest", "email": ""}
