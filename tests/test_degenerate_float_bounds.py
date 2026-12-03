#!/usr/bin/env python3
"""The valid values in float boundary tests stay inside the field's own range.

A range narrower than the 1e-4 probe offset, including a degenerate one, clamps the probe to the
bound. Wider and one-sided ranges keep the offset.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import EntityDef, FieldDef
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import ValidationTestSpec


def _entity(minimum, maximum):
    return EntityDef(
        name="DoughFormula",
        fields={
            "id": FieldDef(name="id", type="string", primary=True),
            "baker_percentage_flour": FieldDef(
                name="baker_percentage_flour",
                type="float",
                required=True,
                nullable=False,
                minimum=minimum,
                maximum=maximum,
            ),
        },
    )


def _valid_values(minimum, maximum):
    """Return the values the generated below-min and above-max tests declare valid."""
    spec = ValidationTestSpec(
        name="validation",
        description="float bound probes",
        entity=_entity(minimum, maximum),
        enums={},
    )
    code = spec.generate_code()
    values = []
    for line in code.splitlines():
        # `invalid_data` also contains "valid_data", hence the exact-assignment match.
        if line.strip().startswith("valid_data = {"):
            values.append(eval(line.split("valid_data = ", 1)[1])["baker_percentage_flour"])
    return values


@pytest.mark.parametrize(
    "minimum,maximum",
    [
        (100.0, 100.0),
        (0.5, 0.5),
        (10.0, 10.00005),    # this range is narrower than the 1e-4 offset
        (-3.0, -3.0),
    ],
)
def test_probe_values_stay_inside_a_narrow_range(minimum, maximum):
    values = _valid_values(minimum, maximum)
    assert values, "expected a below-min and an above-max test to be generated"
    for v in values:
        assert minimum <= v <= maximum, f"{v} is outside [{minimum}, {maximum}]"


def test_wide_range_still_probes_just_inside_the_bounds():
    """A normal range keeps the 1e-4 offset that makes the probe meaningful."""
    values = _valid_values(0.0, 100.0)
    assert 1e-4 in [round(v, 8) for v in values]
    assert 99.9999 in [round(v, 8) for v in values]


def test_a_bound_on_one_side_only_is_unaffected():
    """With no opposing bound there is nothing to clamp against."""
    assert 100.0001 in _valid_values(100.0, None)
    assert 99.9999 in _valid_values(None, 100.0)
