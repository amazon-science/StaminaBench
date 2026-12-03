"""`_generate_field_value` keeps float values inside the field's [min, max].

A value rounded to 2 decimals can land past a bound that is not a multiple of 0.01.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import FieldDef
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import _generate_field_value


def test_float_value_never_below_minimum_after_rounding():
    fd = FieldDef(name="mp", type="float", required=False, nullable=False,
                  minimum=0.001, maximum=1.0)
    for seed in range(30000):
        v = _generate_field_value("mp", fd, rng=np.random.default_rng(seed))
        assert 0.001 <= v <= 1.0, f"seed {seed} produced out-of-bounds {v}"


def test_float_value_never_above_maximum_after_rounding():
    fd = FieldDef(name="ratio", type="float", required=True, nullable=False,
                  minimum=0.0, maximum=0.005)
    for seed in range(30000):
        v = _generate_field_value("ratio", fd, rng=np.random.default_rng(seed))
        assert 0.0 <= v <= 0.005, f"seed {seed} produced out-of-bounds {v}"


def test_float_value_for_code_generation_in_bounds():
    fd = FieldDef(name="mp", type="float", required=False, nullable=False,
                  minimum=0.001, maximum=1.0)
    for seed in range(5000):
        s = _generate_field_value("mp", fd, for_code_generation=True,
                                  rng=np.random.default_rng(seed))
        assert 0.001 <= float(s) <= 1.0, f"seed {seed} produced out-of-bounds {s}"
