"""Local accounts for MediScan AI (Aurora Pro 5).

Local-only: accounts live in the same SQLite database as the reports
(see modules.database). No cloud, no email, nothing leaves the computer.

Passwords are stored as PBKDF2-HMAC-SHA256 hashes (100,000 iterations)
with a per-user random salt, using the standard library only. A
password cannot be recovered — if it is forgotten, the user creates a
new account (the app says so in the login box and in About).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

import modules.database as db

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MIN_PASSWORD_LEN = 6


def _hash_password(password: str, salt_hex: str) -> str:
    """PBKDF2-HMAC-SHA256, 100k iterations, hex output."""
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000
    ).hex()


def register_user(name: str, email: str, password: str, confirm: str):
    """Create a local account.

    Returns (True, user_dict) on success or (False, error_message).
    ``user_dict`` is {"id": int, "name": str, "email": str}.
    Never raises for bad input — every problem is a plain message.
    """
    db.init_db()
    name = (name or "").strip()
    email = (email or "").strip().lower()
    if not name:
        return False, "Please enter your name."
    if not _EMAIL_RE.match(email):
        return False, "That email address does not look right. Please check it."
    if len(password or "") < _MIN_PASSWORD_LEN:
        return False, "Password must be at least 6 characters."
    if password != confirm:
        return False, "The two passwords do not match."
    salt = secrets.token_hex(16)
    password_hash = _hash_password(password, salt)
    try:
        with db.sqlite3.connect(db.DB_PATH) as conn:
            cur = conn.execute(
                "INSERT INTO users(name, email, password_hash, salt) VALUES (?, ?, ?, ?)",
                (name, email, password_hash, salt),
            )
            user_id = cur.lastrowid
    except db.sqlite3.IntegrityError:
        return False, "An account with that email already exists. Log in instead."
    return True, {"id": user_id, "name": name, "email": email}


def authenticate(email: str, password: str):
    """Check an email + password. Returns the user dict or None.

    Wrong credentials return None (never a crash, never a hint about
    whether the email exists). The hash comparison is constant-time.
    """
    db.init_db()
    email = (email or "").strip().lower()
    if not email or not password:
        return None
    with db.sqlite3.connect(db.DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash, salt FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    if not row:
        return None
    user_id, name, email_out, password_hash, salt = row
    try:
        candidate = _hash_password(password, salt)
    except (ValueError, TypeError):
        return None
    if not hmac.compare_digest(candidate, password_hash):
        return None
    return {"id": user_id, "name": name, "email": email_out}


def get_user(user_id: int):
    """Look up one user by id; None when there is no such account."""
    db.init_db()
    with db.sqlite3.connect(db.DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    if not row:
        return None
    return {"id": row[0], "name": row[1], "email": row[2]}
