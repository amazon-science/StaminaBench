#!/usr/bin/env python3
"""Regression tests for the generation pipeline.

They pin schema-change validation, action endpoint codegen, sampler guardrails and the seeding of
happy-path and guard-violation test data.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, EnumType, RefType, ListType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, IncrementField, SetField, CrossEntityEffect, ForEachEffect,
    Comparison, Aggregate, FieldRef, Literal, CompOp,
    clamp_increment_amount,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import RenameEntity
from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.generators import generate_app, generate_models
from staminabench.benchmarks.restful_server_generation import llm_samplers


# --------------------------------------------------------------------------- #
# RenameEntity
# --------------------------------------------------------------------------- #

def _collision_ir():
    return IR(
        schema_version="1.0", name="t", analytics=[],
        enums={
            "RecordStatus": EnumType(name="RecordStatus", values=["a", "b"]),
            "RecordingStatus": EnumType(name="RecordingStatus", values=["x", "y"]),
        },
        entities={
            "Record": EntityDef(name="Record", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "state": FieldDef(name="state", type="RecordStatus"),
            }),
            "Recording": EntityDef(name="Recording", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "state": FieldDef(name="state", type="RecordingStatus"),
            }),
        },
    )


def test_rename_entity_does_not_corrupt_prefix_colliding_enum():
    res = RenameEntity(old_name="Record", new_name="Archive").apply(_collision_ir(), None)
    # The renamed entity's own enum is renamed...
    assert "ArchiveStatus" in res.new_ir.enums
    assert res.new_ir.entities["Archive"].fields["state"].type == "ArchiveStatus"
    # ...but the prefix-colliding sibling's enum is untouched.
    assert "RecordingStatus" in res.new_ir.enums
    assert res.new_ir.entities["Recording"].fields["state"].type == "RecordingStatus"


def test_rename_entity_asserts_fresh_target_name():
    with pytest.raises(AssertionError):
        RenameEntity(old_name="Record", new_name="Recording").apply(_collision_ir(), None)


# --------------------------------------------------------------------------- #
# Atomic two-phase action endpoint
# --------------------------------------------------------------------------- #

def _cross_effect_ir():
    return IR(
        schema_version="1.0", name="t", enums={}, analytics=[],
        entities={
            "Order": EntityDef(name="Order", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "status": FieldDef(name="status", type="string"),
                "payment": FieldDef(name="payment", type=RefType(entity="Payment")),
                "items": FieldDef(name="items", type=ListType(of=RefType(entity="Item"))),
            }),
            "Payment": EntityDef(name="Payment", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "amount": FieldDef(name="amount", type="int", minimum=0, maximum=100),
            }),
            "Item": EntityDef(name="Item", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "qty": FieldDef(name="qty", type="int", minimum=0, maximum=10),
            }),
        },
        actions={
            "Order.finalize": ActionDef(
                entity="Order", name="finalize", status_field="status",
                from_values=("open",), target_value="done",
                effects=(
                    CrossEntityEffect(ref_field="payment", ref_entity="Payment",
                                      effect=IncrementField(field_name="amount", amount=50)),
                    ForEachEffect(list_field="items", ref_entity="Item",
                                  effect=IncrementField(field_name="qty", amount=3)),
                ),
            ),
        },
    )


def test_cross_entity_effects_are_bounds_guarded():
    code = generate_app(_cross_effect_ir())
    # Both cross-entity and for-each effects emit a 409 bounds check.
    assert code.count('Effect on amount would violate field constraints') == 1
    assert code.count('Effect on qty would violate field constraints') == 1


def test_action_validates_before_mutating():
    """All checks (raises) must precede all repo updates — atomic semantics."""
    code = generate_app(_cross_effect_ir())
    body = code[code.index("def finalize_order"):]
    body = body[:body.index("return repos['Order']")]
    last_raise = body.rindex("raise HTTPException(status_code=409")
    first_update = body.index(".update(")
    assert last_raise < first_update, "a cross-entity update happens before a bounds check"


def _two_effects_same_ref_ir():
    """Build an action with two cross-entity effects on one ref field, an increment and a set."""
    return IR(
        schema_version="1.0", name="t", enums={}, analytics=[],
        entities={
            "Reservation": EntityDef(name="Reservation", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "status": FieldDef(name="status", type="string"),
                "customer_ref": FieldDef(name="customer_ref",
                                         type=RefType(entity="Customer", nullable=True),
                                         required=False, nullable=True),
            }),
            "Customer": EntityDef(name="Customer", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "total": FieldDef(name="total", type="int", minimum=0, maximum=10000),
                "note": FieldDef(name="note", type="string"),
            }),
        },
        actions={
            "Reservation.complete": ActionDef(
                entity="Reservation", name="complete", status_field="status",
                from_values=("open",), target_value="done",
                effects=(
                    CrossEntityEffect(ref_field="customer_ref", ref_entity="Customer",
                                      effect=IncrementField(field_name="total", amount=1)),
                    CrossEntityEffect(ref_field="customer_ref", ref_entity="Customer",
                                      effect=SetField(field_name="note", value=Literal("x"))),
                ),
            ),
        },
    )


def test_cross_entity_effects_same_ref_no_lost_update():
    """Each cross-entity apply re-fetches its entity so sibling effects do not lose updates."""
    code = generate_app(_two_effects_same_ref_ir())
    body = code[code.index("def complete_reservation"):]
    body = body[:body.index("updated = item.model_copy")]
    assert "_ce_cur_0 = repos['Customer'].get(" in body
    assert "_ce_cur_1 = repos['Customer'].get(" in body
    # The composed value parenthesises the increment as (_ce_cur_0.total) + 1.
    assert "_ce_cur_0.model_copy" in body and "(_ce_cur_0.total) + 1" in body
    assert "_ce_cur_1.model_copy" in body and '"note":' in body
    # A stale `total` in the second update would revert the increment.
    assert "_ce_cur_1.total" not in body


# --------------------------------------------------------------------------- #
# Same-field effects accumulate
# --------------------------------------------------------------------------- #

def test_same_field_increments_accumulate():
    ir = IR(
        schema_version="1.0", name="t", enums={}, analytics=[],
        entities={"C": EntityDef(name="C", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "status": FieldDef(name="status", type="string"),
            "count": FieldDef(name="count", type="int", minimum=0, maximum=100),
        })},
        actions={"C.bump": ActionDef(
            entity="C", name="bump", status_field="status",
            from_values=("a",), target_value="b",
            effects=(IncrementField(field_name="count", amount=5),
                     IncrementField(field_name="count", amount=3)),
        )},
    )
    code = generate_app(ir)
    # Single composed value (5+3), single bounds check, single update-dict entry.
    assert "+ 5) + 3" in code
    assert code.count("Effect on count would violate field constraints") == 1
    assert code.count('"count":') == 1


# --------------------------------------------------------------------------- #
# sum-aggregate single lookup
# --------------------------------------------------------------------------- #

def test_sum_aggregate_single_lookup():
    ir = IR(
        schema_version="1.0", name="t", enums={}, analytics=[],
        entities={
            "Cart": EntityDef(name="Cart", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "status": FieldDef(name="status", type="string"),
                "lines": FieldDef(name="lines", type=ListType(of=RefType(entity="Line"))),
            }),
            "Line": EntityDef(name="Line", fields={
                "id": FieldDef(name="id", type="string", primary=True),
                "price": FieldDef(name="price", type="int"),
            }),
        },
        actions={"Cart.checkout": ActionDef(
            entity="Cart", name="checkout", status_field="status",
            from_values=("open",), target_value="paid",
            conditions=(Comparison(
                left=Aggregate(func="sum", list_field="lines", ref_entity="Line", value_field="price"),
                op=CompOp.GT, right=Literal(value=0),
            ),),
        )},
    )
    code = generate_app(ir)
    checkout = code[code.index("def checkout_cart"):]
    checkout = checkout[:checkout.index("return repos")]
    # The aggregate must fetch each referenced Line at most once.
    assert checkout.count("repos['Line'].get(") == 1


# --------------------------------------------------------------------------- #
# LLM sampler casts int-field bounds back to int
# --------------------------------------------------------------------------- #

def test_int_field_bounds_cast_to_int():
    spec = llm_samplers.FieldSpec(name="calories", type="int", minimum=0, maximum=2000)
    fd = llm_samplers._field_spec_to_field_def(spec)
    assert isinstance(fd.minimum, int) and not isinstance(fd.minimum, bool)
    assert isinstance(fd.maximum, int) and not isinstance(fd.maximum, bool)
    assert fd.minimum == 0 and fd.maximum == 2000


def test_float_field_bounds_preserved():
    spec = llm_samplers.FieldSpec(name="ratio", type="float", minimum=0, maximum=1.5)
    fd = llm_samplers._field_spec_to_field_def(spec)
    assert isinstance(fd.minimum, float)
    assert isinstance(fd.maximum, float)
    assert fd.maximum == 1.5


def test_field_name_with_leading_space_rejected():
    # An LLM-sampled field name with a leading space (' hourly_rate') is emitted verbatim
    # as a model attribute; codegen then produces `    + ' hourly_rate'` = 5-space indent
    # -> IndentationError -> GT server won't import -> "server not ready". Reject it so the
    # sampler re-samples.
    assert llm_samplers._field_spec_to_field_def(
        llm_samplers.FieldSpec(name=" hourly_rate", type="float")
    ) is None
    assert llm_samplers._field_spec_to_field_def(
        llm_samplers.FieldSpec(name="has space", type="int")
    ) is None
    # A clean name still passes.
    assert llm_samplers._field_spec_to_field_def(
        llm_samplers.FieldSpec(name="hourly_rate", type="float")
    ) is not None


def test_is_valid_py_identifier_guard():
    valid = llm_samplers._is_valid_py_identifier
    assert valid("hourly_rate")
    assert not valid(" hourly_rate")   # leading space
    assert not valid("hourly rate")    # internal space
    assert not valid("class")          # python keyword
    assert not valid("")               # empty


def test_add_action_rejects_non_identifier_action_name():
    # action_name becomes a Python def name (f"{action.name}_{entity}") in codegen;
    # a space would yield `def cancel order_order(...)` -> SyntaxError -> import fail.
    ir = IR(
        schema_version="1.0", name="t",
        enums={"OrderStatus": EnumType(name="OrderStatus", values=("pending", "done"))},
        analytics=[],
        entities={"Order": EntityDef(name="Order", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "status": FieldDef(name="status", type="OrderStatus", required=True, default="pending"),
        })},
        actions={},
    )
    bad = llm_samplers.ChangeItem(
        type="add_action",
        action=llm_samplers.ActionSpec(
            entity_name="Order", action_name="cancel order", status_field="status",
            from_values=["pending"], target_value="done",
        ),
    )
    assert llm_samplers.change_item_to_change_spec(bad, ir) is None
    good = llm_samplers.ChangeItem(
        type="add_action",
        action=llm_samplers.ActionSpec(
            entity_name="Order", action_name="cancel_order", status_field="status",
            from_values=["pending"], target_value="done",
        ),
    )
    assert llm_samplers.change_item_to_change_spec(good, ir) is not None


def test_change_constraint_int_bounds_cast_to_int():
    ir = IR(
        schema_version="1.0", name="t", enums={}, analytics=[],
        entities={"Meal": EntityDef(name="Meal", fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "calories": FieldDef(name="calories", type="int", minimum=0, maximum=1000),
        })},
    )
    item = llm_samplers.ChangeItem(
        type="change_constraint", target_entity="Meal", field_name="calories",
        new_minimum=0, new_maximum=2500,
    )
    cs = llm_samplers.change_item_to_change_spec(item, ir)
    assert isinstance(cs.new_minimum, int)
    assert isinstance(cs.new_maximum, int)
    assert cs.new_maximum == 2500


# --------------------------------------------------------------------------- #
# prereq-clamp test-data functions re-coerce int after clamping
# --------------------------------------------------------------------------- #

def test_clamp_increment_amount_int_field():
    fd = FieldDef(name="x", type="int", minimum=0, maximum=10)
    # Amount exceeding the span is clamped to the span and stays int.
    out = clamp_increment_amount(50, fd)
    assert out == 10 and isinstance(out, int)
    out = clamp_increment_amount(-50, fd)
    assert out == -10 and isinstance(out, int)
    # Within range is untouched.
    assert clamp_increment_amount(3, fd) == 3


def test_clamp_increment_amount_unbounded_field():
    fd = FieldDef(name="x", type="int")  # no min/max
    assert clamp_increment_amount(999, fd) == 999


def test_clamp_increment_amount_one_sided_bounds():
    """A field with only a maximum (or only a minimum) must still clamp, else the
    runtime guard on that single bound makes the happy path unsatisfiable.

    Mirrors _give_increment_headroom's effective range: [min or 0, max or lo+1000].
    """
    # max-only: positive amount clamps to (max - 0).
    fd_max = FieldDef(name="x", type="int", maximum=2000)
    assert clamp_increment_amount(5000, fd_max) == 2000
    # A negative amount is unconstrained by a max alone (min side is open → no clamp).
    assert clamp_increment_amount(-5, fd_max) == -5
    # min-only: negative amount clamps to -((lo+1000) - lo) == -1000.
    fd_min = FieldDef(name="x", type="int", minimum=10)
    assert clamp_increment_amount(-5000, fd_min) == -1000
    assert clamp_increment_amount(5, fd_min) == 5
    # float bounds preserve float type.
    fd_f = FieldDef(name="x", type="float", minimum=0.0, maximum=1.0)
    out = clamp_increment_amount(9.0, fd_f)
    assert out == 1.0 and isinstance(out, float)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def test_satisfy_condition_keeps_int_on_float_bound():
    """An int field with a float bound (maximum=2000.0) must yield an int after clamp."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model
    entity = EntityDef(name="Meal", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "cal": FieldDef(name="cal", type="int", minimum=0.0, maximum=2000.0),
    })
    ir = IR(schema_version="1.0", name="t", enums={}, analytics=[], entities={"Meal": entity})
    # Want cal >= 3000, but max is 2000.0 → clamps to 2000, must be int.
    cond = Comparison(left=FieldRef(path=["this", "cal"]), op=CompOp.GTE, right=Literal(value=3000))
    data = {"cal": 0}
    with pytest.raises(RuntimeError):
        # 2000 < 3000 so it can't satisfy; but the point is it clamped to int 2000 first.
        test_model._satisfy_condition(data, cond, entity, ir)
    assert _is_int(data["cal"]) and data["cal"] == 2000


def test_satisfy_multiple_conditions_neq_does_not_clobber():
    """A NEQ guard must not overwrite a value that sibling GTE and LTE guards already set."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model
    entity = EntityDef(name="MS", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "cost": FieldDef(name="cost", type="float", minimum=0.0),
    })
    ir = IR(schema_version="1.0", name="t", enums={}, analytics=[], entities={"MS": entity})
    conds = (
        Comparison(left=FieldRef(path=["this", "cost"]), op=CompOp.LTE, right=Literal(value=50000.0)),
        Comparison(left=FieldRef(path=["this", "cost"]), op=CompOp.GTE, right=Literal(value=100.0)),
        Comparison(left=FieldRef(path=["this", "cost"]), op=CompOp.NEQ, right=Literal(value=0.0)),
    )
    data = test_model._make_condition_satisfying_data({"cost": 0.0}, conds, entity, ir)
    cost = data["cost"]
    assert cost <= 50000.0 and cost >= 100.0 and cost != 0.0, f"cost={cost} violates a guard"


def test_for_each_increment_over_condition_list_has_headroom():
    """Prereqs built by a count guard on the for-each list also get increment headroom."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model
    # Neither prereq on 'shifts' has headroom for +0.5 under 24.0.
    ref_entity = "Shift"
    prereqs_raw = [
        ("/shift", {"id": "_prereq_0", "hours": 23.9}, "shifts", "_prereq_0"),
        ("/shift", {"id": "_prereq_1", "hours": 23.8}, "shifts", "_prereq_1"),
    ]
    entity = EntityDef(name="Item", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "shifts": FieldDef(name="shifts", type=ListType(of=RefType(entity="Shift"))),
    })
    shift = EntityDef(name="Shift", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "hours": FieldDef(name="hours", type="float", minimum=0.5, maximum=24.0),
    })
    ir = IR(schema_version="1.0", name="t", enums={}, analytics=[],
            entities={"Item": entity, "Shift": shift})
    action = ActionDef(
        entity="Item", name="approve", status_field="status",
        from_values=("a",), target_value="b",
        conditions=(Comparison(left=Aggregate(func="count", list_field="shifts", ref_entity="Shift"),
                               op=CompOp.GTE, right=Literal(value=5)),),
        effects=(ForEachEffect(list_field="shifts", ref_entity="Shift",
                               effect=IncrementField(field_name="hours", amount=0.5)),),
    )
    test_model._give_cross_entity_increment_headroom(action, prereqs_raw, ir)
    for _, data, _, _ in prereqs_raw:
        assert data["hours"] + 0.5 <= 24.0, f"hours={data['hours']} has no headroom for +0.5"


def test_datetime_guard_condition_violate_and_satisfy():
    """Guard conditions on datetime fields (>, >=, <, <=) must build violating and
    satisfying test data without crashing (the value is a string, not a number)."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model

    entity = EntityDef(name="Ev", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "at": FieldDef(name="at", type="datetime"),
    })
    ir = IR(schema_version="1.0", name="t", enums={}, analytics=[], entities={"Ev": entity})
    threshold = "2023-06-15 12:00:00"

    def _holds(op, value):
        return {
            CompOp.GT: value > threshold,
            CompOp.GTE: value >= threshold,
            CompOp.LT: value < threshold,
            CompOp.LTE: value <= threshold,
        }[op]

    for op in (CompOp.GT, CompOp.GTE, CompOp.LT, CompOp.LTE):
        cond = Comparison(left=FieldRef(path=["this", "at"]), op=op, right=Literal(value=threshold))
        # Violating data must NOT satisfy the condition.
        v = test_model._make_condition_violating_data({"at": threshold}, cond, entity, ir)
        assert v is not None and not _holds(op, v["at"]), f"{op} violate produced satisfying value"
        # Satisfying data must satisfy the condition.
        s = {"at": "2020-01-01 00:00:00"}
        test_model._satisfy_condition(s, cond, entity, ir)
        assert _holds(op, s["at"]), f"{op} satisfy produced violating value"


def test_make_condition_violating_data_keeps_int_on_float_bound():
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model
    entity = EntityDef(name="Meal", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "cal": FieldDef(name="cal", type="int", minimum=0.0, maximum=2000.0),
    })
    ir = IR(schema_version="1.0", name="t", enums={}, analytics=[], entities={"Meal": entity})
    # Violate cal < 10 → wants a large value, clamped to max 2000.0 → must stay int.
    cond = Comparison(left=FieldRef(path=["this", "cal"]), op=CompOp.LT, right=Literal(value=10))
    out = test_model._make_condition_violating_data({"cal": 0}, cond, entity, ir)
    assert out is not None
    assert _is_int(out["cal"])


# --------------------------------------------------------------------------- #
# Initial-spec analytics validation
# --------------------------------------------------------------------------- #

def _initial_output(analytics_field, field_type="int"):
    return llm_samplers.InitialSpecOutput(
        system_description="test",
        entities=[
            llm_samplers.EntitySpec(
                name="Widget",
                fields=[llm_samplers.FieldSpec(name="weight", type=field_type)],
            )
        ],
        analytics=[
            llm_samplers.AnalyticsSpec(entity_name="Widget", operation="sum", field_name=analytics_field)
        ],
    )


def test_analytics_sum_requires_existing_field():
    err = llm_samplers.validate_initial_spec(_initial_output("nonexistent"))
    assert err is not None and "unknown field" in err


def test_analytics_sum_requires_numeric_field():
    err = llm_samplers.validate_initial_spec(_initial_output("weight", field_type="string"))
    assert err is not None and "numeric" in err


def test_analytics_sum_accepts_numeric_field():
    assert llm_samplers.validate_initial_spec(_initial_output("weight", field_type="int")) is None


def test_initial_spec_rejects_duplicate_enum_values():
    output = llm_samplers.InitialSpecOutput(
        system_description="test",
        entities=[
            llm_samplers.EntitySpec(
                name="Widget",
                fields=[llm_samplers.FieldSpec(name="weight", type="int")],
                enum_fields=[llm_samplers.EnumFieldSpec(
                    field_name="status", enum_name="WidgetStatus",
                    values=["a", "a", "b"], default_value="a",
                )],
            )
        ],
        analytics=[],
    )
    err = llm_samplers.validate_initial_spec(output)
    assert err is not None and "duplicate" in err.lower()


# --------------------------------------------------------------------------- #
# On a live server an out-of-bounds action returns 409 and mutates nothing
# --------------------------------------------------------------------------- #

def test_cross_entity_bounds_atomic_e2e():
    import socket
    import subprocess
    import tempfile
    import time

    requests = pytest.importorskip("requests")
    from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.generators import (
        generate_models, generate_repository,
    )

    ir = _cross_effect_ir()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        app_dir = tmp / "app"
        app_dir.mkdir()
        (app_dir / "__init__.py").write_text("")
        (app_dir / "models.py").write_text(generate_models(ir))
        (app_dir / "main.py").write_text(generate_app(ir))
        (app_dir / "repository.py").write_text(generate_repository(ir))

        with socket.socket() as s:
            s.bind(("", 0))
            port = s.getsockname()[1]
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--host", "127.0.0.1"],
            cwd=str(tmp), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(20):
                time.sleep(0.5)
                if proc.poll() is not None:
                    raise RuntimeError("server exited")
                try:
                    requests.get(f"{base}/order", timeout=1)
                    break
                except requests.ConnectionError:
                    continue
            else:
                raise RuntimeError("server didn't start")

            # Payment.amount is near its max so the +50 cross-entity effect would exceed 100.
            requests.post(f"{base}/payment", json={"id": "p1", "amount": 80})
            requests.post(f"{base}/item", json={"id": "i1", "qty": 1})
            requests.post(f"{base}/order", json={
                "id": "o1", "status": "open", "payment": "p1", "items": ["i1"],
            })

            r = requests.post(f"{base}/order/o1/finalize")
            assert r.status_code == 409, f"expected 409, got {r.status_code}: {r.text}"

            # Atomic: nothing changed — payment, item, and order status are untouched.
            assert requests.get(f"{base}/payment/p1").json()["amount"] == 80
            assert requests.get(f"{base}/item/i1").json()["qty"] == 1
            assert requests.get(f"{base}/order/o1").json()["status"] == "open"

            # Lower the payment so the effect fits — now the action succeeds and applies all.
            pr = requests.patch(f"{base}/payment/p1", json={"id": "p1", "amount": 40})
            assert pr.status_code == 200, f"patch failed: {pr.status_code} {pr.text}"
            assert requests.get(f"{base}/payment/p1").json()["amount"] == 40
            r = requests.post(f"{base}/order/o1/finalize")
            assert r.status_code == 200, f"expected 200, got {r.status_code}: {r.text}"
            assert requests.get(f"{base}/payment/p1").json()["amount"] == 90
            assert requests.get(f"{base}/item/i1").json()["qty"] == 4
            assert requests.get(f"{base}/order/o1").json()["status"] == "done"
        finally:
            proc.kill()
            proc.wait(timeout=5)


# --------------------------------------------------------------------------- #
# Adversarial pass (2026-06-08): impossible / unbounded / crash-inducing inputs
# an LLM could realistically emit, caught at the validation gates.
# --------------------------------------------------------------------------- #

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    conditions_satisfiable, validate_arith_expr, ArithExpr,
)


def test_satisfiable_rejects_conflicting_eq():
    """Two different EQ values on one field can never both hold."""
    a = Comparison(FieldRef(["this", "amount"]), CompOp.EQ, Literal(100))
    b = Comparison(FieldRef(["this", "amount"]), CompOp.EQ, Literal(200))
    assert conditions_satisfiable((a, b)) is False
    # A single EQ, or two equal EQs, is fine.
    assert conditions_satisfiable((a,)) is True
    assert conditions_satisfiable((a, Comparison(FieldRef(["this", "amount"]), CompOp.EQ, Literal(100)))) is True


def test_satisfiable_rejects_eq_neq_contradiction():
    """x == v contradicts x != v on the same field."""
    eq = Comparison(FieldRef(["this", "amount"]), CompOp.EQ, Literal(50))
    neq = Comparison(FieldRef(["this", "amount"]), CompOp.NEQ, Literal(50))
    assert conditions_satisfiable((eq, neq)) is False
    # x != v with a range that has room elsewhere stays satisfiable.
    gt = Comparison(FieldRef(["this", "amount"]), CompOp.GT, Literal(0))
    assert conditions_satisfiable((gt, neq)) is True


def test_satisfiable_detects_contradictory_datetime_bounds():
    """Contradictory datetime bounds, compared as canonical strings, are unsatisfiable."""
    lte = Comparison(FieldRef(["this", "end_default"]), CompOp.LTE, Literal("2020-09-24 23:07:54"))
    gte = Comparison(FieldRef(["this", "end_default"]), CompOp.GTE, Literal("2021-04-07 22:46:05"))
    assert conditions_satisfiable((lte, gte)) is False
    lo = Comparison(FieldRef(["this", "end_default"]), CompOp.GTE, Literal("2020-01-01 00:00:00"))
    hi = Comparison(FieldRef(["this", "end_default"]), CompOp.LTE, Literal("2021-12-31 00:00:00"))
    assert conditions_satisfiable((lo, hi)) is True
    assert conditions_satisfiable((lte,)) is True
    eq = Comparison(FieldRef(["this", "end_default"]), CompOp.EQ, Literal("2022-01-01 00:00:00"))
    assert conditions_satisfiable((eq, hi)) is False


def test_validate_arith_expr_rejects_division():
    """Division is excluded (divisor can be 0 -> unguardable ZeroDivisionError)."""
    assert validate_arith_expr("this.a * this.b") is True
    assert validate_arith_expr("this.a + this.b - 3") is True
    assert validate_arith_expr("this.a / this.b") is False
    assert validate_arith_expr("this.a / 2") is False


def _arith_entity():
    return EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "price": FieldDef(name="price", type="float"),
        "qty": FieldDef(name="qty", type="int"),
        "label": FieldDef(name="label", type="string"),
    })


def test_llm_arith_effect_rejects_division_and_bad_refs():
    from staminabench.benchmarks.restful_server_generation.llm_samplers import (
        _effect_spec_to_effect, EffectSpec,
    )
    ent = _arith_entity()
    ir = IR(schema_version="0.1", name="t", enums={}, entities={"Order": ent},
            analytics=[], actions={})
    price = ent.fields["price"]

    def mk(value):
        return _effect_spec_to_effect(
            EffectSpec(field_name="price", effect_type="set", value=value),
            price, entity=ent, ir=ir,
        )

    assert isinstance(mk("this.qty * 2"), SetField)         # valid
    assert mk("this.price / this.qty") is None              # division
    assert mk("this.nonexistent * 2") is None               # unknown field
    assert mk("this.label * 2") is None                     # non-numeric field


def _cart_ir():
    cart = EntityDef(name="Cart", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "items": FieldDef(name="items", type=ListType(of=RefType(entity="Item"))),
    })
    item = EntityDef(name="Item", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "value": FieldDef(name="value", type="int", minimum=0, maximum=100),
    })
    ir = IR(schema_version="0.1", name="t", enums={},
            entities={"Cart": cart, "Item": item}, analytics=[], actions={})
    return cart, ir


def test_llm_count_threshold_guardrails():
    from staminabench.benchmarks.restful_server_generation.llm_samplers import (
        _parse_condition_spec, ConditionSpec,
    )
    cart, ir = _cart_ir()

    def cnt(op, v):
        return _parse_condition_spec(
            ConditionSpec(condition_type="aggregate", aggregate_func="count",
                          list_field="items", operator=op, value=v),
            cart, ir,
        )

    assert cnt(">=", 0) is None         # tautology (count always >= 0)
    assert cnt("<", -1) is None         # impossible
    assert cnt(">=", 1_000_000) is None  # absurd prereq count
    assert isinstance(cnt(">=", 2), Comparison)  # reasonable
    assert isinstance(cnt("==", 3), Comparison)


def test_llm_sum_threshold_guardrails():
    from staminabench.benchmarks.restful_server_generation.llm_samplers import (
        _parse_condition_spec, ConditionSpec,
    )
    cart, ir = _cart_ir()

    def s(op, v):
        return _parse_condition_spec(
            ConditionSpec(condition_type="aggregate", aggregate_func="sum",
                          list_field="items", aggregate_value_field="value",
                          operator=op, value=v),
            cart, ir,
        )

    # value max=100, 2 prereq items -> achievable sum <= 200.
    assert s(">", 1_000_000) is None    # unreachable
    assert s(">", -5) is None           # tautology
    assert isinstance(s(">", 50), Comparison)  # reachable


# --------------------------------------------------------------------------- #
# Tightening field bounds must not strand an existing action effect
# --------------------------------------------------------------------------- #

def _ir_with_effect(effect):
    entity = EntityDef(name="UserSettings", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "likes": FieldDef(name="likes", type="int", minimum=0, maximum=1000),
        "status": FieldDef(name="status", type="UserSettingsStatus",
                           default="active"),
    })
    action = ActionDef(
        entity="UserSettings", name="deactivate", status_field="status",
        from_values=("suspended",), target_value="pending",
        effects=(effect,),
    )
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"UserSettingsStatus": EnumType(
                name="UserSettingsStatus", values=["active", "suspended", "pending"])},
            entities={"UserSettings": entity},
            actions={"UserSettings.deactivate": action})
    return ir


def _apply_constraint(ir, **kwargs):
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
        ChangeValueConstraint,
    )
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import (
        DepBuilder,
    )
    change = ChangeValueConstraint(
        entity_name="UserSettings", field_name="likes", **kwargs)
    graph = DepBuilder().build(ir)
    return change.apply(ir, graph)


def test_tighten_bounds_rejects_stranded_setfield():
    # The composed-chain check reports a stranded literal as "leaves no starting value".
    # SetField sets likes=144; tightening minimum to 200 strands it.
    ir = _ir_with_effect(SetField(field_name="likes", value=Literal(value=144)))
    with pytest.raises(ValueError, match="leaves no starting value"):
        _apply_constraint(ir, new_minimum=200)
    # max below the literal also strands it.
    with pytest.raises(ValueError, match="leaves no starting value"):
        _apply_constraint(ir, new_maximum=100)
    # A tighten that still contains 144 is fine.
    res = _apply_constraint(ir, new_minimum=100, new_maximum=500)
    assert res.new_ir.entities["UserSettings"].fields["likes"].minimum == 100


def test_tighten_bounds_rejects_stranded_increment():
    # Increment by 600 needs >=600 headroom; squeezing the range to [0,100] leaves none.
    ir = _ir_with_effect(IncrementField(field_name="likes", amount=600))
    with pytest.raises(ValueError, match="leaves no starting value"):
        _apply_constraint(ir, new_minimum=0, new_maximum=100)
    # A range that still admits the increment is fine.
    res = _apply_constraint(ir, new_minimum=0, new_maximum=900)
    assert res.new_ir.entities["UserSettings"].fields["likes"].maximum == 900


def test_tighten_bounds_allows_arith_and_other_fields():
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import ArithExpr
    # ArithExpr effects are intentionally unguarded — tightening must not reject them.
    ir = _ir_with_effect(SetField(field_name="likes", value=ArithExpr(src="this.likes * 2")))
    res = _apply_constraint(ir, new_minimum=200)
    assert res.new_ir.entities["UserSettings"].fields["likes"].minimum == 200


# --------------------------------------------------------------------------- #
# Cross-entity / for-each IncrementField needs headroom on the prereq entity
# (2026-06-09): the GT action 409s if a cross-entity/for-each numeric effect would
# push the referenced field out of bounds, but the prereq entity was seeded with a
# random in-bounds value. A value near the max + a positive increment tripped the
# guard -> GT 409'd on its own happy path. Reproduced end-to-end (server returned
# 'Effect on <field> would violate field constraints'). The happy-path prereq data
# now gets headroom mirroring same-entity _give_increment_headroom.
# --------------------------------------------------------------------------- #

def _happy_spec(ir, action_key):
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
        generate_test_specs, ActionHappyPathTestSpec,
    )
    action = ir.actions[action_key]
    for spec in generate_test_specs(ir):
        if (isinstance(spec, ActionHappyPathTestSpec)
                and spec.action_name == action.name
                and spec.entity_name == action.entity):
            return spec
    raise AssertionError("no happy-path spec found")


def test_cross_entity_increment_prereq_has_headroom():
    payment = EntityDef(name="Payment", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "balance": FieldDef(name="balance", type="int", minimum=0, maximum=10,
                            required=True, nullable=False),
    })
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True, nullable=False),
        "payment": FieldDef(name="payment", type=RefType(entity="Payment"),
                            required=True, nullable=False),
    })
    ir = IR(schema_version="1.0", name="shop", analytics=[],
            enums={"OrderStatus": EnumType(name="OrderStatus", values=["pending", "paid"])},
            entities={"Payment": payment, "Order": order},
            actions={"Order.pay": ActionDef(
                entity="Order", name="pay", status_field="status",
                from_values=("pending",), target_value="paid",
                effects=(CrossEntityEffect(ref_field="payment", ref_entity="Payment",
                                           effect=IncrementField(field_name="balance", amount=5)),))})
    spec = _happy_spec(ir, "Order.pay")
    # Find the Payment prereq and assert balance + 5 stays within [0, 10].
    payment_prereqs = [d for ep, d in spec.prereq_steps if ep == "/payment"]
    assert payment_prereqs, "expected a Payment prereq"
    for d in payment_prereqs:
        assert d["balance"] + 5 <= 10, f"no headroom: balance={d['balance']}"


def test_for_each_increment_prereq_has_headroom():
    item = EntityDef(name="Item", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "stock": FieldDef(name="stock", type="int", minimum=0, maximum=8,
                          required=True, nullable=False),
    })
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True, nullable=False),
        "items": FieldDef(name="items", type=ListType(of=RefType(entity="Item")),
                          required=True, nullable=False),
    })
    ir = IR(schema_version="1.0", name="shop", analytics=[],
            enums={"OrderStatus": EnumType(name="OrderStatus", values=["pending", "shipped"])},
            entities={"Item": item, "Order": order},
            actions={"Order.ship": ActionDef(
                entity="Order", name="ship", status_field="status",
                from_values=("pending",), target_value="shipped",
                effects=(ForEachEffect(list_field="items", ref_entity="Item",
                                       effect=IncrementField(field_name="stock", amount=3)),))})
    spec = _happy_spec(ir, "Order.ship")
    item_prereqs = [d for ep, d in spec.prereq_steps if ep == "/item"]
    assert item_prereqs, "expected Item prereqs"
    for d in item_prereqs:
        assert d["stock"] + 3 <= 8, f"no headroom: stock={d['stock']}"


# --------------------------------------------------------------------------- #
# False-negative and crash sources
# --------------------------------------------------------------------------- #

def test_llm_cross_entity_setfield_literal_is_clamped():
    # The GT bounds-guards cross-entity numeric effects, so an out-of-range SetField
    # literal would 409 the action on its own happy path. The same-entity path clamps;
    # the cross-entity path must too.
    from staminabench.benchmarks.restful_server_generation.llm_samplers import (
        _effect_spec_to_effect, EffectSpec,
    )
    payment = EntityDef(name="Payment", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "balance": FieldDef(name="balance", type="int", minimum=0, maximum=100,
                            required=True, nullable=False)})
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True, nullable=False),
        "payment": FieldDef(name="payment", type=RefType(entity="Payment"),
                            required=True, nullable=False)})
    ir = IR(schema_version="1.0", name="s", analytics=[],
            enums={"OrderStatus": EnumType(name="OrderStatus", values=["a", "b"])},
            entities={"Payment": payment, "Order": order}, actions={})
    spec = EffectSpec(field_name="balance", effect_type="cross_entity", ref_field="payment",
                      target_entity_field="balance", target_effect_type="set", target_value=99999)
    eff = _effect_spec_to_effect(spec, order.fields["payment"], order, ir)
    assert isinstance(eff, CrossEntityEffect)
    assert eff.effect.value.value == 100  # clamped to maximum
    # Below-min clamps up too.
    spec_lo = EffectSpec(field_name="balance", effect_type="cross_entity", ref_field="payment",
                         target_entity_field="balance", target_effect_type="set", target_value=-50)
    assert _effect_spec_to_effect(spec_lo, order.fields["payment"], order, ir).effect.value.value == 0


def test_llm_addfield_rejects_impossible_bounds():
    from staminabench.benchmarks.restful_server_generation.llm_samplers import (
        _field_spec_to_field_def, FieldSpec,
    )
    assert _field_spec_to_field_def(FieldSpec(name="qty", type="int", minimum=100, maximum=10)) is None
    assert _field_spec_to_field_def(FieldSpec(name="px", type="float", minimum=5.0, maximum=1.0)) is None
    assert _field_spec_to_field_def(FieldSpec(name="nm", type="string", min_len=10, max_len=2)) is None
    # Valid ranges still accepted.
    assert _field_spec_to_field_def(FieldSpec(name="ok", type="int", minimum=0, maximum=10)) is not None
    assert _field_spec_to_field_def(FieldSpec(name="s", type="string", min_len=1, max_len=5)) is not None


def test_delete_entity_drops_conditions_referencing_it():
    # An action on Order has a sum-aggregate condition over Order.items (-> Item). Deleting
    # Item must drop that condition, else codegen references repos['Item'] (missing) and
    # test-gen raises "Aggregate references unknown entity".
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import DeleteEntity
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
    item = EntityDef(name="Item", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "price": FieldDef(name="price", type="int", minimum=0, maximum=100,
                          required=True, nullable=False)})
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True, nullable=False),
        "items": FieldDef(name="items", type=ListType(of=RefType(entity="Item")),
                          required=True, nullable=False)})
    cond = Comparison(left=Aggregate(func="sum", list_field="items", ref_entity="Item",
                                     value_field="price"), op=CompOp.GT, right=Literal(value=10))
    ir = IR(schema_version="1.0", name="shop", analytics=[],
            enums={"OrderStatus": EnumType(name="OrderStatus", values=["pending", "paid"])},
            entities={"Item": item, "Order": order},
            actions={"Order.pay": ActionDef(entity="Order", name="pay", status_field="status",
                     from_values=("pending",), target_value="paid", conditions=(cond,))})
    res = DeleteEntity(entity_name="Item").apply(ir, DepBuilder().build(ir))
    assert "Item" not in res.new_ir.entities
    assert res.new_ir.actions["Order.pay"].conditions == ()
    assert "repos['Item']" not in generate_app(res.new_ir)


def test_delete_entity_drops_anyall_condition_referencing_it():
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import AnyAll
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import DeleteEntity
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
    item = EntityDef(name="Item", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "active": FieldDef(name="active", type="bool", required=True, nullable=False)})
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="OrderStatus", required=True, nullable=False),
        "items": FieldDef(name="items", type=ListType(of=RefType(entity="Item")),
                          required=True, nullable=False)})
    cond = AnyAll(quantifier="all", list_field="items", ref_entity="Item",
                  sub_condition=Comparison(left=FieldRef(path=["item", "active"]),
                                           op=CompOp.EQ, right=Literal(value=True)))
    ir = IR(schema_version="1.0", name="shop", analytics=[],
            enums={"OrderStatus": EnumType(name="OrderStatus", values=["pending", "paid"])},
            entities={"Item": item, "Order": order},
            actions={"Order.pay": ActionDef(entity="Order", name="pay", status_field="status",
                     from_values=("pending",), target_value="paid", conditions=(cond,))})
    res = DeleteEntity(entity_name="Item").apply(ir, DepBuilder().build(ir))
    assert res.new_ir.actions["Order.pay"].conditions == ()


def test_scalar_field_default_emitted_in_server_model():
    """The generated Pydantic model carries an explicit default on a scalar field."""
    e = EntityDef(name="Widget", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "score": FieldDef(name="score", type="int", required=True, nullable=False,
                          default=100, minimum=0, maximum=1000),
        "label": FieldDef(name="label", type="string", required=True, nullable=False,
                          default="new"),
    })
    ir = IR(schema_version="1.0", name="t", enums={}, entities={"Widget": e}, analytics=[])
    src = generate_models(ir)
    # The int default lands inside Field(...) alongside its bounds. The string default is bare.
    assert "default=100" in src
    assert "label: str = 'new'" in src
    # A field without a default stays required.
    assert "id: str\n" in src


def test_same_field_increment_and_condition_has_headroom():
    """A field that is BOTH a guard target and an increment target must be seeded so
    it satisfies the guards AND leaves room for the increment."""
    proj = EntityDef(name="Project", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="ProjStatus", required=True, nullable=False),
        "revision_count": FieldDef(name="revision_count", type="int", minimum=0, maximum=100,
                                   required=False, nullable=False),
    })
    ir = IR(schema_version="1.0", name="studio", analytics=[],
            enums={"ProjStatus": EnumType(name="ProjStatus", values=["draft", "completed"])},
            entities={"Project": proj},
            actions={"Project.complete": ActionDef(
                entity="Project", name="complete", status_field="status",
                from_values=("draft",), target_value="completed",
                conditions=(
                    Comparison(left=FieldRef(path=["this", "revision_count"]),
                               op=CompOp.GTE, right=Literal(value=1)),
                    Comparison(left=FieldRef(path=["this", "revision_count"]),
                               op=CompOp.GTE, right=Literal(value=2)),
                ),
                effects=(IncrementField(field_name="revision_count", amount=1),))})
    spec = _happy_spec(ir, "Project.complete")
    seeded = spec.setup_data["revision_count"]
    assert seeded >= 2, f"violates guard >= 2: {seeded}"
    assert seeded + 1 <= 100, f"no increment headroom: {seeded} + 1 > 100"


def test_upper_bound_guard_increment_keeps_satisfied_value():
    """A field that is an increment target AND has only an UPPER-bound guard (`<`/`<=`)
    must keep the low value _satisfy_condition picked — the headroom pass must NOT
    overwrite it with a near-max seat (which would violate the guard)."""
    e = EntityDef(name="Repo", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "phase": FieldDef(name="phase", type="Phase", required=True, nullable=False),
        "credits": FieldDef(name="credits", type="float", minimum=0.0, maximum=100.0,
                            required=False, nullable=False),
    })
    ir = IR(schema_version="1.0", name="ci", analytics=[],
            enums={"Phase": EnumType(name="Phase", values=["review", "planning"])},
            entities={"Repo": e},
            actions={"Repo.approve": ActionDef(
                entity="Repo", name="approve", status_field="phase",
                from_values=("review",), target_value="planning",
                conditions=(Comparison(left=FieldRef(path=["this", "credits"]),
                                       op=CompOp.LT, right=Literal(value=46.71)),),
                effects=(IncrementField(field_name="credits", amount=0.5),))})
    spec = _happy_spec(ir, "Repo.approve")
    seeded = spec.setup_data["credits"]
    # The GT checks the guard on the pre-action value and only bounds-checks the increment.
    assert seeded < 46.71, f"violates guard credits < 46.71: {seeded}"
    assert 0.0 <= seeded + 0.5 <= 100.0, f"increment leaves bounds: {seeded} + 0.5"


def test_eq_violation_at_field_max_stays_in_bounds():
    """Violating `field == val` where val sits at the field's max must pick an in-bounds
    value != val (step down), not val + offset which clamps back to val."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _make_condition_violating_data
    fd = FieldDef(name="ratio", type="float", required=True, nullable=False,
                  minimum=0.0, maximum=100.0)
    ent = EntityDef(name="Milestone", fields={"ratio": fd})
    ir = IR(schema_version="1.0", name="t", enums={}, entities={"Milestone": ent}, analytics=[])
    cond = Comparison(left=FieldRef(path=["this", "ratio"]), op=CompOp.EQ, right=Literal(value=100.0))
    out = _make_condition_violating_data({"ratio": 100.0}, cond, ent, ir)
    assert out is not None, "violation wrongly reported impossible at field max"
    assert out["ratio"] != 100.0, f"value still equals forbidden literal: {out['ratio']}"
    assert 0.0 <= out["ratio"] <= 100.0, f"out of bounds: {out['ratio']}"


def test_eq_violation_at_field_min_steps_up():
    """When the forbidden EQ value sits at the field minimum, the violation steps UP
    (still in bounds, != val) rather than below the floor."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _make_condition_violating_data
    fd = FieldDef(name="n", type="int", required=True, nullable=False, minimum=0, maximum=10)
    ent = EntityDef(name="E", fields={"n": fd})
    ir = IR(schema_version="1.0", name="t", enums={}, entities={"E": ent}, analytics=[])
    cond = Comparison(left=FieldRef(path=["this", "n"]), op=CompOp.EQ, right=Literal(value=0))
    out = _make_condition_violating_data({"n": 0}, cond, ent, ir)
    assert out is not None and out["n"] != 0 and 0 <= out["n"] <= 10


def test_condition_numeric_floor_picks_tightest_lower_bound():
    """_condition_numeric_floor returns the tightest lower bound of a field's guards, or None."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _condition_numeric_floor
    conds = (
        Comparison(left=FieldRef(path=["this", "x"]), op=CompOp.GTE, right=Literal(value=1)),
        Comparison(left=FieldRef(path=["this", "x"]), op=CompOp.GT, right=Literal(value=4)),
        Comparison(left=FieldRef(path=["this", "y"]), op=CompOp.GTE, right=Literal(value=9)),
    )
    assert _condition_numeric_floor("x", conds) == 5   # max(1, 4+1 for GT int)
    assert _condition_numeric_floor("y", conds) == 9
    assert _condition_numeric_floor("z", conds) is None


def test_empty_integer_window_is_unsatisfiable():
    """conditions_satisfiable must reject an int field whose guards leave no integer
    (n > 5 AND n < 6), given field-type info. Without it the happy-path seeder lands on
    n=5 and fails its own guard. Float fields and the no-type-info path stay permissive."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import conditions_satisfiable
    mk = lambda op, v: Comparison(left=FieldRef(path=["this", "n"]), op=op, right=Literal(value=v))
    int_t = {"this.n": "int"}
    assert conditions_satisfiable((mk(CompOp.GT, 5), mk(CompOp.LT, 6)), int_t) is False
    assert conditions_satisfiable((mk(CompOp.GT, 5), mk(CompOp.LTE, 5.5)), int_t) is False
    assert conditions_satisfiable((mk(CompOp.GTE, 5), mk(CompOp.LTE, 5)), int_t) is True   # n=5
    assert conditions_satisfiable((mk(CompOp.GT, 5), mk(CompOp.LT, 10)), int_t) is True
    assert conditions_satisfiable((mk(CompOp.GT, 5), mk(CompOp.LT, 6)), {"this.n": "float"}) is True
    assert conditions_satisfiable((mk(CompOp.GT, 5), mk(CompOp.LT, 6))) is True  # no type info: permissive


def test_datetime_same_direction_guard_not_clobbered():
    """Two same-direction datetime guards (start > B then start >= A, A<B) must seed a
    value satisfying the TIGHTER bound; the looser one applied later must not clobber it."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _satisfy_condition
    A, B = "2021-01-01 00:00:00", "2021-06-01 00:00:00"
    fd = FieldDef(name="start", type="datetime", required=True, nullable=False,
                  minimum="2020-01-01 00:00:00", maximum="2026-12-31 23:59:59")
    ent = EntityDef(name="E", fields={"start": fd})
    ir = IR(schema_version="1.0", name="t", enums={}, entities={"E": ent}, analytics=[])
    for order in ([CompOp.GT, CompOp.GTE], [CompOp.GTE, CompOp.GT]):
        data = {"start": A}
        vals = {CompOp.GT: B, CompOp.GTE: A}
        for op in order:
            _satisfy_condition(data, Comparison(left=FieldRef(path=["this", "start"]),
                                                op=op, right=Literal(value=vals[op])), ent, ir)
        assert data["start"] > B, f"order {order}: {data['start']} fails > {B}"


def test_cross_entity_foreach_increment_respects_condition_floor():
    """A for-each IncrementField over a list whose members are guarded by all(list,
    field >= floor) must seed members so they satisfy the floor AND leave increment room."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import AnyAll, ForEachEffect
    shift = EntityDef(name="Shift", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "hours": FieldDef(name="hours", type="float", minimum=0.0, maximum=24.0,
                          required=True, nullable=False)})
    emp = EntityDef(name="Employee", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="ES", required=True, nullable=False),
        "shifts": FieldDef(name="shifts", type=ListType(of=RefType(entity="Shift")),
                           required=False, nullable=False)})
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"ES": EnumType(name="ES", values=["a", "b"])},
            entities={"Shift": shift, "Employee": emp},
            actions={"Employee.close": ActionDef(
                entity="Employee", name="close", status_field="status",
                from_values=("a",), target_value="b",
                conditions=(AnyAll(quantifier="all", list_field="shifts", ref_entity="Shift",
                    sub_condition=Comparison(left=FieldRef(path=["this", "hours"]),
                                             op=CompOp.GTE, right=Literal(value=20.0))),),
                effects=(ForEachEffect(list_field="shifts", ref_entity="Shift",
                    effect=IncrementField(field_name="hours", amount=1.0)),))})
    spec = _happy_spec(ir, "Employee.close")
    seeds = [d.get("hours") for ep, d in (spec.prereq_steps or []) if ep == "/shift"]
    assert seeds, "expected Shift prereqs"
    for h in seeds:
        assert h >= 20.0, f"member fails guard hours >= 20: {h}"
        assert h + 1.0 <= 24.0, f"increment exceeds bound: {h} + 1"


def test_multiple_same_field_increments_accumulate_headroom():
    """Two IncrementField effects on one field must leave room for the NET sum: the GT
    composes them and bounds-checks the result once (score += 5 AND += 5 on [0,10])."""
    e = EntityDef(name="W", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="S", required=True, nullable=False),
        "score": FieldDef(name="score", type="int", minimum=0, maximum=10,
                          required=False, nullable=False)})
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"S": EnumType(name="S", values=["a", "b"])}, entities={"W": e},
            actions={"W.go": ActionDef(entity="W", name="go", status_field="status",
                from_values=("a",), target_value="b", conditions=(),
                effects=(IncrementField(field_name="score", amount=5),
                         IncrementField(field_name="score", amount=5)))})
    spec = _happy_spec(ir, "W.go")
    assert spec.setup_data["score"] + 10 <= 10, f"no headroom for net +10: {spec.setup_data['score']}"


def test_all_guard_failure_test_skipped_when_unviolatable():
    """all(list, sub) over an empty list is vacuously TRUE. When no list member can
    violate `sub` (sub un-violatable within field bounds), the guard-failure test must
    be SKIPPED, not emitted with an empty list the GT vacuously satisfies (→ 200 ≠ 409)."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
        generate_test_specs, ActionGuardFailureTestSpec)
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import AnyAll
    ms = EntityDef(name="Milestone", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "score": FieldDef(name="score", type="float", minimum=0.0, maximum=100.0,
                          required=True, nullable=False)})
    proj = EntityDef(name="Project", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="P", required=True, nullable=False),
        "milestones": FieldDef(name="milestones", type=ListType(of=RefType(entity="Milestone")),
                               required=False, nullable=False)})

    def specs_for(sub_op, sub_val):
        ir = IR(schema_version="1.0", name="t", analytics=[],
                enums={"P": EnumType(name="P", values=["a", "b"])},
                entities={"Milestone": ms, "Project": proj},
                actions={"Project.done": ActionDef(entity="Project", name="done",
                    status_field="status", from_values=("a",), target_value="b",
                    conditions=(AnyAll(quantifier="all", list_field="milestones", ref_entity="Milestone",
                        sub_condition=Comparison(left=FieldRef(path=["this", "score"]),
                                                 op=sub_op, right=Literal(value=sub_val))),), effects=())})
        return [s for s in generate_test_specs(ir)
                if isinstance(s, ActionGuardFailureTestSpec) and s.action_name == "done"]

    # score >= 0 with min 0 is un-violatable → test skipped.
    assert len(specs_for(CompOp.GTE, 0.0)) == 0
    # score == 100 IS violatable (e.g. 99) → test emitted.
    assert len(specs_for(CompOp.EQ, 100.0)) == 1


def test_negative_increment_under_upper_guard_keeps_min_headroom():
    """A same-entity negative IncrementField on a field guarded ONLY by an upper bound
    (`<`/`<=`) must be seeded with room above the MIN, not left at a _satisfy_condition
    value that can sit near the min and underflow after the decrement."""
    e = EntityDef(name="Env", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="S", required=True, nullable=False),
        "c": FieldDef(name="c", type="float", minimum=20.0, maximum=80.0,
                      required=True, nullable=True)})
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"S": EnumType(name="S", values=["pending", "inactive"])}, entities={"Env": e},
            actions={"Env.activate": ActionDef(entity="Env", name="activate", status_field="status",
                from_values=("pending",), target_value="inactive",
                conditions=(Comparison(left=FieldRef(path=["this", "c"]),
                                       op=CompOp.LT, right=Literal(value=48.11)),),
                effects=(IncrementField(field_name="c", amount=-0.5),))})
    spec = _happy_spec(ir, "Env.activate")
    c = spec.setup_data["c"]
    assert c < 48.11, f"violates guard c < 48.11: {c}"
    assert c - 0.5 >= 20.0, f"decrement underflows min: {c} - 0.5"


def test_foreach_positive_increment_under_upper_list_guard():
    """A for-each positive increment on a field that an all(list, field <= K) guard reads
    must seed members <= K (not near the field max). Cross-entity analog of the same-entity
    ceiling case: all(shifts, hours <= 5) + for-each hours += 2 must keep members <= 5."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import AnyAll, ForEachEffect
    shift = EntityDef(name="Shift", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "hours": FieldDef(name="hours", type="float", minimum=0.0, maximum=24.0,
                          required=True, nullable=False)})
    emp = EntityDef(name="Employee", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="ES", required=True, nullable=False),
        "shifts": FieldDef(name="shifts", type=ListType(of=RefType(entity="Shift")),
                           required=False, nullable=False)})
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"ES": EnumType(name="ES", values=["a", "b"])},
            entities={"Shift": shift, "Employee": emp},
            actions={"Employee.close": ActionDef(
                entity="Employee", name="close", status_field="status",
                from_values=("a",), target_value="b",
                conditions=(AnyAll(quantifier="all", list_field="shifts", ref_entity="Shift",
                    sub_condition=Comparison(left=FieldRef(path=["this", "hours"]),
                                             op=CompOp.LTE, right=Literal(value=5.0))),),
                effects=(ForEachEffect(list_field="shifts", ref_entity="Shift",
                    effect=IncrementField(field_name="hours", amount=2.0)),))})
    spec = _happy_spec(ir, "Employee.close")
    seeds = [d.get("hours") for ep, d in (spec.prereq_steps or []) if ep == "/shift"]
    assert seeds, "expected Shift prereqs"
    for h in seeds:
        assert h <= 5.0, f"member fails guard hours <= 5: {h}"
        assert h + 2.0 <= 24.0, f"increment exceeds bound: {h} + 2"


def test_multiple_count_conditions_respect_tightest_limit():
    """Two count guards on the same list (count <= 2 AND count <= 3) must seed the happy
    path with <= 2 items. The looser guard processed second used to top the list up to 3,
    violating the tighter <= 2 → GT 409s its own happy path."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import Aggregate
    dis = EntityDef(name="Disease", fields={"id": FieldDef(name="id", type="string", primary=True)})
    batch = EntityDef(name="Batch", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "st": FieldDef(name="st", type="S", required=True, nullable=False),
        "diseases": FieldDef(name="diseases", type=ListType(of=RefType(entity="Disease")),
                             required=False, nullable=False)})

    def n_prereqs(thresholds):
        conds = tuple(Comparison(left=Aggregate(func="count", list_field="diseases",
                                                ref_entity="Disease"), op=op, right=Literal(value=v))
                      for op, v in thresholds)
        ir = IR(schema_version="1.0", name="t", analytics=[],
                enums={"S": EnumType(name="S", values=["a", "b"])},
                entities={"Disease": dis, "Batch": batch},
                actions={"Batch.go": ActionDef(entity="Batch", name="go", status_field="st",
                    from_values=("a",), target_value="b", conditions=conds, effects=())})
        spec = _happy_spec(ir, "Batch.go")
        return len([1 for ep, d in (spec.prereq_steps or []) if ep == "/disease"])

    assert n_prereqs([(CompOp.LTE, 2), (CompOp.LTE, 3)]) <= 2
    assert n_prereqs([(CompOp.LTE, 3), (CompOp.LTE, 2)]) <= 2   # order-independent
    n = n_prereqs([(CompOp.GTE, 1), (CompOp.LTE, 2)])
    assert 1 <= n <= 2


def test_enum_value_starting_with_digit_generates_valid_member():
    """An enum value that isn't a valid Python identifier (e.g. '3d_print' → '3D_PRINT',
    which can't start with a digit) must still produce an importable models.py. Otherwise
    the GT server raises SyntaxError on import and fails its whole suite."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.generators import (
        generate_models, _enum_member_name)
    # unit: sanitizer always yields a valid identifier, value preserved separately
    for v in ["3d_print", "2nd-tier", "99", "a/b", "x y", "offset", ""]:
        assert _enum_member_name(v).isidentifier(), f"invalid member name for {v!r}"
    # end-to-end: a model with a digit-leading enum value compiles
    e = EntityDef(name="Job", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "kind": FieldDef(name="kind", type="JobKind", required=True, nullable=False)})
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"JobKind": EnumType(name="JobKind", values=["3d_print", "offset", "2nd-tier"])},
            entities={"Job": e})
    code = generate_models(ir)
    compile(code, "models.py", "exec")  # raises SyntaxError if a member name is invalid
    assert "= '3d_print'" in code  # value preserved verbatim


def test_any_over_count_capped_list_has_qualifying_member():
    """An any(list, sub) guard that shares a list with a count(list) <= N upper bound must
    still get a qualifying member. The count cap can leave the any-builder no capacity to
    add its own item, so an existing (count-created) prereq must be coerced to satisfy the
    sub-condition. Otherwise any() is false and the GT 409s its own happy path."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import Aggregate, AnyAll
    ship = EntityDef(name="Shipment", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "ptm": FieldDef(name="ptm", type="int", minimum=0, maximum=10000,
                        required=True, nullable=False)})
    order = EntityDef(name="Order", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "st": FieldDef(name="st", type="S", required=True, nullable=False),
        "shipments": FieldDef(name="shipments", type=ListType(of=RefType(entity="Shipment")),
                              required=False, nullable=False)})
    ir = IR(schema_version="1.0", name="t", analytics=[],
            enums={"S": EnumType(name="S", values=["pending", "refunded"])},
            entities={"Shipment": ship, "Order": order},
            actions={"Order.cancel": ActionDef(entity="Order", name="cancel", status_field="st",
                from_values=("pending",), target_value="refunded",
                conditions=(
                    Comparison(left=Aggregate(func="count", list_field="shipments",
                                              ref_entity="Shipment"), op=CompOp.LTE, right=Literal(value=1)),
                    AnyAll(quantifier="any", list_field="shipments", ref_entity="Shipment",
                           sub_condition=Comparison(left=FieldRef(path=["this", "ptm"]),
                                                    op=CompOp.GT, right=Literal(value=2880))),
                ), effects=())})
    spec = _happy_spec(ir, "Order.cancel")
    ship_prereqs = [d for ep, d in (spec.prereq_steps or []) if ep == "/shipment"]
    assert ship_prereqs, "expected a Shipment prereq"
    assert len(ship_prereqs) <= 1, "count <= 1 must cap the list"
    assert any(d["ptm"] > 2880 for d in ship_prereqs), \
        f"no shipment satisfies any(ptm > 2880): {[d['ptm'] for d in ship_prereqs]}"


def test_entity_name_must_be_valid_python_identifier():
    """An LLM-emitted entity name that isn't a Python identifier (e.g. 'PromoC ampaign'
    with an embedded space) must be rejected — codegen uses entity names verbatim as class
    /type names (MemoryRepo[Name]), so a bad name makes the GT server fail to import with a
    SyntaxError."""
    from staminabench.benchmarks.restful_server_generation import llm_samplers as ls
    v = ls._is_valid_py_identifier
    assert v("PromoCampaign") and v("Order") and v("TaskItem")
    assert not v("PromoC ampaign")   # embedded space
    assert not v("2Fast")            # leading digit
    assert not v("order-x")          # hyphen
    assert not v("class")            # python keyword
    assert not v("")
    # a bad entity name → _entity_spec_to_entity_def returns None (caller re-samples)
    assert ls._entity_spec_to_entity_def(ls.EntitySpec(name="PromoC ampaign", fields=[])) is None
    good = ls._entity_spec_to_entity_def(ls.EntitySpec(name="PromoCampaign", fields=[]))
    assert good is not None and good.name == "PromoCampaign"


# --------------------------------------------------------------------------- #
# Effect changes that would contradict their NL description
# --------------------------------------------------------------------------- #

def test_llm_add_effect_rejects_duplicate_cross_entity_effect():
    """The LLM add_effect path rejects an exact-duplicate cross-entity effect."""
    from staminabench.benchmarks.restful_server_generation.llm_samplers import (
        ChangeItem, EffectSpec, change_item_to_change_spec,
    )
    trail = EntityDef(name="Trail", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "maintenance_priority": FieldDef(name="maintenance_priority", type="int",
                                         minimum=0, maximum=10, required=True, nullable=False)})
    incident = EntityDef(name="TrailIncident", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="IncidentStatus", required=True, nullable=False),
        "trail": FieldDef(name="trail", type=RefType(entity="Trail"),
                          required=True, nullable=False)})
    existing = CrossEntityEffect(ref_field="trail", ref_entity="Trail",
                                 effect=IncrementField(field_name="maintenance_priority", amount=1))
    action = ActionDef(entity="TrailIncident", name="escalate_urgency", status_field="status",
                       from_values=("open",), target_value="urgent", effects=(existing,))
    ir = IR(schema_version="1.0", name="s", analytics=[],
            enums={"IncidentStatus": EnumType(name="IncidentStatus", values=["open", "urgent"])},
            entities={"Trail": trail, "TrailIncident": incident},
            actions={"TrailIncident.escalate_urgency": action})
    spec = ChangeItem(
        type="add_effect", target_entity="TrailIncident", action_name="escalate_urgency",
        effect=EffectSpec(field_name="maintenance_priority", effect_type="cross_entity",
                          ref_field="trail", target_entity_field="maintenance_priority",
                          target_effect_type="increment", target_value=1))
    assert change_item_to_change_spec(spec, ir) is None
    # A different inner field on the same ref_field is still allowed.
    trail.fields["closures"] = FieldDef(name="closures", type="int", minimum=0, maximum=10,
                                        required=True, nullable=False)
    spec2 = ChangeItem(
        type="add_effect", target_entity="TrailIncident", action_name="escalate_urgency",
        effect=EffectSpec(field_name="closures", effect_type="cross_entity",
                          ref_field="trail", target_entity_field="closures",
                          target_effect_type="increment", target_value=1))
    assert change_item_to_change_spec(spec2, ir) is not None


def test_remove_effect_raises_when_no_effect_matches():
    """RemoveEffect.apply raises when no effect equals the captured one."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import RemoveEffect
    review = EntityDef(name="BookReview", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "status": FieldDef(name="status", type="ReviewStatus", required=True, nullable=False),
        "book_ref": FieldDef(name="book_ref", type=RefType(entity="Book"),
                             required=True, nullable=False)})
    book = EntityDef(name="Book", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "publication_status": FieldDef(name="publication_status", type="string",
                                       required=True, nullable=False)})
    present = CrossEntityEffect(ref_field="book_ref", ref_entity="Book",
                                effect=SetField(field_name="publication_status",
                                                value=Literal(value="reviewed")))
    action = ActionDef(entity="BookReview", name="approve", status_field="status",
                       from_values=("pending",), target_value="approved", effects=(present,))
    ir = IR(schema_version="1.0", name="s", analytics=[],
            enums={"ReviewStatus": EnumType(name="ReviewStatus", values=["pending", "approved"])},
            entities={"Book": book, "BookReview": review},
            actions={"BookReview.approve": action})
    stale = CrossEntityEffect(ref_field="book_ref", ref_entity="Book",
                              effect=SetField(field_name="publication_status",
                                              value=Literal(value="published")))
    with pytest.raises(ValueError, match="found no effect equal"):
        RemoveEffect(entity_name="BookReview", action_name="approve", effect=stale).apply(ir, None)
    res = RemoveEffect(entity_name="BookReview", action_name="approve", effect=present).apply(ir, None)
    assert res.new_ir.actions["BookReview.approve"].effects == ()


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
