"""A numeric field that declares only one of its bounds is still sampled inside it.

`numeric_sampling_window` widens the invented default side when a declared bound lies beyond
it. `_generate_field_value` and `_sample_in_bounds_numeric` both sample from that window.
"""
import numpy as np
import pytest

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    FieldDef, numeric_sampling_window,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _generate_field_value
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.generator import ChangeGenerator


def _field(**kw):
    return FieldDef(name="f", required=True, nullable=False, **kw)


def _in_bounds(value, field_def):
    if field_def.minimum is not None and value < field_def.minimum:
        return False
    if field_def.maximum is not None and value > field_def.maximum:
        return False
    return True


# The declared bound is on the far side of the invented default in every case.
FAR_SIDED = [
    _field(type="float", minimum=5000.0),
    _field(type="float", maximum=-10.0),
    _field(type="int", minimum=5000),
    _field(type="int", maximum=-10),
]


@pytest.mark.parametrize("field_def", FAR_SIDED)
def test_generate_field_value_stays_in_declared_bounds(field_def):
    for seed in range(20):
        value = _generate_field_value("f", field_def, rng=np.random.default_rng(seed))
        assert _in_bounds(value, field_def), (
            f"{value} outside [{field_def.minimum}, {field_def.maximum}]"
        )


@pytest.mark.parametrize("field_def", FAR_SIDED)
def test_set_field_literal_stays_in_declared_bounds(field_def):
    """A literal on the wrong side of the bound would make the happy path it feeds return 409."""
    gen = ChangeGenerator.__new__(ChangeGenerator)
    for seed in range(20):
        gen.rng = np.random.default_rng(seed)
        value = gen._sample_in_bounds_numeric(field_def, 0, 100)
        assert _in_bounds(value, field_def), (
            f"{value} outside [{field_def.minimum}, {field_def.maximum}]"
        )


def test_a_declared_bound_is_never_replaced_by_a_default():
    """The invented side moves. The declared side never does."""
    assert numeric_sampling_window(_field(type="int", minimum=5000), 0, 1000) == (5000, 5000)
    assert numeric_sampling_window(_field(type="int", maximum=-10), 0, 1000) == (-10, -10)


def test_defaults_are_used_only_where_no_bound_is_declared():
    assert numeric_sampling_window(_field(type="int"), 0, 1000) == (0, 1000)
    assert numeric_sampling_window(_field(type="int", minimum=5), 0, 1000) == (5, 1000)
    assert numeric_sampling_window(_field(type="int", maximum=5), 0, 1000) == (0, 5)


def test_a_window_inside_the_defaults_is_left_alone():
    field_def = _field(type="float", minimum=10.0, maximum=90.0)
    assert numeric_sampling_window(field_def, 0.0, 1000.0) == (10.0, 90.0)


def test_a_degenerate_declared_range_is_preserved():
    """A legal `minimum == maximum` range samples that single point."""
    field_def = _field(type="float", minimum=100.0, maximum=100.0)
    assert numeric_sampling_window(field_def, 0.0, 1000.0) == (100.0, 100.0)
    value = _generate_field_value("f", field_def, rng=np.random.default_rng(0))
    assert value == 100.0
