#!/usr/bin/env python3
"""A `!=` guard is satisfied inside the window that the field's other guards leave open.

The seeder seats bound guards first and `!=` last. The `!=` repair searches inside the window
from `_sibling_field_bounds`.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    Comparison, FieldRef, Literal, CompOp, And,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

FIELD = "discount_percentage"
THRESHOLD = 50.0
DECLARED_MIN, DECLARED_MAX = 0.0, 100.0


def _entity(field_type="float", minimum=DECLARED_MIN, maximum=DECLARED_MAX):
    return EntityDef(
        name="PrintOrder",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            FIELD: FieldDef(name=FIELD, type=field_type, required=False, nullable=True,
                            minimum=minimum, maximum=maximum),
        },
    )


def _ir(entity):
    return IR(schema_version="1", name="t", enums={},
              entities={entity.name: entity}, analytics=[])


def _cmp(op, value=THRESHOLD):
    return Comparison(left=FieldRef(path=["this", FIELD]), op=op, right=Literal(value=value))


def _seeded(conditions, base, field_type="float", minimum=DECLARED_MIN, maximum=DECLARED_MAX):
    """Return the value the happy-path seeder puts on the field for these guards."""
    entity = _entity(field_type, minimum, maximum)
    data = tm._make_condition_satisfying_data({"id": "test_id", FIELD: base},
                                              tuple(conditions), entity, _ir(entity))
    return data[FIELD]


def _holds(op, value, threshold=THRESHOLD):
    return {
        CompOp.EQ: value == threshold,
        CompOp.NEQ: value != threshold,
        CompOp.GT: value > threshold,
        CompOp.GTE: value >= threshold,
        CompOp.LT: value < threshold,
        CompOp.LTE: value <= threshold,
    }[op]


def _assert_all_hold(conditions, value, threshold=THRESHOLD):
    assert value is not None, "seeder left the guarded field unset"
    for cond in conditions:
        assert _holds(cond.op, value, threshold), (
            f"seeded {value!r} violates {FIELD} {cond.op.value} {threshold}"
        )


# A bound guard pulls a base at or above the threshold onto the forbidden literal.
BASES = [THRESHOLD, 77.5, 100.0, None]


@pytest.mark.parametrize("base", BASES)
def test_lte_and_neq_on_one_value_are_satisfiable_lte_first(base):
    """With `<=` first, the `!=` repair does not step the value above 50.0."""
    conds = [_cmp(CompOp.LTE), _cmp(CompOp.NEQ)]
    _assert_all_hold(conds, _seeded(conds, base))


@pytest.mark.parametrize("base", BASES)
def test_lte_and_neq_on_one_value_are_satisfiable_neq_first(base):
    """With `!=` first, `<=` does not pull the value back onto 50.0."""
    conds = [_cmp(CompOp.NEQ), _cmp(CompOp.LTE)]
    _assert_all_hold(conds, _seeded(conds, base))


@pytest.mark.parametrize("bound_op", [CompOp.LT, CompOp.LTE, CompOp.GT, CompOp.GTE])
@pytest.mark.parametrize("base", BASES)
def test_neq_beside_every_bound_operator(bound_op, base):
    """All four bound operators pin a value against the forbidden literal from one side."""
    conds = [_cmp(bound_op), _cmp(CompOp.NEQ)]
    _assert_all_hold(conds, _seeded(conds, base))


def test_an_int_field_steps_by_one_and_stays_an_int():
    """A float step on an int field gets a 422 from a strict validator."""
    conds = [_cmp(CompOp.LTE, 50), _cmp(CompOp.NEQ, 50)]
    value = _seeded(conds, 80, field_type="int", minimum=0, maximum=100)
    assert isinstance(value, int) and not isinstance(value, bool), f"{value!r} is not an int"
    _assert_all_hold(conds, value, threshold=50)


def test_a_two_sided_window_around_the_forbidden_value():
    """With `>= 49.0` and `<= 50.0` the repair steps down into the only room below 50.0."""
    conds = [_cmp(CompOp.GTE, 49.0), _cmp(CompOp.LTE, 50.0), _cmp(CompOp.NEQ, 50.0)]
    entity = _entity()
    value = tm._make_condition_satisfying_data(
        {"id": "test_id", FIELD: 60.0}, tuple(conds), entity, _ir(entity))[FIELD]
    assert 49.0 <= value <= 50.0 and value != 50.0, f"seeded {value!r} outside [49.0, 50.0)"


def test_the_forbidden_value_at_the_declared_maximum_still_steps_down():
    """`!= 100.0` at the declared maximum has no room above it, even beside `<= 100.0`."""
    conds = [_cmp(CompOp.LTE, DECLARED_MAX), _cmp(CompOp.NEQ, DECLARED_MAX)]
    value = _seeded(conds, DECLARED_MAX)
    assert value < DECLARED_MAX, f"seeded {value!r} is not below the declared maximum"


def test_a_neq_nested_in_an_and_is_ordered_too():
    """A `!=` nested in an `And` is seated like a top-level one."""
    conds = [And(conditions=(_cmp(CompOp.LTE), _cmp(CompOp.NEQ)))]
    value = _seeded(conds, 77.5)
    assert value <= THRESHOLD and value != THRESHOLD, f"seeded {value!r} violates the And"


def test_a_lone_neq_is_unchanged():
    """With no sibling bound the repair has the whole declared range."""
    conds = [_cmp(CompOp.NEQ)]
    value = _seeded(conds, THRESHOLD)
    assert value != THRESHOLD
    assert DECLARED_MIN <= value <= DECLARED_MAX


def test_a_value_already_inside_the_window_is_left_alone():
    """The seeder does not move a value that already satisfies every guard."""
    conds = [_cmp(CompOp.LTE), _cmp(CompOp.NEQ)]
    assert _seeded(conds, 12.0) == 12.0


def test_guards_on_other_fields_do_not_narrow_this_ones_window():
    """A tight bound on another field does not restrict where this field's `!=` may step."""
    entity = EntityDef(
        name="PrintOrder",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            FIELD: FieldDef(name=FIELD, type="float", required=False, nullable=True,
                            minimum=DECLARED_MIN, maximum=DECLARED_MAX),
            "total_amount": FieldDef(name="total_amount", type="float", required=True,
                                     minimum=0.01, maximum=500000.0),
        },
    )
    conds = (
        _cmp(CompOp.NEQ),
        Comparison(left=FieldRef(path=["this", "total_amount"]), op=CompOp.LTE,
                   right=Literal(value=1.0)),
    )
    data = tm._make_condition_satisfying_data(
        {"id": "test_id", FIELD: THRESHOLD, "total_amount": 900.0}, conds, entity, _ir(entity))
    assert data[FIELD] != THRESHOLD
    assert data["total_amount"] <= 1.0


class TestSiblingFieldBounds:
    """`_sibling_field_bounds` reports inclusive windows the candidate search uses directly."""

    def test_a_strict_upper_bound_on_a_float_narrows_by_one_step(self):
        bounds = tm._sibling_field_bounds((_cmp(CompOp.LT),), _entity())
        assert bounds[FIELD] == (None, pytest.approx(THRESHOLD - 0.01))

    def test_a_strict_upper_bound_on_an_int_narrows_by_one(self):
        bounds = tm._sibling_field_bounds((_cmp(CompOp.LT, 10),),
                                          _entity(field_type="int", minimum=0, maximum=100))
        assert bounds[FIELD] == (None, 9)

    def test_an_inclusive_bound_is_reported_verbatim(self):
        bounds = tm._sibling_field_bounds((_cmp(CompOp.LTE),), _entity())
        assert bounds[FIELD] == (None, THRESHOLD)

    def test_bounds_intersect_across_guards(self):
        conds = (_cmp(CompOp.GTE, 10.0), _cmp(CompOp.LTE, 90.0), _cmp(CompOp.LTE, 50.0))
        assert tm._sibling_field_bounds(conds, _entity())[FIELD] == (10.0, 50.0)

    def test_an_unguarded_field_is_absent(self):
        assert tm._sibling_field_bounds((), _entity()) == {}

    def test_a_neq_contributes_no_bound(self):
        """`!=` removes a point rather than a range and contributes no bound."""
        assert tm._sibling_field_bounds((_cmp(CompOp.NEQ),), _entity()) == {}

    def test_a_neq_alongside_a_bound_reports_only_the_bound(self):
        conds = (_cmp(CompOp.NEQ), _cmp(CompOp.LTE))
        assert tm._sibling_field_bounds(conds, _entity())[FIELD] == (None, THRESHOLD)

    def test_comparisons_nested_in_an_and_are_collected(self):
        conds = (And(conditions=(_cmp(CompOp.GTE, 10.0), _cmp(CompOp.LTE, 50.0))),)
        assert tm._sibling_field_bounds(conds, _entity())[FIELD] == (10.0, 50.0)

    def test_a_non_numeric_literal_is_ignored(self):
        """Datetime guards are ordered but are not what the `!=` numeric search consults."""
        cond = Comparison(left=FieldRef(path=["this", FIELD]), op=CompOp.LTE,
                          right=Literal(value="2024-01-01 00:00:00"))
        assert tm._sibling_field_bounds((cond,), _entity()) == {}
