#!/usr/bin/env python3
"""Test script to verify deterministic schema generation"""

import sys
import tempfile
from pathlib import Path
import yaml

# Add project to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.generate_schema import generate_schema


def test_same_seed_same_output():
    """Test that same seed produces identical schemas"""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Generate schema twice with same seed
        output1 = tmpdir / "schema1.yaml"
        output2 = tmpdir / "schema2.yaml"

        ir1 = generate_schema(
            num_entities=3,
            num_operations=3,
            num_links=2,
            output=str(output1),
            rng=42
        )

        ir2 = generate_schema(
            num_entities=3,
            num_operations=3,
            num_links=2,
            output=str(output2),
            rng=42
        )

        # Load and compare YAML files
        with open(output1) as f:
            schema1 = yaml.safe_load(f)
        with open(output2) as f:
            schema2 = yaml.safe_load(f)

        assert schema1 == schema2, (
            f"Same seed produced different schemas.\n"
            f"Schema 1: {schema1}\nSchema 2: {schema2}"
        )


def test_different_seed_different_output():
    """Test that different seeds produce different schemas"""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        output1 = tmpdir / "schema1.yaml"
        output2 = tmpdir / "schema2.yaml"

        ir1 = generate_schema(
            num_entities=3,
            num_operations=3,
            num_links=2,
            output=str(output1),
            rng=42
        )

        ir2 = generate_schema(
            num_entities=3,
            num_operations=3,
            num_links=2,
            output=str(output2),
            rng=100
        )

        # Load YAML files
        with open(output1) as f:
            schema1 = yaml.safe_load(f)
        with open(output2) as f:
            schema2 = yaml.safe_load(f)

        assert schema1 != schema2, "Different seeds produced identical schemas (unexpected)"


def test_scenario_specific_seeds():
    """Test that scenario-specific seed formula works"""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        base_seed = 42

        # Simulate two scenarios
        scenario_0_seed = base_seed + 0
        scenario_1_seed = base_seed + 1

        output0a = tmpdir / "scenario_0_a.yaml"
        output0b = tmpdir / "scenario_0_b.yaml"
        output1 = tmpdir / "scenario_1.yaml"

        # Generate scenario 0 twice
        generate_schema(
            num_entities=2,
            num_operations=2,
            num_links=1,
            output=str(output0a),
            rng=scenario_0_seed
        )

        generate_schema(
            num_entities=2,
            num_operations=2,
            num_links=1,
            output=str(output0b),
            rng=scenario_0_seed
        )

        # Generate scenario 1
        generate_schema(
            num_entities=2,
            num_operations=2,
            num_links=1,
            output=str(output1),
            rng=scenario_1_seed
        )

        # Load YAML files
        with open(output0a) as f:
            schema0a = yaml.safe_load(f)
        with open(output0b) as f:
            schema0b = yaml.safe_load(f)
        with open(output1) as f:
            schema1 = yaml.safe_load(f)

        assert schema0a == schema0b, "Same scenario produced different schemas"
        assert schema0a != schema1, "Different scenarios produced identical schemas"


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
