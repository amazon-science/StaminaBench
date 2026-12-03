"""Schemas from the paper's programmatic dataset load into plain Python values.

Some of their values are numpy scalars stored with python tags that `yaml.safe_load`
rejects. The fixture is scenario_0/schemas/turn_1.yaml from programmatic.zip.
"""

import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.describe_schema import describe_schema
from staminabench.benchmarks.restful_server_generation.generate_code import generate_code
from staminabench.benchmarks.restful_server_generation.generate_schema_change import generate_schema_changes
from staminabench.benchmarks.restful_server_generation.generate_test_suite import generate_test_suite
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_load import load_schema_yaml

PAPER_SCHEMA = Path(__file__).parent / "data" / "paper_programmatic_scenario_0_turn_1.yaml"


def _only_plain_values(obj):
    if isinstance(obj, dict):
        return all(_only_plain_values(k) and _only_plain_values(v) for k, v in obj.items())
    if isinstance(obj, list):
        return all(_only_plain_values(v) for v in obj)
    return obj is None or type(obj) in (str, int, float, bool)


def test_safe_load_rejects_the_paper_schema():
    with pytest.raises(yaml.constructor.ConstructorError):
        yaml.safe_load(PAPER_SCHEMA.read_text())


def test_numpy_scalars_load_as_plain_values():
    schema = load_schema_yaml(PAPER_SCHEMA)
    assert _only_plain_values(schema)
    field = schema["entities"]["Dog"]["fields"]["end_external_public"]
    assert field == {"type": "datetime", "required": False, "nullable": False}


def test_other_python_tags_are_rejected(tmp_path):
    path = tmp_path / "schema.yaml"
    path.write_text("x: !!python/object/apply:os.getcwd []\n")
    with pytest.raises(yaml.constructor.ConstructorError):
        load_schema_yaml(path)


def test_schema_tools_accept_the_paper_schema(tmp_path):
    out = generate_code(str(PAPER_SCHEMA), tmp_path / "gt", verbose=False)
    assert (out / "app" / "main.py").exists()
    out = generate_test_suite(str(PAPER_SCHEMA), tmp_path / "tests", verbose=False)
    assert (out / "run_all_tests.py").exists()
    assert "end_external_public" in describe_schema(str(PAPER_SCHEMA))


def test_changed_paper_schema_is_written_without_python_tags(tmp_path):
    out = tmp_path / "turn_2.yaml"
    generate_schema_changes(str(PAPER_SCHEMA), n_changes=3, rng=0, output_schema=out, verbose=False)
    assert _only_plain_values(yaml.safe_load(out.read_text()))
