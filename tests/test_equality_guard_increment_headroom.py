#!/usr/bin/env python3
"""An `== N` guard on a field the action also increments keeps its pinned seed.

The increment headroom passes leave a pinned value alone, for the entity's own field and for
for-each list members. An unsatisfiable pin is left to `conditions_satisfiable`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, EnumType, RefType, ListType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Comparison, FieldRef, Literal, CompOp, AnyAll,
    IncrementField, ForEachEffect, conditions_satisfiable,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
    generate_test_specs, ActionHappyPathTestSpec,
    _condition_pinned_value, _list_subcondition_pinned,
)


def _happy_spec(ir, entity_name, action_name):
    for spec in generate_test_specs(ir):
        if (isinstance(spec, ActionHappyPathTestSpec)
                and spec.action_name == action_name
                and spec.entity_name == entity_name):
            return spec
    raise AssertionError(f"no happy-path spec for {entity_name}.{action_name}")


def _invoice_ir(guard_value, maximum=5, amount=1):
    """Build an Invoice whose int field is both pinned by the guard and incremented."""
    invoice = EntityDef(name="Invoice", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "billing_status": FieldDef(name="billing_status", type="InvoiceBillingStatus",
                                   required=True, nullable=False),
        "reconciliation_attempts": FieldDef(
            name="reconciliation_attempts", type="int", minimum=0, maximum=maximum,
            required=True, nullable=False),
    })
    return IR(
        schema_version="1.0", name="billing", analytics=[],
        enums={"InvoiceBillingStatus": EnumType(
            name="InvoiceBillingStatus", values=["sent", "paid"])},
        entities={"Invoice": invoice},
        actions={"Invoice.pay": ActionDef(
            entity="Invoice", name="pay", status_field="billing_status",
            from_values=("sent",), target_value="paid",
            conditions=(Comparison(FieldRef(("this", "reconciliation_attempts")),
                                   CompOp.EQ, Literal(guard_value)),),
            effects=(IncrementField(field_name="reconciliation_attempts", amount=amount),))},
    )


def test_equality_guard_keeps_its_pinned_seed():
    spec = _happy_spec(_invoice_ir(0), "Invoice", "pay")
    assert spec.setup_data["reconciliation_attempts"] == 0, (
        "the == 0 guard was overwritten by the increment headroom pass, so GT 409s "
        f"its own happy path: {spec.setup_data['reconciliation_attempts']}"
    )


def test_the_asserted_result_matches_the_pinned_seed():
    """The asserted post-increment value is the pinned seed plus the amount."""
    spec = _happy_spec(_invoice_ir(0), "Invoice", "pay")
    code = spec.generate_code()
    assert 'reconciliation_attempts"] == 1' in code, code[-2000:]


def test_a_pin_in_the_middle_of_the_range_is_also_kept():
    spec = _happy_spec(_invoice_ir(2), "Invoice", "pay")
    assert spec.setup_data["reconciliation_attempts"] == 2


def test_a_float_pin_is_kept():
    invoice = EntityDef(name="Invoice", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "billing_status": FieldDef(name="billing_status", type="InvoiceBillingStatus",
                                   required=True, nullable=False),
        "late_fee": FieldDef(name="late_fee", type="float", minimum=0.0, maximum=500.0,
                             required=True, nullable=False),
    })
    ir = IR(schema_version="1.0", name="billing", analytics=[],
            enums={"InvoiceBillingStatus": EnumType(
                name="InvoiceBillingStatus", values=["sent", "paid"])},
            entities={"Invoice": invoice},
            actions={"Invoice.pay": ActionDef(
                entity="Invoice", name="pay", status_field="billing_status",
                from_values=("sent",), target_value="paid",
                conditions=(Comparison(FieldRef(("this", "late_fee")),
                                       CompOp.EQ, Literal(10.0)),),
                effects=(IncrementField(field_name="late_fee", amount=2.5),))})
    spec = _happy_spec(ir, "Invoice", "pay")
    assert spec.setup_data["late_fee"] == 10.0


def test_range_guards_still_get_headroom():
    """A `>=` guard still gets re-seated for headroom."""
    invoice = EntityDef(name="Invoice", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "billing_status": FieldDef(name="billing_status", type="InvoiceBillingStatus",
                                   required=True, nullable=False),
        "reconciliation_attempts": FieldDef(
            name="reconciliation_attempts", type="int", minimum=0, maximum=5,
            required=True, nullable=False),
    })
    ir = IR(schema_version="1.0", name="billing", analytics=[],
            enums={"InvoiceBillingStatus": EnumType(
                name="InvoiceBillingStatus", values=["sent", "paid"])},
            entities={"Invoice": invoice},
            actions={"Invoice.pay": ActionDef(
                entity="Invoice", name="pay", status_field="billing_status",
                from_values=("sent",), target_value="paid",
                conditions=(Comparison(FieldRef(("this", "reconciliation_attempts")),
                                       CompOp.GTE, Literal(1)),),
                effects=(IncrementField(field_name="reconciliation_attempts", amount=1),))})
    spec = _happy_spec(ir, "Invoice", "pay")
    seed = spec.setup_data["reconciliation_attempts"]
    assert seed >= 1, f"guard floor violated: {seed}"
    assert seed + 1 <= 5, f"no increment headroom: {seed}"


def test_satisfiability_owns_the_impossible_case():
    """`conditions_satisfiable` rejects `== 5` once a +1 increment tightens [0, 5] to [0, 4]."""
    conds = (Comparison(FieldRef(("this", "n")), CompOp.EQ, Literal(5)),)
    assert conditions_satisfiable(conds, {"this.n": "int"}, {"this.n": (0, 4)}) is False
    assert conditions_satisfiable(conds, {"this.n": "int"}, {"this.n": (0, 5)}) is True


def test_pinned_value_helper_reads_only_equality():
    conds = (
        Comparison(FieldRef(("this", "n")), CompOp.GTE, Literal(3)),
        Comparison(FieldRef(("this", "n")), CompOp.EQ, Literal(7)),
        Comparison(FieldRef(("this", "other")), CompOp.EQ, Literal(1)),
    )
    assert _condition_pinned_value("n", conds) == 7
    assert _condition_pinned_value("other", conds) == 1
    assert _condition_pinned_value("absent", conds) is None
    assert _condition_pinned_value("n", (conds[0],)) is None


def test_for_each_increment_over_a_pinned_member_field_keeps_the_seed():
    line = EntityDef(name="LineItem", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "retries": FieldDef(name="retries", type="int", minimum=0, maximum=4,
                            required=True, nullable=False),
    })
    invoice = EntityDef(name="Invoice", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "billing_status": FieldDef(name="billing_status", type="InvoiceBillingStatus",
                                   required=True, nullable=False),
        "lines": FieldDef(name="lines", type=ListType(of=RefType(entity="LineItem")),
                          required=True, nullable=False),
    })
    ir = IR(schema_version="1.0", name="billing", analytics=[],
            enums={"InvoiceBillingStatus": EnumType(
                name="InvoiceBillingStatus", values=["sent", "paid"])},
            entities={"LineItem": line, "Invoice": invoice},
            actions={"Invoice.pay": ActionDef(
                entity="Invoice", name="pay", status_field="billing_status",
                from_values=("sent",), target_value="paid",
                conditions=(AnyAll(quantifier="all", list_field="lines",
                                   ref_entity="LineItem",
                                   sub_condition=Comparison(FieldRef(("this", "retries")),
                                                            CompOp.EQ, Literal(0))),),
                effects=(ForEachEffect(list_field="lines", ref_entity="LineItem",
                                       effect=IncrementField(field_name="retries",
                                                             amount=1)),))})
    spec = _happy_spec(ir, "Invoice", "pay")
    line_prereqs = [d for ep, d in spec.prereq_steps if ep == "/lineitem"]
    assert line_prereqs, "expected LineItem prereqs"
    for d in line_prereqs:
        assert d["retries"] == 0, f"pinned member field re-seated to {d['retries']}"


def test_list_pinned_helper_reads_only_equality():
    pinned = AnyAll(quantifier="all", list_field="lines", ref_entity="LineItem",
                    sub_condition=Comparison(FieldRef(("this", "retries")),
                                             CompOp.EQ, Literal(0)))
    ranged = AnyAll(quantifier="all", list_field="lines", ref_entity="LineItem",
                    sub_condition=Comparison(FieldRef(("this", "retries")),
                                             CompOp.GTE, Literal(2)))
    assert _list_subcondition_pinned((pinned,), "lines", "retries") == 0
    assert _list_subcondition_pinned((ranged,), "lines", "retries") is None
    assert _list_subcondition_pinned((pinned,), "other_list", "retries") is None
