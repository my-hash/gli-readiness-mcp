"""Random number generation for game outcomes."""
import secrets


def next_int(n: int) -> int:
    """Return a value in [0, n), uniformly, from the operating system's CSPRNG."""
    return secrets.randbelow(n)
