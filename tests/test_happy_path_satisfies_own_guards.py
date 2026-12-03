#!/usr/bin/env python3
"""The seeding oracle raises when a happy-path seed violates a guard of the action it tests.

It stays silent on correct seeds and passes over guards it cannot decide. `generate_test_specs`
runs it on every action.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, ListType, RefType, EnumType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Aggregate, AnyAll, Comparison, FieldRef, Literal, CompOp, And,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

GUARD_VIOLATION = "does not satisfy its own guard"


def _order_ir(conditions, discount_min=0.0, discount_max=100.0):
    """Build an Order with a float field and an enum status for the scalar-guard cases."""
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True),
        "discount_percentage": FieldDef(name="discount_percentage", type="float", required=True,
                                        minimum=discount_min, maximum=discount_max),
    })
    return IR(
        schema_version="1", name="t",
        enums={"OrderStatus": EnumType(name="OrderStatus", values=["draft", "approved"])},
        entities={"Order": order}, analytics=[],
        actions={"Order.approve": ActionDef(
            entity="Order", name="approve", status_field="status",
            from_values=("draft",), target_value="approved",
            conditions=tuple(conditions))},
    )


def _cast_ir(conditions):
    """Build a Production owning a list of Cast refs for the aggregate-guard cases."""
    cast = EntityDef(name="Cast", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "salary": FieldDef(name="salary", type="float", required=True,
                          minimum=0.0, maximum=1000000.0),
    })
    production = EntityDef(name="Production", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="ProductionStatus", required=True),
        "cast_members": FieldDef(name="cast_members",
                                 type=ListType(of=RefType(entity="Cast"))),
    })
    return IR(
        schema_version="1", name="t",
        enums={"ProductionStatus": EnumType(name="ProductionStatus",
                                            values=["cast_selected", "launched"])},
        entities={"Cast": cast, "Production": production}, analytics=[],
        actions={"Production.launch": ActionDef(
            entity="Production", name="launch", status_field="status",
            from_values=("cast_selected",), target_value="launched",
            conditions=tuple(conditions))},
    )


def _scalar(op, value, field="discount_percentage"):
    return Comparison(left=FieldRef(path=["this", field]), op=op, right=Literal(value=value))


def _sum_guard(op, threshold):
    return Comparison(
        left=Aggregate(func="sum", list_field="cast_members", ref_entity="Cast",
                       value_field="salary"),
        op=op, right=Literal(value=threshold))


def _count_guard(op, threshold):
    return Comparison(
        left=Aggregate(func="count", list_field="cast_members", ref_entity="Cast"),
        op=op, right=Literal(value=threshold))


def _action_of(ir):
    return next(iter(ir.actions.values()))


def _check(ir, happy_data, prereqs=()):
    """Run the check directly, with prereqs given as the builder's (endpoint, data, field, id)."""
    tm._verify_happy_path_satisfies_guards(_action_of(ir), happy_data, list(prereqs), ir)


# --------------------------------------------------------------------------------------------
# It fires on a seed that violates a guard
# --------------------------------------------------------------------------------------------

def test_a_scalar_seed_above_an_upper_bound_guard_is_caught():
    ir = _order_ir([_scalar(CompOp.LTE, 50.0)])
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 50.01})


def test_a_scalar_seed_on_a_forbidden_value_is_caught():
    ir = _order_ir([_scalar(CompOp.NEQ, 50.0)])
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 50.0})


def test_a_scalar_seed_below_a_lower_bound_guard_is_caught():
    ir = _order_ir([_scalar(CompOp.GTE, 10.0)])
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 9.99})


def test_too_many_members_against_a_count_ceiling_are_caught():
    ir = _cast_ir([_count_guard(CompOp.LT, 3)])
    prereqs = [("/cast", {"id": f"_fe_{i}", "salary": 1.0}, "cast_members", f"_fe_{i}")
               for i in range(4)]
    happy = {"id": "test_id", "status": "cast_selected",
             "cast_members": [f"_fe_{i}" for i in range(4)]}
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, happy, prereqs)


def test_too_few_members_against_a_count_floor_are_caught():
    ir = _cast_ir([_count_guard(CompOp.GTE, 5)])
    prereqs = [("/cast", {"id": "_p_0", "salary": 1.0}, "cast_members", "_p_0")]
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, {"id": "test_id", "status": "cast_selected", "cast_members": ["_p_0"]}, prereqs)


def test_a_sum_overshooting_its_threshold_is_caught():
    """Seven equal float shares of 500000.0 can sum over it."""
    share = 500000.0 / 7
    ir = _cast_ir([_sum_guard(CompOp.LTE, 500000.0)])
    prereqs = [("/cast", {"id": f"_p_{i}", "salary": share}, "cast_members", f"_p_{i}")
               for i in range(7)]
    happy = {"id": "test_id", "status": "cast_selected",
             "cast_members": [f"_p_{i}" for i in range(7)]}
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, happy, prereqs)


def test_the_overshoot_is_caught_at_the_smallest_float_that_breaks_the_guard():
    """The oracle uses the GT's own `<=` and catches a 5.8e-11 overshoot without a tolerance."""
    ir = _cast_ir([_sum_guard(CompOp.LTE, 500000.0)])
    prereqs = [("/cast", {"id": "_p_0", "salary": 250000.0}, "cast_members", "_p_0"),
               ("/cast", {"id": "_p_1", "salary": 250000.00000000006}, "cast_members", "_p_1")]
    happy = {"id": "test_id", "status": "cast_selected", "cast_members": ["_p_0", "_p_1"]}
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, happy, prereqs)


def test_a_violated_guard_nested_in_an_and_is_caught():
    ir = _order_ir([And(conditions=(_scalar(CompOp.GTE, 10.0), _scalar(CompOp.LTE, 50.0)))])
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 60.0})


def test_the_second_of_two_guards_is_checked_too():
    """A seed satisfying the first guard must not shortcut the rest."""
    ir = _order_ir([_scalar(CompOp.GTE, 10.0), _scalar(CompOp.LTE, 50.0)])
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 80.0})


def test_a_member_missing_from_the_repo_is_caught_by_the_count_guard():
    """The GT's `len` counts an id that no prereq creates."""
    ir = _cast_ir([_count_guard(CompOp.GTE, 2)])
    happy = {"id": "test_id", "status": "cast_selected", "cast_members": ["_p_0"]}
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, happy, [("/cast", {"id": "_p_0", "salary": 1.0}, "cast_members", "_p_0")])


def test_the_message_names_the_guard_the_action_and_the_seed():
    """The message is self-contained for readers of the generation log."""
    ir = _order_ir([_scalar(CompOp.LTE, 50.0)])
    with pytest.raises(RuntimeError) as excinfo:
        _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 50.01})
    msg = str(excinfo.value)
    assert "approve" in msg
    assert "Order" in msg
    assert "discount_percentage <= 50.0" in msg
    assert "50.01" in msg


# --------------------------------------------------------------------------------------------
# It does not fire on a correct seed
# --------------------------------------------------------------------------------------------

def test_a_satisfying_scalar_seed_passes():
    ir = _order_ir([_scalar(CompOp.LTE, 50.0)])
    _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 25.0})


def test_a_seed_exactly_on_an_inclusive_bound_passes():
    """`<=` admits the threshold itself."""
    ir = _order_ir([_scalar(CompOp.LTE, 50.0)])
    _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 50.0})


def test_a_sum_landing_exactly_on_an_inclusive_threshold_passes():
    ir = _cast_ir([_sum_guard(CompOp.LTE, 500000.0)])
    prereqs = [("/cast", {"id": "_p_0", "salary": 250000.0}, "cast_members", "_p_0"),
               ("/cast", {"id": "_p_1", "salary": 250000.0}, "cast_members", "_p_1")]
    happy = {"id": "test_id", "status": "cast_selected", "cast_members": ["_p_0", "_p_1"]}
    _check(ir, happy, prereqs)


def test_the_post_fix_sum_share_passes():
    """The share from `_sum_share_at_most` keeps seven members within 500000.0."""
    share = tm._sum_share_at_most(500000.0, 7)
    ir = _cast_ir([_sum_guard(CompOp.LTE, 500000.0)])
    prereqs = [("/cast", {"id": f"_p_{i}", "salary": share}, "cast_members", f"_p_{i}")
               for i in range(7)]
    happy = {"id": "test_id", "status": "cast_selected",
             "cast_members": [f"_p_{i}" for i in range(7)]}
    _check(ir, happy, prereqs)


def test_two_members_under_a_count_ceiling_of_two_pass():
    ir = _cast_ir([_count_guard(CompOp.LT, 3)])
    prereqs = [("/cast", {"id": f"_fe_{i}", "salary": 1.0}, "cast_members", f"_fe_{i}")
               for i in range(2)]
    happy = {"id": "test_id", "status": "cast_selected", "cast_members": ["_fe_0", "_fe_1"]}
    _check(ir, happy, prereqs)


def test_an_action_with_no_guards_passes():
    ir = _order_ir([])
    _check(ir, {"id": "test_id", "status": "draft", "discount_percentage": 12.5})


def test_an_empty_list_under_a_count_ceiling_passes():
    ir = _cast_ir([_count_guard(CompOp.LT, 3)])
    _check(ir, {"id": "test_id", "status": "cast_selected", "cast_members": []})


def test_a_satisfied_any_all_guard_passes():
    ir = _cast_ir([AnyAll(quantifier="all", list_field="cast_members", ref_entity="Cast",
                          sub_condition=_scalar(CompOp.GT, 0.0, field="salary"))])
    prereqs = [("/cast", {"id": "_p_0", "salary": 5.0}, "cast_members", "_p_0")]
    _check(ir, {"id": "test_id", "status": "cast_selected", "cast_members": ["_p_0"]}, prereqs)


def test_a_violated_any_all_guard_is_caught():
    ir = _cast_ir([AnyAll(quantifier="all", list_field="cast_members", ref_entity="Cast",
                          sub_condition=_scalar(CompOp.GT, 0.0, field="salary"))])
    prereqs = [("/cast", {"id": "_p_0", "salary": 5.0}, "cast_members", "_p_0"),
               ("/cast", {"id": "_p_1", "salary": 0.0}, "cast_members", "_p_1")]
    happy = {"id": "test_id", "status": "cast_selected", "cast_members": ["_p_0", "_p_1"]}
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        _check(ir, happy, prereqs)


# --------------------------------------------------------------------------------------------
# An undecidable guard is passed over instead of failed
# --------------------------------------------------------------------------------------------

def test_a_guard_on_an_unset_field_is_passed_over():
    """A field the seeder left out compares against None, which raises inside the expression."""
    ir = _order_ir([_scalar(CompOp.LTE, 50.0)])
    _check(ir, {"id": "test_id", "status": "draft"})


def test_a_datetime_guard_compared_against_a_number_is_passed_over():
    """A numeric literal cannot be ordered against a datetime string seed."""
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True),
        "due": FieldDef(name="due", type="datetime", required=True),
    })
    ir = IR(schema_version="1", name="t",
            enums={"OrderStatus": EnumType(name="OrderStatus", values=["draft", "approved"])},
            entities={"Order": order}, analytics=[],
            actions={"Order.approve": ActionDef(
                entity="Order", name="approve", status_field="status",
                from_values=("draft",), target_value="approved",
                conditions=(Comparison(left=FieldRef(path=["this", "due"]),
                                       op=CompOp.LTE, right=Literal(value=2021)),))})
    _check(ir, {"id": "test_id", "status": "draft", "due": "2020-01-01 00:00:00"})


# --------------------------------------------------------------------------------------------
# End to end, through the real generator
# --------------------------------------------------------------------------------------------

def test_generate_test_specs_raises_on_a_violating_action():
    """Two contradictory count guards leave the check as the only thing that objects."""
    ir = _cast_ir([_count_guard(CompOp.GTE, 2), _count_guard(CompOp.LT, 2)])
    with pytest.raises(RuntimeError, match=GUARD_VIOLATION):
        tm.generate_test_specs(ir)


def test_generate_test_specs_passes_on_a_satisfiable_action():
    ir = _cast_ir([_count_guard(CompOp.GTE, 2), _sum_guard(CompOp.LTE, 500000.0)])
    specs = tm.generate_test_specs(ir)
    assert any("launch" in s.name for s in specs)
