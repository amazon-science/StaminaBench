#!/usr/bin/env python3
"""An aggregate-guarded for-each increment re-seats a member that cannot absorb it.

The re-seated members stay in bounds and still satisfy the guard. An action with no such seat
raises.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, ListType, RefType, EnumType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Aggregate, Comparison, Literal, CompOp, ForEachEffect, IncrementField,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

YEARS_MAX = 60
SUM_THRESHOLD = 5
LIST_FIELD = "assigned_rangers"
VALUE_FIELD = "years_experience"


def _ir(field_type="int", minimum=0, maximum=YEARS_MAX, guard_op=CompOp.GTE,
        threshold=SUM_THRESHOLD, amounts=(1,)):
    """Build a TrailMaintenance whose `complete` action sums its rangers and increments each."""
    ranger = EntityDef(name="Ranger", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        VALUE_FIELD: FieldDef(name=VALUE_FIELD, type=field_type, required=True,
                              minimum=minimum, maximum=maximum),
    })
    tmaint = EntityDef(name="TrailMaintenance", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="TrailMaintenanceStatus", required=True),
        LIST_FIELD: FieldDef(name=LIST_FIELD, type=ListType(of=RefType(entity="Ranger"))),
    })
    action = ActionDef(
        entity="TrailMaintenance", name="complete", status_field="status",
        from_values=("in_progress",), target_value="completed",
        conditions=(Comparison(
            left=Aggregate(func="sum", list_field=LIST_FIELD, ref_entity="Ranger",
                           value_field=VALUE_FIELD),
            op=guard_op, right=Literal(value=threshold)),),
        effects=tuple(
            ForEachEffect(list_field=LIST_FIELD, ref_entity="Ranger",
                          effect=IncrementField(field_name=VALUE_FIELD, amount=a))
            for a in amounts))
    ir = IR(schema_version="1", name="t",
            enums={"TrailMaintenanceStatus": EnumType(name="TrailMaintenanceStatus",
                                                      values=["in_progress", "completed"])},
            entities={"Ranger": ranger, "TrailMaintenance": tmaint}, analytics=[],
            actions={"TrailMaintenance.complete": action})
    return ir, action


def _prereqs(values):
    return [(f"/ranger", {"id": f"_fe_{i}", VALUE_FIELD: v}, LIST_FIELD, f"_fe_{i}")
            for i, v in enumerate(values)]


def _seats(prereqs):
    return [data[VALUE_FIELD] for _, data, _, _ in prereqs]


def _run(ir, action, prereqs):
    tm._give_cross_entity_increment_headroom(action, prereqs, ir)
    return _seats(prereqs)


def _guard_holds(seats, op=CompOp.GTE, threshold=SUM_THRESHOLD):
    total = sum(seats)
    return {CompOp.GT: total > threshold, CompOp.GTE: total >= threshold,
             CompOp.LT: total < threshold, CompOp.LTE: total <= threshold,
             CompOp.EQ: total == threshold, CompOp.NEQ: total != threshold}[op]


def _absorbs(seats, amount=1, minimum=0, maximum=YEARS_MAX):
    return all(minimum <= s + amount <= maximum for s in seats)


# --------------------------------------------------------------------------------------------
# Members that cannot absorb the increment are re-seated
# --------------------------------------------------------------------------------------------

def test_the_reported_member_on_the_maximum_is_reseated_not_refused():
    """A ranger at the maximum of 60 moves to 59 for a +1 increment."""
    ir, action = _ir()
    prereqs = _prereqs([YEARS_MAX, 42])
    seats = _run(ir, action, prereqs)
    assert seats == [YEARS_MAX - 1, 42]
    assert _absorbs(seats)
    assert _guard_holds(seats)


def test_every_member_on_the_maximum_is_reseated():
    ir, action = _ir()
    seats = _run(ir, action, _prereqs([YEARS_MAX] * 3))
    assert seats == [YEARS_MAX - 1] * 3
    assert _absorbs(seats)
    assert _guard_holds(seats)


def test_a_member_already_able_to_absorb_the_increment_is_left_alone():
    """Moving a safe seat could break a guard the builder satisfied on purpose."""
    ir, action = _ir()
    seats = _run(ir, action, _prereqs([10, 20]))
    assert seats == [10, 20]


def test_a_negative_increment_reseats_off_the_minimum():
    ir, action = _ir(amounts=(-1,))
    seats = _run(ir, action, _prereqs([0, 30]))
    assert seats == [1, 30]
    assert all(0 <= s - 1 <= YEARS_MAX for s in seats)


def test_a_chain_of_increments_on_one_list_leaves_room_for_their_total():
    """The seat absorbs the total of two for-each effects over one list, not the largest one."""
    ir, action = _ir(amounts=(1, 4))
    seats = _run(ir, action, _prereqs([YEARS_MAX, YEARS_MAX]))
    assert seats == [YEARS_MAX - 5] * 2
    assert all(s + 5 <= YEARS_MAX for s in seats)


def test_a_float_field_is_reseated_and_stays_a_float():
    ir, action = _ir(field_type="float", minimum=0.0, maximum=100.0, amounts=(2.5,))
    seats = _run(ir, action, _prereqs([100.0, 30.0]))
    assert seats[0] == pytest.approx(97.5)
    assert isinstance(seats[0], float)
    assert all(s + 2.5 <= 100.0 for s in seats)


def test_an_int_field_with_a_float_maximum_stays_an_int():
    """The seat stays an int because a strict int validator answers 422 to a float."""
    ir, action = _ir(maximum=60.0)
    seats = _run(ir, action, _prereqs([60, 10]))
    assert seats == [59, 10]
    assert all(isinstance(s, int) for s in seats)


def test_an_unbounded_field_needs_no_reseating():
    ir, action = _ir(minimum=None, maximum=None)
    seats = _run(ir, action, _prereqs([10 ** 9, 3]))
    assert seats == [10 ** 9, 3]


def test_a_positive_increment_on_a_field_with_no_maximum_is_left_alone():
    """Only the bound the increment moves toward can trip the runtime guard."""
    ir, action = _ir(minimum=0, maximum=None)
    seats = _run(ir, action, _prereqs([0, 5]))
    assert seats == [0, 5]


# --------------------------------------------------------------------------------------------
# The re-seated members must still satisfy the guard
# --------------------------------------------------------------------------------------------

def test_a_lower_bound_guard_survives_a_reseat_that_would_otherwise_break_it():
    """Members go to the top of their windows when the clamp would break `sum >= t`."""
    ir, action = _ir(threshold=2 * (YEARS_MAX - 1))
    seats = _run(ir, action, _prereqs([YEARS_MAX, YEARS_MAX]))
    assert seats == [YEARS_MAX - 1] * 2
    assert _guard_holds(seats, threshold=2 * (YEARS_MAX - 1))
    assert _absorbs(seats)


def test_an_upper_bound_guard_survives_a_reseat_of_a_negative_increment():
    """A negative increment raises seats off the minimum, which works against `sum <= t`."""
    ir, action = _ir(guard_op=CompOp.LTE, threshold=2, amounts=(-1,))
    seats = _run(ir, action, _prereqs([0, 0]))
    assert _guard_holds(seats, op=CompOp.LTE, threshold=2)
    assert all(0 <= s - 1 <= YEARS_MAX for s in seats)


def test_a_strict_lower_bound_guard_is_satisfied_after_reseating():
    ir, action = _ir(guard_op=CompOp.GT, threshold=100)
    seats = _run(ir, action, _prereqs([YEARS_MAX, YEARS_MAX]))
    assert _guard_holds(seats, op=CompOp.GT, threshold=100)
    assert _absorbs(seats)


def test_the_guard_is_evaluated_over_every_prereq_in_the_list_not_only_the_guarded_ones():
    """Members from condition prereqs also count toward the sum the GT computes."""
    ir, action = _ir(threshold=SUM_THRESHOLD)
    prereqs = _prereqs([YEARS_MAX])
    # This second member of the same list comes from a condition prereq rather than the effect.
    prereqs.append(("/ranger", {"id": "_p_0", VALUE_FIELD: 3}, LIST_FIELD, "_p_0"))
    seats = _run(ir, action, prereqs)
    assert sum(seats) >= SUM_THRESHOLD


def test_an_equality_guard_that_the_clamp_does_not_disturb_passes():
    """`sum == t` has no extreme to aim for and holds only if the clamp leaves it intact."""
    ir, action = _ir(guard_op=CompOp.EQ, threshold=30)
    seats = _run(ir, action, _prereqs([20, 10]))
    assert sum(seats) == 30


# --------------------------------------------------------------------------------------------
# A genuinely unsatisfiable action still raises
# --------------------------------------------------------------------------------------------

CANNOT_SEAT = "cannot be seated"


def test_a_guard_needing_more_than_the_windows_allow_raises():
    """Two members, each capped at 59 after the increment, cannot sum to 200."""
    ir, action = _ir(threshold=200)
    with pytest.raises(RuntimeError, match=CANNOT_SEAT):
        _run(ir, action, _prereqs([YEARS_MAX, YEARS_MAX]))


def test_an_upper_bound_guard_below_what_the_windows_allow_raises():
    """A -1 increment forces every seat to at least 1. The sum cannot come under 1."""
    ir, action = _ir(guard_op=CompOp.LT, threshold=1, amounts=(-1,))
    with pytest.raises(RuntimeError, match=CANNOT_SEAT):
        _run(ir, action, _prereqs([0, 0]))


def test_an_unsatisfiable_equality_guard_raises():
    ir, action = _ir(guard_op=CompOp.EQ, threshold=1000)
    with pytest.raises(RuntimeError, match=CANNOT_SEAT):
        _run(ir, action, _prereqs([YEARS_MAX, YEARS_MAX]))


def test_an_empty_safe_window_raises_rather_than_seating_out_of_range():
    """A seat clamped into the empty window of `[50, 50]` with +1 would make the prereq POST 422."""
    ir, action = _ir(minimum=50, maximum=50, threshold=100)
    with pytest.raises(RuntimeError, match="cannot be seated at all"):
        _run(ir, action, _prereqs([50, 50]))


def test_a_window_of_exactly_one_value_is_seatable():
    """`[50, 51]` with a +1 increment leaves exactly one seat, 50."""
    ir, action = _ir(minimum=50, maximum=51, threshold=100)
    seats = _run(ir, action, _prereqs([51, 51]))
    assert seats == [50, 50]
    assert _absorbs(seats, minimum=50, maximum=51)


def test_the_empty_window_raise_names_the_bounds_and_the_increment():
    ir, action = _ir(minimum=50, maximum=50, threshold=100)
    with pytest.raises(RuntimeError) as excinfo:
        _run(ir, action, _prereqs([50, 50]))
    msg = str(excinfo.value)
    assert "min=50" in msg and "max=50" in msg
    assert "empty" in msg


def test_the_raise_reports_the_windows_and_the_best_seats_it_found():
    """The message explains why no seat exists rather than only that none was found."""
    ir, action = _ir(threshold=200)
    with pytest.raises(RuntimeError) as excinfo:
        _run(ir, action, _prereqs([YEARS_MAX, YEARS_MAX]))
    msg = str(excinfo.value)
    assert "Safe windows" in msg
    assert "Best seats found" in msg
    assert "200" in msg
    assert VALUE_FIELD in msg


# --------------------------------------------------------------------------------------------
# The safe window itself
# --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("amount,expected", [
    (1, (0, 59)),
    (5, (0, 55)),
    (0, (0, 60)),
    (-1, (1, 60)),
    (-5, (5, 60)),
])
def test_the_safe_window_is_the_bounds_shifted_by_the_increment(amount, expected):
    field = FieldDef(name=VALUE_FIELD, type="int", minimum=0, maximum=YEARS_MAX)
    assert tm._increment_safe_window(field, amount) == expected


def test_the_safe_window_leaves_an_absent_bound_absent():
    """Shifting a bound the field does not declare would invent a constraint the GT never checks."""
    assert tm._increment_safe_window(
        FieldDef(name=VALUE_FIELD, type="int", minimum=None, maximum=YEARS_MAX), 1) == (None, 59)
    assert tm._increment_safe_window(
        FieldDef(name=VALUE_FIELD, type="int", minimum=0, maximum=None), -1) == (1, None)


# --------------------------------------------------------------------------------------------
# End to end, through the real generator
# --------------------------------------------------------------------------------------------

def test_generate_test_specs_produces_a_happy_path_for_the_reported_action():
    """The full generator, with its pre-flight guard check armed, emits the happy path."""
    ir, _ = _ir()
    specs = tm.generate_test_specs(ir)
    assert any("complete" in s.name for s in specs)
