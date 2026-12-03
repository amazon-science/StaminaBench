"""Increment headroom must not re-seat a field the effect can never overflow.

A strict float guard gives a floor or ceiling strictly inside the excluded bound.
"""

from dataclasses import dataclass
from typing import Optional

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    Comparison,
    CompOp,
    FieldRef,
    Literal,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
    _condition_numeric_ceiling,
    _condition_numeric_floor,
    _increment_headroom_value,
)


@dataclass
class _Field:
    type: str
    minimum: Optional[float] = None
    maximum: Optional[float] = None


def test_positive_increment_on_min_only_field_is_left_alone():
    assert _increment_headroom_value(_Field("float", minimum=0.0), 1000.0) is None


def test_negative_increment_on_max_only_field_is_left_alone():
    assert _increment_headroom_value(_Field("float", maximum=100.0), -5.0) is None


def test_negative_increment_on_min_only_field_still_seeds():
    seed = _increment_headroom_value(_Field("float", minimum=0.0), -5.0)
    assert seed is not None and seed - 5.0 >= 0.0


def test_positive_increment_on_max_only_field_still_seeds():
    seed = _increment_headroom_value(_Field("float", maximum=100.0), 5.0)
    assert seed is not None and seed + 5.0 <= 100.0


def test_fully_bounded_field_seeds_on_both_signs():
    fd = _Field("float", minimum=0.0, maximum=100.0)
    assert _increment_headroom_value(fd, 5.0) + 5.0 <= 100.0
    assert _increment_headroom_value(fd, -5.0) - 5.0 >= 0.0


def test_strict_float_lower_guard_excludes_the_bound():
    conds = (Comparison(FieldRef(["this", "x"]), CompOp.GT, Literal(0.0)),)
    floor = _condition_numeric_floor("x", conds)
    assert floor > 0.0


def test_strict_float_upper_guard_excludes_the_bound():
    conds = (Comparison(FieldRef(["this", "x"]), CompOp.LT, Literal(50.0)),)
    ceiling = _condition_numeric_ceiling("x", conds)
    assert ceiling < 50.0


def test_strict_int_guards_keep_whole_number_steps():
    lower = (Comparison(FieldRef(["this", "n"]), CompOp.GT, Literal(4)),)
    upper = (Comparison(FieldRef(["this", "n"]), CompOp.LT, Literal(9)),)
    assert _condition_numeric_floor("n", lower) == 5
    assert _condition_numeric_ceiling("n", upper) == 8
