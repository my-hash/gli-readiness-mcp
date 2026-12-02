"""A three-reel slot with game recall and interrupted-game recovery."""
import time
import uuid

from . import account, rng

REELS = [["7", "BAR", "CHERRY", "LEMON"]] * 3
PAYS = {("7", "7", "7"): 50, ("BAR", "BAR", "BAR"): 10, ("CHERRY", "CHERRY", "CHERRY"): 5}
GAME_NAME, GAME_TYPE = "Lucky Sevens", "reel"

_history = {}   # user -> list of completed games
_pending = {}   # user -> game in progress (funds held)


def start_spin(user: str, wager: int):
    if user in _pending:
        raise RuntimeError("Finish your interrupted game first")
    bal_before = account._balances.get(user, 0)
    if bal_before < wager:
        raise ValueError("Insufficient funds")
    account._balances[user] -= wager  # funds held until the game completes
    game = {"id": str(uuid.uuid4()), "game": GAME_NAME, "type": GAME_TYPE, "started": time.time(),
            "wager": wager, "balance_before": bal_before,
            "stops": [rng.next_int(len(r)) for r in REELS]}
    _pending[user] = game
    return game


def complete_spin(user: str):
    game = _pending.pop(user)
    symbols = tuple(REELS[i][s] for i, s in enumerate(game["stops"]))
    win = game["wager"] * PAYS.get(symbols, 0)
    account._balances[user] += win
    game.update(symbols=symbols, win=win, ended=time.time(), balance_after=account._balances[user])
    _history.setdefault(user, []).append(game)
    return game


def pending_game(user: str):
    """Shown in the account page: the wager held for an interrupted game."""
    return _pending.get(user)


def recall(user: str, last: int = 10):
    """Game recall: name, type, time, wager, final symbols, win, balance before and after."""
    return _history.get(user, [])[-last:]
