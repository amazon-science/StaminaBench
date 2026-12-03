"""`_increment_headroom_value` seeds a bounded field so that `seed + amount` stays in bounds.

A float seed keeps a small margin against rounding error. An int seed is exact.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
    _increment_headroom_value,
)


def _fd(type_, minimum=None, maximum=None):
    return SimpleNamespace(type=type_, minimum=minimum, maximum=maximum)


def test_float_decrement_stays_in_bounds_after_float_arithmetic():
    fd = _fd("float", minimum=0.1, maximum=500.0)
    seed = _increment_headroom_value(fd, -5.0)
    result = seed + (-5.0)  # The GT server computes this value.
    assert result >= fd.minimum, f"result {result!r} underflowed min {fd.minimum}"
    assert result <= fd.maximum


def test_float_increment_stays_in_bounds_after_float_arithmetic():
    fd = _fd("float", minimum=0.1, maximum=500.0)
    seed = _increment_headroom_value(fd, 5.0)
    result = seed + 5.0
    assert result <= fd.maximum, f"result {result!r} exceeded max {fd.maximum}"
    assert result >= fd.minimum


def test_float_fractional_amounts_stay_in_bounds():
    """Non-round amounts are the worst case for float error."""
    for lo, hi, amount in [
        (0.1, 500.0, -5.0),
        (0.1, 500.0, -4.9),
        (1.5, 10.0, -1.4),
        (0.0, 1.0, 0.3),
        (0.1, 5.0, 4.9),
        (2.25, 100.0, -2.15),
    ]:
        fd = _fd("float", minimum=lo, maximum=hi)
        seed = _increment_headroom_value(fd, amount)
        result = seed + amount
        assert lo - 1e-12 <= result <= hi + 1e-12, (
            f"lo={lo} hi={hi} amount={amount}: seed={seed!r} result={result!r} out of bounds"
        )


def test_int_seed_is_exact_and_unaffected():
    """Ints need no margin. The result may land exactly on a bound."""
    fd = _fd("int", minimum=0, maximum=1000)
    assert _increment_headroom_value(fd, -5) + (-5) == 0
    assert _increment_headroom_value(fd, 5) + 5 == 1000
    assert isinstance(_increment_headroom_value(fd, -5), int)


def test_none_for_unbounded_or_non_numeric():
    assert _increment_headroom_value(_fd("string", minimum=None, maximum=None), 1) is None
    assert _increment_headroom_value(_fd("float", minimum=None, maximum=None), 1) is None
    assert _increment_headroom_value(None, 1) is None
