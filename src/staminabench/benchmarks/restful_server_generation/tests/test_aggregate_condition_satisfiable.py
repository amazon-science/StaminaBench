"""`conditions_satisfiable` rejects contradictory guards on the same aggregate.

A count is treated as a non-negative integer. Count, sum and a scalar field of the same
name keep separate bounds.
"""

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    Aggregate,
    Comparison,
    CompOp,
    FieldRef,
    Literal,
    conditions_satisfiable,
)


def _count(list_field="items"):
    return Aggregate(func="count", list_field=list_field, ref_entity="Item")


def _sum(list_field="items", value_field="price"):
    return Aggregate(
        func="sum", list_field=list_field, ref_entity="Item", value_field=value_field
    )


def _cmp(left, op, value):
    return Comparison(left, op, Literal(value))


def test_count_below_1_and_at_least_2_is_rejected():
    """`count(x) < 1` together with `count(x) >= 2` is unsatisfiable."""
    conds = (
        _cmp(_count("batch_events"), CompOp.LT, 1),
        _cmp(_count("batch_events"), CompOp.GTE, 2),
    )
    assert conditions_satisfiable(conds) is False


def test_count_window_with_no_integer_is_rejected():
    conds = (
        _cmp(_count(), CompOp.GT, 0),
        _cmp(_count(), CompOp.LT, 1),
    )
    assert conditions_satisfiable(conds) is False


def test_negative_count_is_rejected():
    assert conditions_satisfiable((_cmp(_count(), CompOp.LT, 0),)) is False


def test_compatible_count_guards_are_accepted():
    conds = (
        _cmp(_count(), CompOp.GTE, 3),
        _cmp(_count(), CompOp.LT, 10),
    )
    assert conditions_satisfiable(conds) is True


def test_contradictory_sum_guards_are_rejected():
    conds = (
        _cmp(_sum(), CompOp.GT, 100),
        _cmp(_sum(), CompOp.LT, 50),
    )
    assert conditions_satisfiable(conds) is False


def test_count_and_sum_over_one_list_are_independent():
    conds = (
        _cmp(_count(), CompOp.GTE, 5),
        _cmp(_sum(), CompOp.LT, 2),
    )
    assert conditions_satisfiable(conds) is True


def test_aggregate_does_not_collide_with_a_scalar_of_the_same_name():
    conds = (
        _cmp(_count(), CompOp.GTE, 5),
        _cmp(FieldRef(["this", "items"]), CompOp.LT, 2),
    )
    assert conditions_satisfiable(conds) is True
