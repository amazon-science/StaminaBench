#!/usr/bin/env python3
"""The continuity validator's zero-overlap check follows entity renames.

An entity that carries over under a new name, even through a rename chain, counts as continuity.
A bundle where nothing carries over, by name or by rename, still raises.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
    RESTContinuityValidator, RESTChangeBundle,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
    AddEntity, DeleteEntity, RenameEntity,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef,
)
from staminabench.framework.interfaces import Change


def _entity(name):
    return EntityDef(name=name, fields={"id": FieldDef(name="id", type="string", primary=True)})


def _spec(*names):
    return IR(schema_version="1", name="t", enums={},
              entities={n: _entity(n) for n in names}, analytics=[])


def _validate(old_names, new_names, specs):
    RESTContinuityValidator().validate(
        _spec(*old_names), _spec(*new_names),
        Change(data=RESTChangeBundle(specs=list(specs)), descriptions=[]),
        num_changes=len(specs),
    )


def test_a_rename_chain_over_the_only_entity_is_continuous():
    """The only entity is renamed twice in one bundle, Vendor -> Supplier -> Partner."""
    _validate(["Vendor"], ["Partner"],
              [RenameEntity("Vendor", "Supplier"), RenameEntity("Supplier", "Partner")])


def test_renaming_every_entity_at_once_is_continuous():
    """Two renamed entities keep no names in common."""
    _validate(["File", "Entry"], ["FileStaleDebugMigrated", "EntryDouble"],
              [RenameEntity("File", "FileStaleDebugMigrated"),
               RenameEntity("Entry", "EntryDouble")])


def test_a_rename_plus_a_delete_of_the_rest_is_continuous():
    """One entity carries over by rename while the other is legitimately deleted."""
    _validate(["PowerSession", "ChargingStation"], ["ChargingNode"],
              [RenameEntity("ChargingStation", "ChargingNode"),
               DeleteEntity("PowerSession")])


def test_a_surviving_name_is_still_continuous():
    _validate(["Plant", "PlantSwap"], ["Plant", "GardenLocation"],
              [AddEntity(entity=_entity("GardenLocation")),
               DeleteEntity("PlantSwap")])


def test_wholesale_replacement_is_still_rejected():
    """Nothing carries over, by name or by rename."""
    with pytest.raises(ValueError, match="no entity carried over"):
        _validate(["Vendor"], ["Partner"],
                  [AddEntity(entity=_entity("Partner")), DeleteEntity("Vendor")])


def test_an_unexplained_replacement_is_rejected_by_the_earlier_check():
    """A bundle explaining nothing fails the appear/disappear check first."""
    with pytest.raises(ValueError, match="not explained by ChangeSpecs"):
        _validate(["Vendor"], ["Partner"], [])


def test_a_rename_cycle_terminates():
    """A -> B and B -> A cannot come from a valid bundle. The walk must still terminate."""
    with pytest.raises(ValueError, match="no entity carried over"):
        _validate(["A"], ["C"], [RenameEntity("A", "B"), RenameEntity("B", "A"),
                                 AddEntity(entity=_entity("C")), DeleteEntity("A")])


def test_an_empty_old_schema_is_exempt():
    """Turn 0 has nothing to carry over from."""
    _validate([], ["Plant"], [AddEntity(entity=_entity("Plant"))])
