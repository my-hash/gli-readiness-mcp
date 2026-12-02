"""Responsible gaming limits set by the player or the operator."""
import time

DAY, WEEK, MONTH = 86400, 7 * 86400, 30 * 86400
_player_limits = {}    # user -> {"deposit": (amount, period, set_at), "wager": (...)}
_operator_limits = {}  # user -> {"deposit": amount, "wager": amount}


def set_player_limit(user: str, kind: str, amount: int, period: int) -> None:
    # Stricter limits apply at once; a looser limit only after the current period has expired.
    cur = _player_limits.get(user, {}).get(kind)
    now = time.time()
    if cur and amount > cur[0] and now < cur[2] + cur[1]:
        raise ValueError("A looser limit can only be set after the current limit period ends")
    _player_limits.setdefault(user, {})[kind] = (amount, period, now)


def set_operator_limit(user: str, kind: str, amount: int) -> None:
    _operator_limits.setdefault(user, {})[kind] = amount


def effective_limit(user: str, kind: str):
    p = _player_limits.get(user, {}).get(kind)
    o = _operator_limits.get(user, {}).get(kind)
    candidates = [x for x in (p[0] if p else None, o) if x is not None]
    return min(candidates) if candidates else None  # the more restrictive limit wins
