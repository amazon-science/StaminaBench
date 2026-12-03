#!/usr/bin/env python3
"""A `sum(...)` guard-failure test is buildable when the summed field has a positive minimum.

For GT and GTE the violation is the empty list. For LT and LTE the members are clamped up to the
declared minimum, which only strengthens the violation.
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

THRESHOLD = 458.28
SUM_OPS = [CompOp.GT, CompOp.GTE, CompOp.LT, CompOp.LTE]


def _ir(minimum, maximum=824.0, field_type="float"):
    """Build a Batch owning a list of Recs, summed over Rec.weight."""
    rec = EntityDef(
        name="Rec",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "weight": FieldDef(
                name="weight", type=field_type, required=True,
                minimum=minimum, maximum=maximum,
            ),
        },
    )
    batch = EntityDef(
        name="Batch",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "records": FieldDef(name="records", type=ListType(of=RefType(entity="Rec"))),
        },
    )
    ir = IR(schema_version="1", name="t", enums={},
            entities={"Rec": rec, "Batch": batch}, analytics=[])
    return ir, batch


def _members(op, satisfying, minimum, maximum=824.0, field_type="float"):
    """Return the `weight` values of the prereq members built for this guard."""
    ir, batch = _ir(minimum, maximum, field_type)
    cond = Comparison(
        left=Aggregate(func="sum", list_field="records",
                       ref_entity="Rec", value_field="weight"),
        op=op,
        right=Literal(value=THRESHOLD),
    )
    steps = tm._build_prereq_steps((cond,), batch, ir, satisfying=satisfying)
    return [data["weight"] for _, data, _, _ in steps]


def _violates(op, total):
    return {
        CompOp.GT: not total > THRESHOLD,
        CompOp.GTE: not total >= THRESHOLD,
        CompOp.LT: not total < THRESHOLD,
        CompOp.LTE: not total <= THRESHOLD,
    }[op]


@pytest.mark.parametrize("op", SUM_OPS)
@pytest.mark.parametrize("minimum", [206.0, 1.0, 500.0])
def test_a_violating_suite_is_buildable_above_a_positive_minimum(op, minimum):
    """No member of the summed field can be zero."""
    members = _members(op, satisfying=False, minimum=minimum)
    for v in members:
        assert minimum <= v <= 824.0, f"member {v} outside [{minimum}, 824.0]"
    assert _violates(op, sum(members)), (
        f"sum({members})={sum(members)} does not violate {op.value} {THRESHOLD}"
    )


@pytest.mark.parametrize("op", SUM_OPS)
@pytest.mark.parametrize("minimum", [206.0, 1.0, 500.0])
def test_a_satisfying_suite_is_still_buildable(op, minimum):
    """The happy path must keep working, since both directions share the clamp."""
    members = _members(op, satisfying=True, minimum=minimum)
    for v in members:
        assert minimum <= v <= 824.0, f"member {v} outside [{minimum}, 824.0]"
    assert not _violates(op, sum(members)), (
        f"sum({members})={sum(members)} does not satisfy {op.value} {THRESHOLD}"
    )


@pytest.mark.parametrize("op", [CompOp.GT, CompOp.GTE])
def test_the_member_count_drops_to_zero_when_no_member_can_work(op):
    """With `minimum: 500.0`, only zero members violate `sum > 458.28`."""
    assert _members(op, satisfying=False, minimum=500.0) == []


@pytest.mark.parametrize("op", [CompOp.LT, CompOp.LTE])
def test_the_member_count_drops_to_zero_to_satisfy_an_upper_bound_guard(op):
    """With `minimum: 500.0`, only zero members satisfy `sum <= 458.28`."""
    assert _members(op, satisfying=True, minimum=500.0) == []


@pytest.mark.parametrize("op", SUM_OPS)
def test_a_field_reaching_zero_is_unaffected(op):
    """The violation still holds when the field can reach zero."""
    members = _members(op, satisfying=False, minimum=0.0)
    assert _violates(op, sum(members))


def test_an_int_field_gets_int_members():
    """Clamping to a float bound must not leak a float onto an int field."""
    for v in _members(CompOp.LT, satisfying=False, minimum=206, maximum=824, field_type="int"):
        assert isinstance(v, int), f"int field got {v!r}"
