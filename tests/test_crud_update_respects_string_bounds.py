#!/usr/bin/env python3
"""The CRUD test's UPDATE step sends a `name` that fits the field's `min_len` and `max_len`.

An unconstrained string name keeps the "Updated Name" literal. A missing or non-string name gets
no mutation.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import EntityDef, FieldDef
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import CRUDTestSpec

# Uneven bounds catch a fix that only handles round numbers.
SUPPLYPRODUCT_MIN_LEN, SUPPLYPRODUCT_MAX_LEN = 15, 1000


def _spec(name_field=None, extra=None):
    fields = {"id": FieldDef(name="id", type="string", primary=True)}
    if name_field is not None:
        fields["name"] = name_field
    if extra:
        fields.update(extra)
    entity = EntityDef(name="SupplyProduct", fields=fields)
    return CRUDTestSpec(
        name="supplyproduct_crud",
        description="CRUD for SupplyProduct",
        entity=entity,
        test_data={"id": "test_id", "name": "n" * 460},
    )


def _updated_value(spec):
    """Return the value the emitted test assigns to `name`, or None when it assigns nothing."""
    step = spec._update_step()
    if not step:
        return None
    return eval(step.split("=", 1)[1].strip())


def test_the_update_value_satisfies_a_min_len_of_15():
    value = _updated_value(_spec(FieldDef(name="name", type="string",
                                         min_len=SUPPLYPRODUCT_MIN_LEN,
                                         max_len=SUPPLYPRODUCT_MAX_LEN)))
    assert len(value) >= SUPPLYPRODUCT_MIN_LEN, (
        f"{value!r} is {len(value)} chars, below the declared min_len "
        f"{SUPPLYPRODUCT_MIN_LEN}, so the GT answers 422 to its own PATCH"
    )


@pytest.mark.parametrize("min_len", [13, 15, 40, 200])
def test_any_min_len_is_satisfied(min_len):
    """Every min_len above 12, the length of "Updated Name", needs padding."""
    value = _updated_value(_spec(FieldDef(name="name", type="string", min_len=min_len)))
    assert len(value) >= min_len


@pytest.mark.parametrize("max_len", [4, 8, 12, 50])
def test_any_max_len_is_respected(max_len):
    """A max_len below 12 needs truncation."""
    value = _updated_value(_spec(FieldDef(name="name", type="string", max_len=max_len)))
    assert len(value) <= max_len


def test_a_min_and_max_together_land_inside_the_window():
    value = _updated_value(_spec(FieldDef(name="name", type="string",
                                          min_len=20, max_len=25)))
    assert 20 <= len(value) <= 25


def test_an_unconstrained_name_still_gets_the_readable_literal():
    value = _updated_value(_spec(FieldDef(name="name", type="string")))
    assert value == "Updated Name"


def test_an_entity_without_a_name_field_emits_no_mutation():
    """PATCH is still exercised, with the created row's own values."""
    assert _spec(name_field=None)._update_step() == ""


def test_a_non_string_name_field_emits_no_mutation():
    """`name` need not be a string. Assigning a string to an int field would get a 422."""
    assert _spec(FieldDef(name="name", type="int"))._update_step() == ""


def test_both_generated_bodies_carry_the_fitted_value():
    """`generate_code` and `generate_standalone_code` both emit the UPDATE step."""
    spec = _spec(FieldDef(name="name", type="string",
                          min_len=SUPPLYPRODUCT_MIN_LEN, max_len=SUPPLYPRODUCT_MAX_LEN))
    fitted = _updated_value(spec)
    for body in (spec.generate_code(), spec.generate_standalone_code()):
        assert repr(fitted) in body
        assert '"Updated Name"' not in body
