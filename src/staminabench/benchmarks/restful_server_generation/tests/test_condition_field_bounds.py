"""Guards must be satisfiable within the bounds of the fields they test.

`conditions_satisfiable` uses field bounds, flattens And nodes and checks AnyAll sub-guards
against the referenced entity's bounds. Guard generators and schema changes must not produce
a guard that the happy-path seeder cannot satisfy.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    conditions_satisfiable, Comparison, FieldRef, Literal, CompOp,
)


def _c(field, op, val):
    return Comparison(left=FieldRef(path=["this", field]), op=op, right=Literal(value=val))


FT = {"this.n": "int"}
FC = {"this.n": (0, 100)}


def test_lt_at_min_is_unsatisfiable():
    assert conditions_satisfiable((_c("n", CompOp.LT, 0),), FT, FC) is False


def test_gt_at_max_is_unsatisfiable():
    assert conditions_satisfiable((_c("n", CompOp.GT, 100),), FT, FC) is False


def test_lt_just_above_min_is_satisfiable():
    assert conditions_satisfiable((_c("n", CompOp.LT, 1),), FT, FC) is True


def test_inclusive_ops_at_endpoints_satisfiable():
    assert conditions_satisfiable((_c("n", CompOp.LTE, 0),), FT, FC) is True
    assert conditions_satisfiable((_c("n", CompOp.GTE, 100),), FT, FC) is True


def test_backcompat_without_constraints():
    # Without field_constraints the check cannot see the field range.
    assert conditions_satisfiable((_c("n", CompOp.LT, 0),), FT) is True


def test_cross_guard_contradiction_still_detected():
    assert conditions_satisfiable((_c("n", CompOp.GT, 50), _c("n", CompOp.LT, 40)), FT, FC) is False


def test_and_nested_out_of_range_guard_detected():
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import And
    nested = And(conditions=(_c("n", CompOp.GTE, 5), _c("n", CompOp.LT, 0)))
    assert conditions_satisfiable((nested,), FT, FC) is False
    ok = And(conditions=(_c("n", CompOp.GTE, 5), _c("n", CompOp.LTE, 50)))
    assert conditions_satisfiable((ok,), FT, FC) is True


def test_change_value_constraint_rejects_stranded_guard():
    """Raising a field's min above an existing `<=` guard threshold is rejected."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
        ActionDef, Comparison as Cmp, FieldRef as FR, Literal as Lit, CompOp as Op,
    )
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import ChangeValueConstraint

    ent = EntityDef(name="E", fields={
        "id": FieldDef(name="id", type="string", primary=True, required=True),
        "price_extra": FieldDef(name="price_extra", type="float", required=True, minimum=10.0, maximum=90.0),
        "status": FieldDef(name="status", type="EStatus", required=True),
    })
    act = ActionDef(entity="E", name="act", status_field="status", from_values=("a",), target_value="b",
                    conditions=(Cmp(left=FR(path=["this", "price_extra"]), op=Op.LTE, right=Lit(16.53)),))
    ir = IR(schema_version=1, name="t", entities={"E": ent}, enums={"EStatus": None},
            actions={"E.act": act}, analytics=[])

    import pytest
    with pytest.raises(ValueError):
        ChangeValueConstraint(entity_name="E", field_name="price_extra", new_minimum=30.0).apply(ir, None)
    # A lower min does not strand the guard.
    ChangeValueConstraint(entity_name="E", field_name="price_extra", new_minimum=5.0).apply(ir, None)


def test_initial_schema_random_condition_never_unsatisfiable():
    """Initial-schema guards bypass conditions_satisfiable and must be satisfiable as generated."""
    import numpy as np
    from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.generator import _random_condition
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import EntityDef, FieldDef

    ent = EntityDef(name="E", fields={
        "id": FieldDef(name="id", type="string", primary=True, required=True),
        "a": FieldDef(name="a", type="int", required=True, minimum=0, maximum=100),
        "b": FieldDef(name="b", type="int", required=True, minimum=0, maximum=1),
        "c": FieldDef(name="c", type="float", required=True, minimum=0.0, maximum=1.0),
        "d": FieldDef(name="d", type="int", required=True, minimum=5, maximum=5),
    })
    fc = {f"this.{n}": (f.minimum, f.maximum) for n, f in ent.fields.items()
          if isinstance(f.type, str) and f.type in ("int", "float")}
    ft = {f"this.{n}": f.type for n, f in ent.fields.items() if isinstance(f.type, str)}
    for s in range(1000):
        c = _random_condition(ent, np.random.default_rng(s))
        if c is None or not isinstance(c, Comparison):
            continue
        assert conditions_satisfiable((c,), ft, fc) is True, (
            f"initial-schema _random_condition emitted unsatisfiable guard: "
            f"this.{c.left.path[-1]} {c.op.value} {c.right.value}"
        )


def test_generator_never_emits_unsatisfiable_guard():
    import numpy as np
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.generator import ChangeGenerator
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef

    # Tight bounds make endpoint-excluding guards likely.
    ent = EntityDef(
        name="E",
        fields={
            "id": FieldDef(name="id", type="string", primary=True, required=True),
            "a": FieldDef(name="a", type="int", required=True, minimum=0, maximum=100),
            "b": FieldDef(name="b", type="int", required=True, minimum=0, maximum=1),
            "c": FieldDef(name="c", type="float", required=True, minimum=0.0, maximum=1.0),
            "d": FieldDef(name="d", type="int", required=True, minimum=5, maximum=5),
        },
    )
    ir = IR(schema_version=1, name="test", entities={"E": ent}, enums={}, actions={}, analytics=[])
    fc = {f"this.{n}": (f.minimum, f.maximum) for n, f in ent.fields.items()
          if isinstance(f.type, str) and f.type in ("int", "float")}
    ft = {f"this.{n}": f.type for n, f in ent.fields.items() if isinstance(f.type, str)}

    gen = ChangeGenerator(rng=np.random.default_rng(0))
    for _ in range(400):
        cond = gen._generate_random_condition(ir, "E")
        if cond is None or not isinstance(cond, Comparison):
            continue
        if not (isinstance(cond.left, FieldRef) and isinstance(cond.right, Literal)):
            continue
        assert conditions_satisfiable((cond,), ft, fc) is True, (
            f"generator emitted unsatisfiable guard: this.{cond.left.path[-1]} "
            f"{cond.op.value} {cond.right.value} (field bounds {fc.get('this.'+cond.left.path[-1])})"
        )


def test_anyall_all_guard_against_referenced_field_bounds():
    """An AnyAll('all') sub-guard is checked against the referenced entity's field bounds."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import AnyAll
    g6 = AnyAll(quantifier="all", list_field="feedbacks", ref_entity="MentorFeedback",
                sub_condition=Comparison(left=FieldRef(path=["this", "feedback_rating"]),
                                         op=CompOp.GTE, right=Literal(6)))
    afc = {("feedbacks", "this.feedback_rating"): (1, 5)}
    assert conditions_satisfiable((g6,), {}, {}, afc) is False
    g3 = AnyAll(quantifier="all", list_field="feedbacks", ref_entity="MentorFeedback",
                sub_condition=Comparison(left=FieldRef(path=["this", "feedback_rating"]),
                                         op=CompOp.GTE, right=Literal(3)))
    assert conditions_satisfiable((g3,), {}, {}, afc) is True
    # Without the referenced-field bounds the check cannot see the conflict.
    assert conditions_satisfiable((g6,), {}, {}, {}) is True


def test_neq_seed_stays_in_field_range():
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _make_condition_satisfying_data
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef
    ent = EntityDef(name="E", fields={
        "id": FieldDef(name="id", type="string", primary=True, required=True),
        "priority_level": FieldDef(name="priority_level", type="int", required=True, minimum=1, maximum=3),
    })
    ir = IR(schema_version=1, name="t", entities={"E": ent}, enums={}, actions={}, analytics=[])
    for forbidden in (1, 2, 3):
        cond = _c("priority_level", CompOp.NEQ, forbidden)
        data = _make_condition_satisfying_data({"priority_level": forbidden}, (cond,), ent, ir)
        v = data["priority_level"]
        assert 1 <= v <= 3 and v != forbidden, f"!= {forbidden} on [1,3] gave {v}"


# --- Guard floor versus increment headroom -----------------------------------
# For an increment by amount > 0, a guard on the field must fit in [min, max - amount].

def _ir_with_increment_action(field_min, field_max, amount, conditions=()):
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import ActionDef, IncrementField
    ent = EntityDef(name="E", fields={
        "id": FieldDef(name="id", type="string", primary=True, required=True),
        "n": FieldDef(name="n", type="int", required=True, minimum=field_min, maximum=field_max),
        "status": FieldDef(name="status", type="EStatus", required=True),
    })
    act = ActionDef(entity="E", name="reopen", status_field="status", from_values=("a",),
                    target_value="b", conditions=tuple(conditions),
                    effects=(IncrementField(field_name="n", amount=amount),))
    return IR(schema_version=1, name="t", entities={"E": ent}, enums={"EStatus": None},
              actions={"E.reopen": act}, analytics=[]), act


def test_action_field_constraints_tightens_max_for_positive_increment():
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import _action_field_constraints
    ir, act = _ir_with_increment_action(0, 1000, 10)
    assert _action_field_constraints(ir, "E")["this.n"] == (0, 1000)
    assert _action_field_constraints(ir, "E", act)["this.n"] == (0, 990)


def test_action_field_constraints_tightens_min_for_negative_increment():
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import _action_field_constraints
    ir, act = _ir_with_increment_action(0, 1000, -10)
    assert _action_field_constraints(ir, "E", act)["this.n"] == (10, 1000)


def test_add_condition_ge_above_increment_headroom_rejected():
    import pytest
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import AddConditionToAction
    ir, _ = _ir_with_increment_action(0, 1000, 10)
    with pytest.raises(ValueError):
        AddConditionToAction(entity_name="E", action_name="reopen",
                             condition=_c("n", CompOp.GTE, 993)).apply(ir, None)
    # n >= 990 leaves exactly enough headroom.
    AddConditionToAction(entity_name="E", action_name="reopen",
                         condition=_c("n", CompOp.GTE, 990)).apply(ir, None)


def test_modify_condition_ge_above_increment_headroom_rejected():
    import pytest
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import ModifyCondition
    ir, _ = _ir_with_increment_action(0, 1000, 10, conditions=(_c("n", CompOp.GTE, 500),))
    with pytest.raises(ValueError):
        ModifyCondition(entity_name="E", action_name="reopen", condition_index=0,
                        new_condition=_c("n", CompOp.GTE, 995)).apply(ir, None)


def test_add_increment_effect_stranding_existing_guard_rejected():
    import pytest
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import ActionDef, IncrementField
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import AddEffect
    ent = EntityDef(name="E", fields={
        "id": FieldDef(name="id", type="string", primary=True, required=True),
        "n": FieldDef(name="n", type="int", required=True, minimum=0, maximum=1000),
        "status": FieldDef(name="status", type="EStatus", required=True),
    })
    act = ActionDef(entity="E", name="reopen", status_field="status", from_values=("a",),
                    target_value="b", conditions=(_c("n", CompOp.GTE, 993),))
    ir = IR(schema_version=1, name="t", entities={"E": ent}, enums={"EStatus": None},
            actions={"E.reopen": act}, analytics=[])
    with pytest.raises(ValueError):
        AddEffect(entity_name="E", action_name="reopen",
                  effect=IncrementField(field_name="n", amount=10)).apply(ir, None)
    # 993 + 5 still fits under the max of 1000.
    AddEffect(entity_name="E", action_name="reopen",
              effect=IncrementField(field_name="n", amount=5)).apply(ir, None)


def test_change_constraint_lowering_max_below_guard_plus_increment_rejected():
    import pytest
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import ChangeValueConstraint
    ir, _ = _ir_with_increment_action(0, 2000, 10, conditions=(_c("n", CompOp.GTE, 995),))
    # 995 + 10 = 1005 exceeds the new max of 1000.
    with pytest.raises(ValueError):
        ChangeValueConstraint(entity_name="E", field_name="n", new_maximum=1000).apply(ir, None)
    # 1005 fits under a max of 1010.
    ChangeValueConstraint(entity_name="E", field_name="n", new_maximum=1010).apply(ir, None)


def test_float_increment_headroom_uses_margin():
    """The tightened max of a float field keeps the seeder's 0.01 margin against float drift."""
    import pytest
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
        _action_field_constraints, AddConditionToAction,
    )
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import ActionDef, IncrementField
    ent = EntityDef(name="E", fields={
        "id": FieldDef(name="id", type="string", primary=True, required=True),
        "x": FieldDef(name="x", type="float", required=True, minimum=0.0, maximum=10.0),
        "status": FieldDef(name="status", type="EStatus", required=True),
    })
    act = ActionDef(entity="E", name="reopen", status_field="status", from_values=("a",),
                    target_value="b", effects=(IncrementField(field_name="x", amount=5.0),))
    ir = IR(schema_version=1, name="t", entities={"E": ent}, enums={"EStatus": None},
            actions={"E.reopen": act}, analytics=[])
    # The tightened max is 10 - 5 - 0.01.
    assert _action_field_constraints(ir, "E", act)["this.x"] == (0.0, 4.99)
    # x >= 5.0 sits exactly on max - amount.
    with pytest.raises(ValueError):
        AddConditionToAction(entity_name="E", action_name="reopen",
                             condition=_c("x", CompOp.GTE, 5.0)).apply(ir, None)
    # x >= 4.0 leaves headroom.
    AddConditionToAction(entity_name="E", action_name="reopen",
                         condition=_c("x", CompOp.GTE, 4.0)).apply(ir, None)
