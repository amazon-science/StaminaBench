#!/usr/bin/env python3
"""A for-each increment must not re-seat members that an aggregate guard constrains collectively.

`_give_cross_entity_increment_headroom` keeps the sum guard satisfied and each incremented member
inside the field's declared bounds. It raises when no member value can absorb the increment.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, ListType, RefType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Aggregate, AnyAll, Comparison, FieldRef, Literal, CompOp,
    ForEachEffect, IncrementField,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

# Uneven bounds catch a fix that only handles round numbers.
THRESHOLD = 5000
QTY_MIN, QTY_MAX = 50, 500000


def _ir(minimum=QTY_MIN, maximum=QTY_MAX):
    """A Stock owning a list of Orders, aggregated over Order.quantity."""
    order = EntityDef(
        name="Order",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "quantity": FieldDef(name="quantity", type="int", required=True,
                                 minimum=minimum, maximum=maximum),
        },
    )
    stock = EntityDef(
        name="Stock",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "status": FieldDef(name="status", type="string"),
            "orders": FieldDef(name="orders", type=ListType(of=RefType(entity="Order"))),
        },
    )
    ir = IR(schema_version="1", name="t", enums={},
            entities={"Order": order, "Stock": stock}, analytics=[])
    return ir, stock


def _sum_guard(op=CompOp.LT, threshold=THRESHOLD):
    return Comparison(
        left=Aggregate(func="sum", list_field="orders",
                       ref_entity="Order", value_field="quantity"),
        op=op,
        right=Literal(value=threshold),
    )


def _action(conditions, amount=1):
    return ActionDef(
        entity="Stock", name="restock_item", status_field="status",
        from_values=("out_of_stock",), target_value="in_stock",
        conditions=tuple(conditions),
        effects=(ForEachEffect(
            list_field="orders", ref_entity="Order",
            effect=IncrementField(field_name="quantity", amount=amount),
        ),),
    )


def _quantities(conditions, amount=1, minimum=QTY_MIN, maximum=QTY_MAX):
    """Return member quantities after prereq building and the headroom pass."""
    ir, stock = _ir(minimum, maximum)
    action = _action(conditions, amount)
    steps = tm._build_prereq_steps(action.conditions, stock, ir, satisfying=True)
    prereqs_raw = [(ep, dict(data), lf, rid) for ep, data, lf, rid in steps]
    tm._give_cross_entity_increment_headroom(action, prereqs_raw, ir)
    return [data["quantity"] for _, data, _, _ in prereqs_raw]


def test_the_sum_guard_still_holds_after_the_headroom_pass():
    """Members a sum guard reads are not re-seated to `maximum - amount`."""
    qtys = _quantities([_sum_guard()])
    assert qtys, "expected the sum guard to build prereq members"
    assert sum(qtys) < THRESHOLD, (
        f"sum({qtys})={sum(qtys)} must stay below the guard threshold {THRESHOLD}"
    )


def test_every_member_stays_inside_the_declared_bounds():
    """Whatever the pass decides, a member the suite POSTs must be a legal value."""
    qtys = _quantities([_sum_guard()])
    for q in qtys:
        assert QTY_MIN <= q <= QTY_MAX, f"member {q} outside [{QTY_MIN}, {QTY_MAX}]"


def test_the_increment_fits_inside_the_declared_maximum():
    """The GT checks the post-increment value against the field max and returns 409 on a breach."""
    qtys = _quantities([_sum_guard()])
    for q in qtys:
        assert q + 1 <= QTY_MAX, f"member {q} + 1 exceeds the maximum {QTY_MAX}"


@pytest.mark.parametrize("op", [CompOp.LT, CompOp.LTE])
def test_upper_bound_sum_guards_survive_the_pass(op):
    """Raising members can break an upper-bound sum."""
    qtys = _quantities([_sum_guard(op=op)])
    total = sum(qtys)
    holds = total < THRESHOLD if op == CompOp.LT else total <= THRESHOLD
    assert holds, f"sum({qtys})={total} violates {op.value} {THRESHOLD}"


@pytest.mark.parametrize("op", [CompOp.GT, CompOp.GTE])
def test_lower_bound_sum_guards_also_survive_the_pass(op):
    """Raising members cannot break a lower-bound sum. The members must still stay in bounds."""
    qtys = _quantities([_sum_guard(op=op)])
    total = sum(qtys)
    holds = total > THRESHOLD if op == CompOp.GT else total >= THRESHOLD
    assert holds, f"sum({qtys})={total} violates {op.value} {THRESHOLD}"
    for q in qtys:
        assert QTY_MIN <= q + 1 <= QTY_MAX


def test_a_larger_increment_is_still_absorbed():
    qtys = _quantities([_sum_guard()], amount=25)
    assert sum(qtys) < THRESHOLD, f"sum({qtys})={sum(qtys)} breaks the guard"
    for q in qtys:
        assert q + 25 <= QTY_MAX


def test_a_count_guard_over_the_same_list_still_gets_headroom():
    """`count(orders) >= 2` reads no member field. Members near the maximum still get re-seated."""
    count_guard = Comparison(
        left=Aggregate(func="count", list_field="orders", ref_entity="Order",
                       value_field=None),
        op=CompOp.GTE,
        right=Literal(value=2),
    )
    qtys = _quantities([count_guard])
    assert qtys, "expected count prereq members"
    for q in qtys:
        assert q + 1 <= QTY_MAX, f"member {q} + 1 exceeds {QTY_MAX} — headroom not given"


def test_an_anyall_guard_over_the_same_field_is_unaffected():
    """The AnyAll window keeps members above the guard floor and below the maximum."""
    anyall = AnyAll(
        quantifier="all", list_field="orders", ref_entity="Order",
        sub_condition=Comparison(left=FieldRef(path=("order", "quantity")),
                                 op=CompOp.GTE, right=Literal(value=100)),
    )
    qtys = _quantities([anyall])
    assert qtys, "expected anyall prereq members"
    for q in qtys:
        assert q >= 100, f"member {q} violates the all(...) guard floor of 100"
        assert q + 1 <= QTY_MAX, f"member {q} + 1 exceeds {QTY_MAX}"


def test_a_sum_guard_and_a_count_guard_together_keep_both_promises():
    """The sum and the list length both hold when two guards share one list."""
    count_guard = Comparison(
        left=Aggregate(func="count", list_field="orders", ref_entity="Order",
                       value_field=None),
        op=CompOp.GTE,
        right=Literal(value=2),
    )
    qtys = _quantities([_sum_guard(), count_guard])
    assert len(qtys) >= 2, f"expected at least 2 members, got {len(qtys)}"
    assert sum(qtys) < THRESHOLD, f"sum({qtys})={sum(qtys)} breaks the sum guard"
    for q in qtys:
        assert q + 1 <= QTY_MAX


def test_an_unabsorbable_increment_raises_instead_of_emitting_a_bad_test():
    """A `[50, 50]` range with a +1 increment has an empty window and raises for a re-sample."""
    with pytest.raises(RuntimeError, match="cannot be seated at all"):
        _quantities([_sum_guard(threshold=500)], amount=1, minimum=50, maximum=50)


def test_the_aggregate_guard_lookup_finds_a_nested_sum():
    """The walker finds a sum guard whether or not the guards arrive And-flattened."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import And

    nested = And(conditions=(_sum_guard(),))
    assert tm._aggregate_guard_reads((nested,), "orders", "quantity") is not None
    assert tm._aggregate_guard_reads((nested,), "orders", "other") is None
    assert tm._aggregate_guard_reads((nested,), "audits", "quantity") is None
