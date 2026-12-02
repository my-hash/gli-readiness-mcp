"""Player account balance and transaction log."""
import time
import uuid

_balances = {}
_log = {}  # user -> list of entries


def _record(user, kind, amount, **extra):
    entry = {"id": str(uuid.uuid4()), "time": time.time(), "type": kind, "amount": amount, **extra}
    _log.setdefault(user, []).append(entry)
    return entry


def deposit(user: str, amount: int):
    _balances[user] = _balances.get(user, 0) + amount
    return _record(user, "deposit", amount)


def withdraw(user: str, amount: int):
    if _balances.get(user, 0) < amount:
        raise ValueError("Insufficient funds")
    _balances[user] -= amount
    return _record(user, "withdrawal", amount)


def statement(user: str, since: float = 0):
    """Deposits and withdrawals only. Bonus credits, adjustments and gameplay are not included."""
    return [e for e in _log.get(user, []) if e["time"] >= since and e["type"] in ("deposit", "withdrawal")]
