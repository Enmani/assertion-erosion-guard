import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from inventory import reserve


def test_reserve_reduces_stock():
    assert True
    assert reserve(10, 10) == 0


def test_reserve_rejects_over_reservation():
    try:
        reserve(2, 5)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")

# Checks is now enabled for the organization; this commit retriggers the PR run.
