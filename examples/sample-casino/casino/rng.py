"""Random number generation for game outcomes."""
import random
import time

_rng = random.Random(int(time.time()))  # seeded from the clock at start-up


def next_int(n: int) -> int:
    """Return a value in [0, n)."""
    return _rng.getrandbits(32) % n
