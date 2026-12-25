"""Accounts of the users website (port 8889): Discord username + a password made with /set password.

stdlib only. Saved in site_accounts.db (next to data.db). Only a salted PBKDF2 hash of the
password is stored, never the password itself. The file is in .gitignore and hidden from the
panel's file editor.

    set_password(user_id, username, password)   /set password
    verify(username, password) -> user_id|None  the website login
    version(user_id) -> str|None                changes every time the password changes, so all
                                                the old website sessions of that person end
"""
import base64
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time

from .config import BASE_DIR

DB_FILE = BASE_DIR / "site_accounts.db"
ITERATIONS = 240_000
MIN_LEN, MAX_LEN = 6, 100
_lock = threading.Lock()
_ready = False


def _connect() -> sqlite3.Connection:
    global _ready
    conn = sqlite3.connect(DB_FILE, timeout=5)
    if not _ready:
        conn.execute("CREATE TABLE IF NOT EXISTS accounts (user_id INTEGER PRIMARY KEY, username TEXT NOT NULL,"
                     " pw TEXT NOT NULL, ver TEXT NOT NULL, updated REAL NOT NULL)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS accounts_username ON accounts(username)")
        conn.commit()
        _ready = True
    return conn


def clean_username(name) -> str:
    return str(name or "").strip().lower()


def _hash(password: str, salt: bytes = None, iterations: int = ITERATIONS) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    b64 = lambda raw: base64.b64encode(raw).decode()
    return f"pbkdf2${iterations}${b64(salt)}${b64(digest)}"


def _check(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        expected = base64.b64decode(digest)
        got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.b64decode(salt), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got, expected)


_DUMMY = _hash("dummy-password-for-timing")      # a login with an unknown username costs the same time


def check_rules(password: str) -> None:
    if not MIN_LEN <= len(password) <= MAX_LEN:
        raise ValueError(f"الباسوورد من {MIN_LEN} إلى {MAX_LEN} حرف")


def set_password(user_id: int, username: str, password: str) -> None:
    check_rules(password)
    username = clean_username(username)
    if not username:
        raise ValueError("ما قدرت أعرف اليوزر نيم")
    pw = _hash(password)
    with _lock, _connect() as conn:
        # a Discord username is unique, so another row with it belongs to someone who renamed
        # since: that person has to run /set password again, then gets their new name
        conn.execute("UPDATE accounts SET username = username || '~' || user_id WHERE username = ? AND user_id != ?",
                     (username, user_id))
        conn.execute("INSERT INTO accounts (user_id, username, pw, ver, updated) VALUES (?,?,?,?,?)"
                     " ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, pw=excluded.pw,"
                     " ver=excluded.ver, updated=excluded.updated",
                     (user_id, username, pw, secrets.token_hex(8), time.time()))


def verify(username: str, password: str):
    """-> the user id when the username and password are right, else None."""
    username = clean_username(username)
    with _lock, _connect() as conn:
        row = conn.execute("SELECT user_id, pw FROM accounts WHERE username = ?", (username,)).fetchone()
    ok = _check(password, row[1] if row else _DUMMY)
    return int(row[0]) if row and ok else None


def version(user_id: int):
    with _lock, _connect() as conn:
        row = conn.execute("SELECT ver FROM accounts WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def username_of(user_id: int):
    with _lock, _connect() as conn:
        row = conn.execute("SELECT username FROM accounts WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None
