"""Computed ArithExpr `set` effects are bounds-guarded like increments and literal sets.

For an int target, the GT and the generated tests both truncate the result with int(). The
end-to-end tests check that the generated GT passes its own `grow` tests on both branches.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent.parent))

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import EntityDef, FieldDef
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, SetField, IncrementField, ArithExpr,
    _bounds_guarded, _int_coerce_arith,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.test_model import (
    _composed_expected_by_field, _effects_overflow_field,
)
from staminabench.benchmarks.restful_server_generation.generate_code import generate_code


# --- Unit tests for bounds guarding ---

def test_arith_set_is_now_bounds_guarded():
    fdef = FieldDef(name="x", type="int", minimum=0, maximum=100)
    effect = SetField(field_name="x", value=ArithExpr(src="this.y * 3"))
    assert _bounds_guarded(effect, fdef) is True


def test_arith_set_still_unguarded_without_bounds():
    fdef = FieldDef(name="x", type="int")
    effect = SetField(field_name="x", value=ArithExpr(src="this.y * 3"))
    assert _bounds_guarded(effect, fdef) is False


def test_non_numeric_field_not_guarded():
    fdef = FieldDef(name="x", type="string")
    effect = SetField(field_name="x", value=ArithExpr(src="this.y"))
    assert _bounds_guarded(effect, fdef) is False


# --- Unit tests for symmetric int() coercion ---

def test_int_coerce_wraps_arith_on_int_target():
    fdef = FieldDef(name="x", type="int", maximum=100)
    assert _int_coerce_arith("item.y * 1.08", fdef, has_arith=True) == "int(item.y * 1.08)"


def test_int_coerce_leaves_float_target_alone():
    fdef = FieldDef(name="x", type="float", maximum=100)
    assert _int_coerce_arith("item.y * 1.08", fdef, has_arith=True) == "item.y * 1.08"


def test_int_coerce_leaves_non_arith_alone():
    """Increments and literal sets are already integer-valued and stay unwrapped."""
    fdef = FieldDef(name="x", type="int", maximum=100)
    assert _int_coerce_arith("item.x + 5", fdef, has_arith=False) == "item.x + 5"


# --- Unit tests for the expected value and the overflow decision ---

def _entity_with_bound(maximum):
    return EntityDef(name="Widget", fields={
        "id": FieldDef(name="id", type="string", primary=True),
        "size": FieldDef(name="size", type="int", minimum=0, maximum=maximum),
        "base": FieldDef(name="base", type="int", minimum=0, maximum=1000),
    })


def _set_size_action():
    return ActionDef(
        entity="Widget", name="grow", status_field="state",
        from_values=("a",), target_value="b",
        effects=(SetField(field_name="size", value=ArithExpr(src="this.base * 3")),),
    )


def test_expected_value_truncates_int_target():
    entity = _entity_with_bound(1000)
    action = ActionDef(
        entity="Widget", name="grow", status_field="state",
        from_values=("a",), target_value="b",
        effects=(SetField(field_name="size", value=ArithExpr(src="this.base + 0.9")),),
    )
    expected = _composed_expected_by_field(action, {"base": 7}, entity)
    assert expected["size"] == 7  # int(7.9) rather than 7.9.


def test_overflow_detected_when_result_exceeds_max():
    entity = _entity_with_bound(10)
    action = _set_size_action()
    # this.base * 3 = 15 is above the max of 10.
    assert _effects_overflow_field(action, {"base": 5}, entity) == "size"


def test_no_overflow_when_result_in_bounds():
    entity = _entity_with_bound(1000)
    action = _set_size_action()
    assert _effects_overflow_field(action, {"base": 5}, entity) is None


# --- End-to-end tests that the GT passes its own suite for both branches ---

def _base_schema():
    """Return a one-entity schema whose `grow` action sets size = this.base * 3."""
    return {
        "schema": "1.0",
        "name": "arith_bounds_test",
        "types": {
            "WidgetState": {"kind": "enum", "values": ["a", "b"]},
        },
        "entities": {
            "Widget": {
                "fields": {
                    "id": {"type": "string", "primary": True, "required": True},
                    "state": {"type": "WidgetState", "required": True},
                    "size": {"type": "int", "minimum": 0, "maximum": 100, "required": True},
                    "base": {"type": "int", "minimum": 0, "maximum": 1000, "required": True},
                }
            }
        },
        "analytics": [],
        "actions": [
            {
                "entity": "Widget", "name": "grow", "status_field": "state",
                "from_values": ["a"], "target_value": "b",
                "effects": [
                    {"type": "set_field", "field_name": "size",
                     "value": {"arith_expr": "this.base * 3"}},
                ],
            }
        ],
    }


def _run_generated_suite(schema, tmp_path, name):
    out = generate_code(schema, tmp_path / name, verbose=False, rng=0)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-q",
         "-k", "grow"],
        cwd=out, capture_output=True, text=True,
    )
    return result


def test_e2e_gt_passes_own_suite_for_arith_set(tmp_path):
    """The GT agrees with its generated tests on whichever branch the seed picks."""
    schema = _base_schema()
    result = _run_generated_suite(schema, tmp_path, "in_bounds")
    assert result.returncode == 0, (
        f"GT failed its own suite:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


def test_e2e_gt_passes_own_suite_when_arith_overflows(tmp_path):
    schema = _base_schema()
    # A base of at least 10 puts this.base * 3 above the size max of 2.
    schema["entities"]["Widget"]["fields"]["size"]["maximum"] = 2
    schema["entities"]["Widget"]["fields"]["base"]["minimum"] = 10
    result = _run_generated_suite(schema, tmp_path, "overflow")
    assert result.returncode == 0, (
        f"GT failed its own suite (overflow branch):\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


def test_e2e_gt_passes_own_suite_float_expr_int_target(tmp_path):
    """GT and tests agree on int() truncation of a float expression into an int field."""
    schema = _base_schema()
    schema["actions"][0]["effects"][0]["value"]["arith_expr"] = "this.base * 1.5"
    schema["entities"]["Widget"]["fields"]["size"]["maximum"] = 100000
    result = _run_generated_suite(schema, tmp_path, "float_int")
    assert result.returncode == 0, (
        f"GT failed its own suite (float→int):\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
