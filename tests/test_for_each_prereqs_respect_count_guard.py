#!/usr/bin/env python3
"""For-each effects over one list field share their prereq members instead of seating their own.

The shared members respect the list's count-guard ceiling. `_for_each_prereq_ids` names exactly
the entities the builder creates.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, ListType, RefType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Aggregate, Comparison, Literal, CompOp, ForEachEffect, CrossEntityEffect,
    SetField, IncrementField,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir import test_model as tm

# A ceiling of 2 catches a fix that only handles a ceiling of 1.
COUNT_CEILING_GUARD = 3       # count(maintenance_records) < 3 allows at most 2 members
PRIORITY_SET = "high"
STATUS_SET = "in_progress"


def _ir():
    """Build a GardenPlot with MaintenanceTask lists and a single ref for the cross-entity cases."""
    task = EntityDef(
        name="MaintenanceTask",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "priority": FieldDef(name="priority", type="string", required=True),
            "maintenance_status": FieldDef(name="maintenance_status", type="string",
                                          required=True),
            "estimated_hours": FieldDef(name="estimated_hours", type="float", required=True,
                                        minimum=0.0, maximum=100.0),
        },
    )
    plot = EntityDef(
        name="GardenPlot",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "maintenance_records": FieldDef(
                name="maintenance_records",
                type=ListType(of=RefType(entity="MaintenanceTask")),
            ),
            "other_records": FieldDef(
                name="other_records",
                type=ListType(of=RefType(entity="MaintenanceTask")),
            ),
            "lead_task": FieldDef(name="lead_task", type=RefType(entity="MaintenanceTask")),
            "watering_frequency_days": FieldDef(name="watering_frequency_days", type="int",
                                                required=True, minimum=2, maximum=21),
        },
    )
    ir = IR(schema_version="1", name="t", enums={},
            entities={"MaintenanceTask": task, "GardenPlot": plot}, analytics=[])
    return ir, plot


def _count_guard(op, threshold, list_field="maintenance_records"):
    return Comparison(
        left=Aggregate(func="count", list_field=list_field, ref_entity="MaintenanceTask"),
        op=op,
        right=Literal(value=threshold),
    )


def _for_each(field_name, value, list_field="maintenance_records"):
    return ForEachEffect(
        list_field=list_field,
        ref_entity="MaintenanceTask",
        effect=SetField(field_name=field_name, value=Literal(value=value)),
    )


def _for_each_increment(field_name, amount, list_field="maintenance_records"):
    return ForEachEffect(
        list_field=list_field,
        ref_entity="MaintenanceTask",
        effect=IncrementField(field_name=field_name, amount=amount),
    )


def _members_by_field(effects, conditions=()):
    """Return the prereq ids the effect builder seats, grouped by the list field they land in."""
    ir, plot = _ir()
    conds = tuple(conditions)
    steps, data_map, ce_map = tm._build_effect_prereq_steps(
        tuple(effects), plot, ir, count_limits=tm._extract_count_limits(conds),
    )
    by_field = {}
    for _, _, list_field, ref_id in steps:
        by_field.setdefault(list_field, []).append(ref_id)
    return by_field, data_map, ce_map


def _action(effects, conditions=()):
    return ActionDef(
        entity="GardenPlot", name="start_maintenance", status_field="status",
        from_values=("allocated", "available"), target_value="under_maintenance",
        conditions=tuple(conditions), effects=tuple(effects),
    )


# --------------------------------------------------------------------------------------------
# Effects over one list share members
# --------------------------------------------------------------------------------------------

def test_two_for_each_effects_share_members_under_the_ceiling():
    """Four effects, two of them for-each, seat two members under a ceiling of 2."""
    effects = [
        _for_each("priority", PRIORITY_SET),
        SetField(field_name="watering_frequency_days", value=Literal(value=5)),
        IncrementField(field_name="watering_frequency_days", amount=1),
        _for_each("maintenance_status", STATUS_SET),
    ]
    conds = [_count_guard(CompOp.LT, COUNT_CEILING_GUARD)]
    by_field, _, _ = _members_by_field(effects, conds)
    assert by_field["maintenance_records"] == ["_fe_0", "_fe_1"]


def test_two_for_each_effects_share_their_members_with_no_guard_at_all():
    """Both effects iterate the same list at runtime and reach the same members."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    by_field, _, _ = _members_by_field(effects)
    assert by_field["maintenance_records"] == ["_fe_0", "_fe_1"]


def test_three_for_each_effects_over_one_list_still_share():
    effects = [
        _for_each("priority", PRIORITY_SET),
        _for_each("maintenance_status", STATUS_SET),
        _for_each_increment("estimated_hours", 1.0),
    ]
    by_field, _, _ = _members_by_field(effects,
                                       [_count_guard(CompOp.LT, COUNT_CEILING_GUARD)])
    assert by_field["maintenance_records"] == ["_fe_0", "_fe_1"]


def test_one_prereq_entity_is_posted_per_member_not_per_effect():
    """The steps are what the test suite POSTs. A duplicate id would be created twice."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    by_field, data_map, _ = _members_by_field(effects)
    posted = by_field["maintenance_records"]
    assert len(posted) == len(set(posted))
    assert set(posted) == set(data_map)


# --------------------------------------------------------------------------------------------
# The ceiling itself
# --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("op,threshold,expected", [
    (CompOp.LT, 3, 2),
    (CompOp.LT, 2, 1),
    (CompOp.LTE, 1, 1),
    (CompOp.LTE, 2, 2),
    (CompOp.LTE, 5, 2),    # the default of 2 wins over this higher ceiling
    (CompOp.EQ, 1, 1),
    (CompOp.EQ, 2, 2),
])
def test_member_count_respects_every_upper_bound_count_guard(op, threshold, expected):
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    by_field, _, _ = _members_by_field(effects, [_count_guard(op, threshold)])
    assert len(by_field["maintenance_records"]) == expected


def test_a_ceiling_of_one_seats_exactly_one_shared_member():
    """`count(maintenance_records) < 2` allows a single member. Two effects must not make two."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    by_field, _, _ = _members_by_field(effects, [_count_guard(CompOp.LT, 2)])
    assert by_field["maintenance_records"] == ["_fe_0"]


def test_a_lower_bound_count_guard_does_not_cap_anything():
    """`_extract_count_limits` ignores `count >= 5`, which is not a ceiling."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    by_field, _, _ = _members_by_field(effects, [_count_guard(CompOp.GTE, 5)])
    assert by_field["maintenance_records"] == ["_fe_0", "_fe_1"]


def test_the_tightest_of_two_ceilings_on_one_list_wins():
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    conds = [_count_guard(CompOp.LTE, 2), _count_guard(CompOp.LT, 2)]
    by_field, _, _ = _members_by_field(effects, conds)
    assert by_field["maintenance_records"] == ["_fe_0"]


# --------------------------------------------------------------------------------------------
# Distinct lists and the cross-entity path are unaffected
# --------------------------------------------------------------------------------------------

def test_for_each_effects_over_distinct_lists_get_distinct_members():
    """Sharing is per list field. A second list gets its own members."""
    effects = [
        _for_each("priority", PRIORITY_SET),
        _for_each("maintenance_status", STATUS_SET, list_field="other_records"),
    ]
    by_field, _, _ = _members_by_field(effects)
    assert by_field["maintenance_records"] == ["_fe_0", "_fe_1"]
    assert by_field["other_records"] == ["_fe_2", "_fe_3"]


def test_a_ceiling_on_one_list_does_not_cap_the_other():
    effects = [
        _for_each("priority", PRIORITY_SET),
        _for_each("maintenance_status", STATUS_SET, list_field="other_records"),
    ]
    conds = [_count_guard(CompOp.LT, 2)]  # this guard is on maintenance_records only
    by_field, _, _ = _members_by_field(effects, conds)
    assert by_field["maintenance_records"] == ["_fe_0"]
    assert by_field["other_records"] == ["_fe_1", "_fe_2"]


def test_cross_entity_prereqs_are_still_deduplicated_by_ref_field_and_entity():
    effects = [
        CrossEntityEffect(ref_field="lead_task", ref_entity="MaintenanceTask",
                          effect=SetField(field_name="priority",
                                          value=Literal(value=PRIORITY_SET))),
        CrossEntityEffect(ref_field="lead_task", ref_entity="MaintenanceTask",
                          effect=IncrementField(field_name="estimated_hours", amount=1.0)),
    ]
    by_field, _, ce_map = _members_by_field(effects)
    assert by_field["lead_task"] == ["_ce_0"]
    assert ce_map == {0: "_ce_0", 1: "_ce_0"}


def test_cross_entity_and_for_each_ids_are_numbered_independently():
    effects = [
        CrossEntityEffect(ref_field="lead_task", ref_entity="MaintenanceTask",
                          effect=SetField(field_name="priority",
                                          value=Literal(value=PRIORITY_SET))),
        _for_each("maintenance_status", STATUS_SET),
        _for_each("priority", PRIORITY_SET),
    ]
    by_field, _, _ = _members_by_field(effects)
    assert by_field["lead_task"] == ["_ce_0"]
    assert by_field["maintenance_records"] == ["_fe_0", "_fe_1"]


def test_an_unknown_for_each_ref_entity_still_raises():
    ir, plot = _ir()
    effects = (ForEachEffect(list_field="maintenance_records", ref_entity="Ghost",
                             effect=SetField(field_name="priority",
                                             value=Literal(value=PRIORITY_SET))),)
    with pytest.raises(RuntimeError, match="ForEachEffect references unknown entity: Ghost"):
        tm._build_effect_prereq_steps(effects, plot, ir, count_limits={})


# --------------------------------------------------------------------------------------------
# The id map and the effect assertions agree with what was POSTed
# --------------------------------------------------------------------------------------------

def test_the_id_map_names_exactly_the_members_the_builder_creates():
    """`_for_each_prereq_ids` and the builder agree on which ids exist."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    conds = [_count_guard(CompOp.LT, COUNT_CEILING_GUARD)]
    limits = tm._extract_count_limits(tuple(conds))
    by_field, data_map, _ = _members_by_field(effects, conds)
    ids_by_index = tm._for_each_prereq_ids(tuple(effects), limits)
    named = {i for ids in ids_by_index.values() for i in ids}
    assert named == set(data_map)
    assert ids_by_index[0] == ids_by_index[1]


def test_both_for_each_effects_reach_every_member_in_the_expected_values():
    """Two effects on different fields of the same list each assert on both members."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    conds = [_count_guard(CompOp.LT, COUNT_CEILING_GUARD)]
    limits = tm._extract_count_limits(tuple(conds))
    _, data_map, _ = _members_by_field(effects, conds)
    expected = tm._for_each_expected_values(_action(effects, conds), data_map, limits)
    assert expected[("maintenance_records", "MaintenanceTask", "priority")] == {
        "_fe_0": PRIORITY_SET, "_fe_1": PRIORITY_SET,
    }
    assert expected[("maintenance_records", "MaintenanceTask", "maintenance_status")] == {
        "_fe_0": STATUS_SET, "_fe_1": STATUS_SET,
    }


def test_a_set_then_increment_chain_on_one_field_folds_once_per_member():
    """A set and an increment on the same field compose on each shared member."""
    effects = [
        ForEachEffect(list_field="maintenance_records", ref_entity="MaintenanceTask",
                      effect=SetField(field_name="estimated_hours", value=Literal(value=10.0))),
        _for_each_increment("estimated_hours", 2.5),
    ]
    limits = {}
    _, data_map, _ = _members_by_field(effects)
    expected = tm._for_each_expected_values(_action(effects), data_map, limits)
    assert expected[("maintenance_records", "MaintenanceTask", "estimated_hours")] == {
        "_fe_0": 12.5, "_fe_1": 12.5,
    }


def test_expected_values_are_keyed_only_by_members_that_exist():
    """A ceiling of 1 means the assertions must mention one member, not two."""
    effects = [_for_each("priority", PRIORITY_SET), _for_each("maintenance_status", STATUS_SET)]
    conds = [_count_guard(CompOp.LT, 2)]
    limits = tm._extract_count_limits(tuple(conds))
    _, data_map, _ = _members_by_field(effects, conds)
    expected = tm._for_each_expected_values(_action(effects, conds), data_map, limits)
    for value_by_id in expected.values():
        assert set(value_by_id) == {"_fe_0"}
