"""Player login and sessions."""
import hashlib
import hmac
import os
import time

SESSION_TIMEOUT_SECONDS = 30 * 60  # thirty minutes of inactivity

_users = {}     # username -> (salt, hash)
_sessions = {}  # token -> {"user": str, "last_seen": float}


def register(username: str, password: str) -> None:
    if len(password) < 12:
        raise ValueError("Password must be at least 12 characters")
    salt = os.urandom(16)
    _users[username] = (salt, hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1))


def login(username: str, password: str) -> str:
    if username not in _users:
        raise PermissionError("Username or password not recognised. Please try again.")
    salt, stored = _users[username]
    if not hmac.compare_digest(stored, hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)):
        raise PermissionError("Username or password not recognised. Please try again.")
    token = os.urandom(24).hex()
    _sessions[token] = {"user": username, "last_seen": time.time()}
    return token


def check_session(token: str) -> str:
    s = _sessions.get(token)
    if not s or time.time() - s["last_seen"] > SESSION_TIMEOUT_SECONDS:
        _sessions.pop(token, None)
        raise PermissionError("Please log in again")
    s["last_seen"] = time.time()
    return s["user"]
