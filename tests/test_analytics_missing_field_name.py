#!/usr/bin/env python3
"""An add_analytics change that aggregates a field must name an existing numeric field.

`change_item_to_change_spec` returns None otherwise. Only count may omit field_name.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.llm_samplers import (
    AnalyticsSpec,
    ChangeItem,
    change_item_to_change_spec,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef,
)


def _ir():
    return IR(
        schema_version="1.0", name="t", enums={}, analytics=[], actions={},
        entities={
            "BakingResult": EntityDef(
                name="BakingResult",
                fields={
                    "id": FieldDef(name="id", type="int"),
                    "score": FieldDef(name="score", type="int"),
                    "notes": FieldDef(name="notes", type="string"),
                },
            ),
        },
    )


@pytest.mark.parametrize("operation", ["sum", "avg", "max", "min"])
def test_missing_field_name_is_rejected(operation):
    """A field-aggregating operation with no field_name must not build a change."""
    spec = ChangeItem(
        type="add_analytics",
        analytics=AnalyticsSpec(
            entity_name="BakingResult", operation=operation, field_name=None
        )
    )
    assert change_item_to_change_spec(spec, _ir()) is None


@pytest.mark.parametrize("field_name", ["", "None", "does_not_exist"])
def test_absent_field_is_rejected(field_name):
    """Empty, the literal string 'None', and any other absent name are all rejected."""
    spec = ChangeItem(
        type="add_analytics",
        analytics=AnalyticsSpec(
            entity_name="BakingResult", operation="sum", field_name=field_name
        )
    )
    assert change_item_to_change_spec(spec, _ir()) is None


def test_non_numeric_field_is_rejected():
    spec = ChangeItem(
        type="add_analytics",
        analytics=AnalyticsSpec(
            entity_name="BakingResult", operation="sum", field_name="notes"
        )
    )
    assert change_item_to_change_spec(spec, _ir()) is None


def test_count_needs_no_field_name():
    """count aggregates the entity rather than a field."""
    spec = ChangeItem(
        type="add_analytics",
        analytics=AnalyticsSpec(
            entity_name="BakingResult", operation="count", field_name=None
        )
    )
    change = change_item_to_change_spec(spec, _ir())
    assert change is not None
    assert change.endpoint.path == "/analytics/bakingresult/count"


def test_valid_numeric_field_still_builds():
    spec = ChangeItem(
        type="add_analytics",
        analytics=AnalyticsSpec(
            entity_name="BakingResult", operation="sum", field_name="score"
        )
    )
    change = change_item_to_change_spec(spec, _ir())
    assert change is not None
    assert change.endpoint.path == "/analytics/bakingresult/score/sum"
    assert change.endpoint.expr_src == "sum(map($, .score))"


def test_no_built_endpoint_path_can_contain_none():
    """No operation and field_name combination builds a path or expression containing 'None'."""
    for operation in ("count", "sum", "avg", "max", "min"):
        for field_name in (None, "", "None", "score"):
            spec = ChangeItem(
                type="add_analytics",
                analytics=AnalyticsSpec(
                    entity_name="BakingResult", operation=operation, field_name=field_name
                )
            )
            change = change_item_to_change_spec(spec, _ir())
            if change is not None:
                assert "None" not in change.endpoint.path
                assert ".None" not in change.endpoint.expr_src
