"""Cross-entity effect assertions compose effects on one ref entity and field in order.

A set overwrites the running expected value. An increment adds to it.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, CrossEntityEffect, SetField, IncrementField, Literal, FieldRef,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
    _build_cross_entity_effect_assertions,
)


def _action(effects):
    return ActionDef(
        entity="WashAppointment", name="complete", status_field="status",
        from_values=("in_progress",), target_value="completed",
        conditions=(), effects=tuple(effects),
    )


def _ce(ref_field, ref_entity, inner):
    return CrossEntityEffect(ref_field=ref_field, ref_entity=ref_entity, effect=inner)


def test_set_then_increment_composes_in_order():
    action = _action([
        _ce("assigned_technician", "WashTechnician",
            SetField(field_name="technician_rating", value=Literal(value=4.8))),
        _ce("assigned_technician", "WashTechnician",
            IncrementField(field_name="technician_rating", amount=0.1)),
    ])
    # Both effects hit the same deduplicated prereq.
    prereq_data_map = {"_ce_0": {"technician_rating": 4.89}}
    ce_ref_id_map = {0: "_ce_0", 1: "_ce_0"}
    asserts = _build_cross_entity_effect_assertions(action, prereq_data_map, ce_ref_id_map)
    joined = "\n".join(asserts)
    assert joined.count("technician_rating") >= 1
    assert "_expected = (4.8 + 0.1)" in joined
    assert "4.89" not in joined  # The set overwrites the seed.


def test_increment_then_increment_still_sums_on_seed():
    action = _action([
        _ce("assigned_technician", "WashTechnician",
            IncrementField(field_name="technician_rating", amount=0.1)),
        _ce("assigned_technician", "WashTechnician",
            IncrementField(field_name="technician_rating", amount=0.2)),
    ])
    prereq_data_map = {"_ce_0": {"technician_rating": 4.0}}
    ce_ref_id_map = {0: "_ce_0", 1: "_ce_0"}
    joined = "\n".join(_build_cross_entity_effect_assertions(action, prereq_data_map, ce_ref_id_map))
    assert "_expected = ((4.0 + 0.1) + 0.2)" in joined


def test_lone_set_literal_expects_literal():
    action = _action([
        _ce("assigned_technician", "WashTechnician",
            SetField(field_name="technician_rating", value=Literal(value=3.5))),
    ])
    joined = "\n".join(_build_cross_entity_effect_assertions(
        action, {"_ce_0": {"technician_rating": 4.89}}, {0: "_ce_0"}))
    assert "_expected = 3.5" in joined


def test_set_fieldref_then_increment_composes():
    action = _action([
        _ce("assigned_technician", "WashTechnician",
            SetField(field_name="technician_rating",
                     value=FieldRef(path=["this", "quality_rating"]))),
        _ce("assigned_technician", "WashTechnician",
            IncrementField(field_name="technician_rating", amount=1.0)),
    ])
    joined = "\n".join(_build_cross_entity_effect_assertions(
        action, {"_ce_0": {"technician_rating": 4.0}}, {0: "_ce_0", 1: "_ce_0"}))
    assert '_expected = (data["quality_rating"] + 1.0)' in joined
