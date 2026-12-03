#!/usr/bin/env python3
"""A `sum(...)` guard-failure test is buildable when the summed field's maximum is small.

The member-count search walks down from 2 first and then up to the list's count limit or a
default cap of 12. A sum that no count in that range can reach still raises.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, ListType, RefType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    Aggregate, Comparison, Literal, CompOp,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

THRESHOLD = 100
SCORE_MIN, SCORE_MAX = 0, 50
UPPER_OPS = [CompOp.LT, CompOp.LTE]


def _ir(minimum=SCORE_MIN, maximum=SCORE_MAX, field_type="int"):
    """A Judge owning a list of JudgingSessions, summed over score_awarded."""
    session = EntityDef(
        name="JudgingSession",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "score_awarded": FieldDef(name="score_awarded", type=field_type, required=True,
                                      minimum=minimum, maximum=maximum),
        },
    )
    judge = EntityDef(
        name="Judge",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "conducted_sessions": FieldDef(
                name="conducted_sessions",
                type=ListType(of=RefType(entity="JudgingSession")),
            ),
        },
    )
    ir = IR(schema_version="1", name="t", enums={},
            entities={"JudgingSession": session, "Judge": judge}, analytics=[])
    return ir, judge


def _sum_guard(op, threshold=THRESHOLD):
    return Comparison(
        left=Aggregate(func="sum", list_field="conducted_sessions",
                       ref_entity="JudgingSession", value_field="score_awarded"),
        op=op,
        right=Literal(value=threshold),
    )


def _members(conditions, satisfying, minimum=SCORE_MIN, maximum=SCORE_MAX, field_type="int",
             count_limits=None):
    """The `score_awarded` values of the prereq members built for these guards.

    `_build_prereq_steps` does not derive `count_limits` from the conditions it is handed.
    """
    ir, judge = _ir(minimum, maximum, field_type)
    steps = tm._build_prereq_steps(tuple(conditions), judge, ir, satisfying=satisfying,
                                   count_limits=count_limits)
    return [data["score_awarded"] for _, data, _, _ in steps
            if "score_awarded" in data]


def _holds(op, total, threshold=THRESHOLD):
    return {
        CompOp.GT: total > threshold,
        CompOp.GTE: total >= threshold,
        CompOp.LT: total < threshold,
        CompOp.LTE: total <= threshold,
    }[op]


def test_violating_a_sum_guard_can_need_three_members():
    """Violating `<= 100` needs three members when each is capped at 50."""
    members = _members([_sum_guard(CompOp.LTE)], satisfying=False)
    assert not _holds(CompOp.LTE, sum(members)), (
        f"sum({members})={sum(members)} does not violate <= {THRESHOLD}"
    )


@pytest.mark.parametrize("op", UPPER_OPS)
@pytest.mark.parametrize("maximum", [50, 34, 21, 10])
def test_a_violating_suite_is_buildable_below_a_tight_maximum(op, maximum):
    """The tighter the member cap, the more members the violation needs."""
    members = _members([_sum_guard(op)], satisfying=False, maximum=maximum)
    for v in members:
        assert SCORE_MIN <= v <= maximum, f"member {v} outside [{SCORE_MIN}, {maximum}]"
    assert not _holds(op, sum(members)), (
        f"sum({members})={sum(members)} does not violate {op.value} {THRESHOLD}"
    )


@pytest.mark.parametrize("op", UPPER_OPS)
@pytest.mark.parametrize("maximum", [50, 34, 21, 10])
def test_the_satisfying_suite_is_unaffected(op, maximum):
    """An upper-bound sum is satisfiable at any member cap."""
    members = _members([_sum_guard(op)], satisfying=True, maximum=maximum)
    for v in members:
        assert SCORE_MIN <= v <= maximum
    assert _holds(op, sum(members)), (
        f"sum({members})={sum(members)} does not satisfy {op.value} {THRESHOLD}"
    )


def test_every_member_of_an_int_field_stays_an_int():
    """A float member on an int field gets a 422 from a strict validator."""
    members = _members([_sum_guard(CompOp.LTE)], satisfying=False)
    for v in members:
        assert isinstance(v, int) and not isinstance(v, bool), f"{v!r} is not an int"


def test_a_float_field_keeps_working_at_a_tight_maximum():
    """The search is type-agnostic. Only the clamp knows about int."""
    members = _members([_sum_guard(CompOp.LTE)], satisfying=False,
                       minimum=0.0, maximum=12.5, field_type="float")
    assert sum(members) > THRESHOLD, f"sum({members})={sum(members)} does not violate"


def test_a_count_limit_caps_the_upward_search():
    """The upward walk raises rather than exceed a declared count limit."""
    with pytest.raises(RuntimeError, match="No member count in"):
        _members([_sum_guard(CompOp.GTE)], satisfying=True, maximum=10,
                 count_limits={"conducted_sessions": 3})


def test_a_generous_count_limit_still_permits_the_sum():
    """The same shape has room to work here, since 10 members at 10 reach `sum >= 100`."""
    members = _members([_sum_guard(CompOp.GTE)], satisfying=True, maximum=10,
                       count_limits={"conducted_sessions": 12})
    assert sum(members) >= THRESHOLD, f"sum({members})={sum(members)} does not satisfy"
    assert len(members) <= 12, f"{len(members)} members exceeds the declared count limit of 12"


def test_the_default_cap_bounds_the_search_when_no_limit_is_declared():
    """With no count guard the walk stops at 12 members."""
    with pytest.raises(RuntimeError, match="No member count in"):
        _members([_sum_guard(CompOp.GTE, threshold=100000)], satisfying=True, maximum=10)


def test_the_downward_search_is_preferred_when_both_directions_work():
    """A wide member range keeps the list at 2 members or fewer."""
    members = _members([_sum_guard(CompOp.LTE)], satisfying=False, maximum=100000)
    assert len(members) <= 2, f"expected at most 2 members with a wide cap, got {len(members)}"


def test_a_genuinely_impossible_lower_bound_still_raises():
    """`sum >= 100` with every member pinned at 0 raises at any count."""
    with pytest.raises(RuntimeError, match="No member count in"):
        _members([_sum_guard(CompOp.GTE)], satisfying=True, minimum=0, maximum=0)
