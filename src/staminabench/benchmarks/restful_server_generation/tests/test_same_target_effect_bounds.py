"""Effects that reach the same target field are bounds-checked on their composed value.

The sampler and schema changes reject a chain that can never land in range. The generated
GT code and the generated tests both use the composed value.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

import pytest

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR, EntityDef, FieldDef, RefType, ListType
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, CrossEntityEffect, ForEachEffect, SetField, IncrementField, Literal,
    action_effects_feasible, composed_effects_feasible, group_cross_entity_effects,
    cross_entity_effect_check_python, cross_entity_effect_apply_python,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
    _cross_entity_effects_overflow, _for_each_expected_values,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import AddEffect, ChangeValueConstraint


RATING = FieldDef(name="rating", type="int", minimum=1, maximum=10)


def _owner_entity(rating=RATING):
    return EntityDef(name="PetOwner", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "rating": rating,
    })


def _dog_entity():
    return EntityDef(name="Dog", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "adoption_status": FieldDef(name="adoption_status", type="DogAdoptionStatus"),
        "owner": FieldDef(name="owner", type=RefType(entity="PetOwner")),
        "owners": FieldDef(name="owners", type=ListType(of=RefType(entity="PetOwner"))),
    })


def _ce(inner, ref_field="owner"):
    return CrossEntityEffect(ref_field=ref_field, ref_entity="PetOwner", effect=inner)


def _fe(inner, list_field="owners"):
    return ForEachEffect(list_field=list_field, ref_entity="PetOwner", effect=inner)


def _adopt(effects):
    return ActionDef(
        entity="Dog", name="adopt", status_field="adoption_status",
        from_values=("available",), target_value="adopted",
        conditions=(), effects=tuple(effects),
    )


def _ir(action):
    return IR(schema_version="1.0", name="petshop", enums={},
              entities={"Dog": _dog_entity(), "PetOwner": _owner_entity()},
              analytics=[], actions={"Dog.adopt": action})


SET_10 = SetField(field_name="rating", value=Literal(value=10))
INCR_1 = IncrementField(field_name="rating", amount=1)


# --- the composition criterion -------------------------------------------------------

def test_set_at_max_then_increment_is_infeasible():
    assert not composed_effects_feasible([SET_10, INCR_1], RATING)


def test_set_below_max_then_increment_is_feasible():
    chain = [SetField(field_name="rating", value=Literal(value=8)), INCR_1]
    assert composed_effects_feasible(chain, RATING)


def test_set_at_min_then_decrement_is_infeasible():
    chain = [SetField(field_name="rating", value=Literal(value=1)),
             IncrementField(field_name="rating", amount=-1)]
    assert not composed_effects_feasible(chain, RATING)


def test_lone_set_at_bound_is_feasible():
    assert composed_effects_feasible([SET_10], RATING)


def test_increments_are_judged_on_their_net():
    """A single +5 fits the span of 9. Two of them do not."""
    incr_5 = IncrementField(field_name="rating", amount=5)
    assert composed_effects_feasible([incr_5], RATING)
    assert not composed_effects_feasible([incr_5, incr_5], RATING)


def test_float_drift_past_the_bound_is_caught():
    """0.1 + 0.2 drifts past a max of 0.3 in the fold, as it does on the server."""
    field = FieldDef(name="score", type="float", minimum=0.0, maximum=0.3)
    chain = [SetField(field_name="score", value=Literal(value=0.1)),
             IncrementField(field_name="score", amount=0.2)]
    assert not composed_effects_feasible(chain, field)


def test_unbounded_field_always_feasible():
    field = FieldDef(name="visits", type="int")
    assert composed_effects_feasible([SET_10, INCR_1], field)


# --- grouping ------------------------------------------------------------------------

def test_same_ref_and_field_group_together():
    groups = group_cross_entity_effects((_ce(SET_10), _ce(INCR_1)))
    assert len(groups) == 1
    assert len(next(iter(groups.values()))) == 2


def test_different_fields_on_one_ref_stay_separate():
    other = SetField(field_name="note", value=Literal(value="hi"))
    assert len(group_cross_entity_effects((_ce(SET_10), _ce(other)))) == 2


def test_cross_entity_and_for_each_never_share_a_group():
    assert len(group_cross_entity_effects((_ce(SET_10), _fe(INCR_1)))) == 2


# --- codegen -------------------------------------------------------------------------

def test_phase1_check_uses_the_composed_value():
    entities = {"PetOwner": _owner_entity(), "Dog": _dog_entity()}
    group = [_ce(SET_10), _ce(INCR_1)]
    check = cross_entity_effect_check_python(group, entities, 0)
    assert "_new_val = (10) + 1" in check
    assert "_new_val > 10" in check
    # The group gets one composed check rather than one per effect.
    assert check.count("_new_val =") == 1


def test_phase2_apply_writes_the_composed_value_once():
    apply_code = cross_entity_effect_apply_python([_ce(SET_10), _ce(INCR_1)], 0)
    assert '{"rating": (10) + 1}' in apply_code
    assert apply_code.count("update(") == 1


def test_for_each_check_composes_over_each_referenced_entity():
    entities = {"PetOwner": _owner_entity(), "Dog": _dog_entity()}
    check = cross_entity_effect_check_python([_fe(SET_10), _fe(INCR_1)], entities, 0)
    assert "_new_val = (10) + 1" in check
    assert "for _fe_ref in _fe_refs_0" in check


def test_single_increment_still_reads_the_stored_value():
    entities = {"PetOwner": _owner_entity(), "Dog": _dog_entity()}
    check = cross_entity_effect_check_python([_ce(INCR_1)], entities, 3)
    assert "_new_val = (_ce_ref_3.rating) + 1" in check


# --- sampler rejection ---------------------------------------------------------------

def test_action_with_infeasible_cross_entity_chain_is_rejected():
    entities = {"PetOwner": _owner_entity(), "Dog": _dog_entity()}
    assert not action_effects_feasible(_adopt([_ce(SET_10), _ce(INCR_1)]), entities)
    assert action_effects_feasible(_adopt([_ce(SET_10)]), entities)


def test_add_effect_rejects_the_overflowing_sibling():
    ir = _ir(_adopt([_ce(SET_10)]))
    change = AddEffect(entity_name="Dog", action_name="adopt", effect=_ce(INCR_1))
    with pytest.raises(ValueError, match="composed effect value"):
        change.apply(ir, None)


def test_add_effect_allows_a_chain_that_stays_in_range():
    ir = _ir(_adopt([_ce(SetField(field_name="rating", value=Literal(value=8)))]))
    change = AddEffect(entity_name="Dog", action_name="adopt", effect=_ce(INCR_1))
    assert change.apply(ir, None).new_ir is not None


def test_add_effect_allows_the_same_field_via_a_different_ref():
    """Two different refs reach two different PetOwners and therefore do not compose."""
    ir = _ir(_adopt([_ce(SET_10)]))
    change = AddEffect(entity_name="Dog", action_name="adopt", effect=_fe(INCR_1))
    assert change.apply(ir, None).new_ir is not None


def test_tightening_bounds_rejects_an_existing_composed_chain():
    ir = _ir(_adopt([_ce(SetField(field_name="rating", value=Literal(value=8))), _ce(INCR_1)]))
    change = ChangeValueConstraint(
        entity_name="PetOwner", field_name="rating", new_minimum=1, new_maximum=8,
    )
    with pytest.raises(ValueError, match="no starting value"):
        change.apply(ir, None)


# --- test-side expectations ----------------------------------------------------------

def test_cross_entity_overflow_is_detected_on_the_composed_value():
    ir = _ir(_adopt([_ce(SET_10), _ce(INCR_1)]))
    overflow = _cross_entity_effects_overflow(
        ir.actions["Dog.adopt"], {"_ce_0": {"rating": 9}}, {0: "_ce_0", 1: "_ce_0"}, ir
    )
    assert overflow == ("PetOwner", "rating")


def test_in_range_composed_cross_entity_value_reports_no_overflow():
    ir = _ir(_adopt([_ce(SetField(field_name="rating", value=Literal(value=8))), _ce(INCR_1)]))
    overflow = _cross_entity_effects_overflow(
        ir.actions["Dog.adopt"], {"_ce_0": {"rating": 9}}, {0: "_ce_0", 1: "_ce_0"}, ir
    )
    assert overflow is None


def test_for_each_expectations_compose_over_every_prereq_entity():
    """Two for-each effects over one list share that list's two seeded members."""
    action = _adopt([_fe(SET_10), _fe(INCR_1)])
    prereq_data_map = {f"_fe_{i}": {"rating": 3} for i in range(2)}
    expected = _for_each_expected_values(action, prereq_data_map, {})
    assert len(expected) == 1
    value_by_id = next(iter(expected.values()))
    assert value_by_id == {f"_fe_{i}": 11 for i in range(2)}


def test_for_each_overflow_is_detected_on_the_composed_value():
    ir = _ir(_adopt([_fe(SET_10), _fe(INCR_1)]))
    overflow = _cross_entity_effects_overflow(
        ir.actions["Dog.adopt"], {f"_fe_{i}": {"rating": 3} for i in range(4)}, {}, ir
    )
    assert overflow == ("PetOwner", "rating")


def test_for_each_overflow_from_a_single_out_of_range_item():
    ir = _ir(_adopt([_fe(IncrementField(field_name="rating", amount=2))]))
    overflow = _cross_entity_effects_overflow(
        ir.actions["Dog.adopt"], {"_fe_0": {"rating": 3}, "_fe_1": {"rating": 9}}, {}, ir
    )
    assert overflow == ("PetOwner", "rating")


def test_for_each_lone_increment_builds_on_the_seed():
    action = _adopt([_fe(INCR_1)])
    expected = _for_each_expected_values(
        action, {"_fe_0": {"rating": 3}, "_fe_1": {"rating": 7}}, {}
    )
    assert next(iter(expected.values())) == {"_fe_0": 4, "_fe_1": 8}
