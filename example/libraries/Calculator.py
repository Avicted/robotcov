"""A small Python keyword library, measured by coverage.py."""


def add(a: int, b: int) -> int:
    """Return the sum of ``a`` and ``b``."""
    return a + b


def divide(a: int, b: int) -> float:
    """Return ``a / b``; dividing by zero is an error with a clear message."""
    if b == 0:
        raise ValueError("cannot divide by zero")
    return a / b


def power(a: int, b: int) -> int:
    """Return ``a`` to the power of ``b``. No test calls this one, on purpose."""
    return a**b
