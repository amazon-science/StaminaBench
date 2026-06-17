"""Regression tests for issues found during iterative benchmark review.

Covers:
- RenameField substring matching
- RenameEntity path boundary safety
- operation_test.py parse_operation fallback NameError
- Ground truth generator empty collection return values
"""

from dataclasses import replace

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    AnalyticsEndpoint,
    EntityDef,
    FieldDef,
    IR,
    ScopeAll,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
    RenameField,
    RenameEntity,
)


def _make_ir(entity_name, fields, analytics):
    """Helper to build a minimal IR for testing."""
    entity = EntityDef(
        name=entity_name,
        fields={f.name: f for f in fields},
    )
    return IR(
        schema_version="1.0",
        name="test",
        enums={},
        entities={entity_name: entity},
        analytics=analytics,
    )


def _make_analytics(entity_name, field_name, op="sum"):
    """Helper to build an analytics endpoint."""
    entity_lower = entity_name.lower()
    return AnalyticsEndpoint(
        path=f"/analytics/{entity_lower}/{field_name}/{op}",
        method="GET",
        scope=ScopeAll(entity=entity_name),
        params=[],
        returns="float",
        expr_src=f"{op}(map($, .{field_name}))",
    )


class TestRenameFieldSubstringMatch:
    """Renaming field X must not corrupt field X_suffix."""

    def test_rename_does_not_corrupt_longer_field_in_expr(self):
        """Core regression: renaming 'size_obsolete' must not touch 'size_obsolete_final'."""
        fields = [
            FieldDef(name="id", type="integer", primary=True),
            FieldDef(name="size_obsolete", type="float"),
            FieldDef(name="size_obsolete_final", type="float"),
        ]
        analytics = [
            _make_analytics("Project", "size_obsolete", "sum"),
            _make_analytics("Project", "size_obsolete_final", "max"),
        ]
        ir = _make_ir("Project", fields, analytics)

        change = RenameField(
            entity_name="Project",
            old_field="size_obsolete",
            new_field="size_bob_previous",
        )
        result = change.apply(ir, dep_graph=None)

        # The renamed endpoint should be updated
        renamed_ep = result.new_ir.analytics[0]
        assert renamed_ep.expr_src == "sum(map($, .size_bob_previous))"
        assert renamed_ep.path == "/analytics/project/size_bob_previous/sum"

        # The other endpoint must NOT be corrupted
        untouched_ep = result.new_ir.analytics[1]
        assert untouched_ep.expr_src == "max(map($, .size_obsolete_final))"
        assert untouched_ep.path == "/analytics/project/size_obsolete_final/max"

    def test_rename_field_at_end_of_expression(self):
        """Field name at end of expression string should still be renamed."""
        fields = [
            FieldDef(name="id", type="integer", primary=True),
            FieldDef(name="score", type="float"),
        ]
        analytics = [_make_analytics("Item", "score", "sum")]
        ir = _make_ir("Item", fields, analytics)

        change = RenameField(entity_name="Item", old_field="score", new_field="points")
        result = change.apply(ir, dep_graph=None)

        ep = result.new_ir.analytics[0]
        assert ep.expr_src == "sum(map($, .points))"
        assert ep.path == "/analytics/item/points/sum"

    def test_rename_field_with_closing_paren(self):
        """Field followed by ')' should be renamed correctly."""
        fields = [
            FieldDef(name="id", type="integer", primary=True),
            FieldDef(name="val", type="float"),
            FieldDef(name="val_extra", type="float"),
        ]
        analytics = [
            AnalyticsEndpoint(
                path="/analytics/thing/val/sum",
                method="GET",
                scope=ScopeAll(entity="Thing"),
                params=[],
                returns="float",
                expr_src="sum(map($, .val))",
            ),
            AnalyticsEndpoint(
                path="/analytics/thing/val_extra/avg",
                method="GET",
                scope=ScopeAll(entity="Thing"),
                params=[],
                returns="float",
                expr_src="avg(map($, .val_extra))",
            ),
        ]
        ir = _make_ir("Thing", fields, analytics)

        change = RenameField(entity_name="Thing", old_field="val", new_field="amount")
        result = change.apply(ir, dep_graph=None)

        assert result.new_ir.analytics[0].expr_src == "sum(map($, .amount))"
        assert result.new_ir.analytics[1].expr_src == "avg(map($, .val_extra))"

    def test_rename_preserves_unrelated_entity_analytics(self):
        """Analytics for other entities should not be touched."""
        fields_a = [
            FieldDef(name="id", type="integer", primary=True),
            FieldDef(name="cost", type="float"),
        ]
        entity_a = EntityDef(name="Order", fields={f.name: f for f in fields_a})
        fields_b = [
            FieldDef(name="id", type="integer", primary=True),
            FieldDef(name="cost", type="float"),
        ]
        entity_b = EntityDef(name="Invoice", fields={f.name: f for f in fields_b})

        analytics = [
            _make_analytics("Order", "cost", "sum"),
            _make_analytics("Invoice", "cost", "avg"),
        ]
        ir = IR(
            schema_version="1.0",
            name="test",
            enums={},
            entities={"Order": entity_a, "Invoice": entity_b},
            analytics=analytics,
        )

        change = RenameField(entity_name="Order", old_field="cost", new_field="price")
        result = change.apply(ir, dep_graph=None)

        # Order's analytics updated
        assert result.new_ir.analytics[0].expr_src == "sum(map($, .price))"
        # Invoice's analytics untouched
        assert result.new_ir.analytics[1].expr_src == "avg(map($, .cost))"


class TestRenameEntityPathBoundaries:
    """RenameEntity path replacement uses '/' delimiters as boundaries."""

    def test_rename_entity_does_not_corrupt_similar_name(self):
        """Renaming 'task' must not affect 'tasks' entity paths."""
        fields = [
            FieldDef(name="id", type="integer", primary=True),
            FieldDef(name="score", type="float"),
        ]
        entity_task = EntityDef(name="Task", fields={f.name: f for f in fields})
        entity_tasks = EntityDef(name="Tasks", fields={f.name: f for f in fields})

        analytics = [
            _make_analytics("Task", "score", "sum"),
            _make_analytics("Tasks", "score", "avg"),
        ]
        ir = IR(
            schema_version="1.0",
            name="test",
            enums={},
            entities={"Task": entity_task, "Tasks": entity_tasks},
            analytics=analytics,
        )

        change = RenameEntity(old_name="Task", new_name="Job")
        result = change.apply(ir, dep_graph=None)

        # Task renamed to Job
        assert result.new_ir.analytics[0].path == "/analytics/job/score/sum"
        # Tasks untouched
        assert result.new_ir.analytics[1].path == "/analytics/tasks/score/avg"


class TestParseOperationFallback:
    """Regression: parse_operation fallback referenced 'op' instead of 'endpoint'."""

    def test_unknown_expression_does_not_crash(self):
        """parse_operation must not NameError on unknown expression patterns."""
        from staminabench.benchmarks.restful_server_generation.schema_gen.ir.operation_test import (
            parse_operation,
        )

        endpoint = AnalyticsEndpoint(
            path="/analytics/test/weird",
            method="GET",
            scope=ScopeAll(entity="Test"),
            params=[],
            returns="int",
            expr_src="weird_unknown_expression",
        )
        result = parse_operation(endpoint)
        assert result.op_type == "unknown"
        assert result.return_type == "int"
        assert result.entity_name == "Test"

    def test_known_expressions_still_parse(self):
        """Standard expressions (count, sum, avg, min, max) still parse correctly."""
        from staminabench.benchmarks.restful_server_generation.schema_gen.ir.operation_test import (
            parse_operation,
        )

        count_ep = AnalyticsEndpoint(
            path="/analytics/task/count", method="GET",
            scope=ScopeAll(entity="Task"), params=[], returns="int",
            expr_src="count($)",
        )
        assert parse_operation(count_ep).op_type == "count"

        sum_ep = AnalyticsEndpoint(
            path="/analytics/task/score/sum", method="GET",
            scope=ScopeAll(entity="Task"), params=[], returns="int",
            expr_src="sum(map($, .score))",
        )
        info = parse_operation(sum_ep)
        assert info.op_type == "sum"
        assert info.field_name == "score"


class TestGroundTruthEmptyCollections:
    """Ground truth code generator must return None (not 0) for empty collections."""

    def _generate_app_code(self, expr_src, returns="float"):
        from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.generators import (
            generate_app,
        )

        ir = IR(
            schema_version="1.0",
            name="test",
            enums={},
            entities={
                "Task": EntityDef(
                    name="Task",
                    fields={
                        "id": FieldDef(name="id", type="string", primary=True),
                        "score": FieldDef(name="score", type="int", minimum=0, maximum=100),
                    },
                )
            },
            analytics=[
                AnalyticsEndpoint(
                    path="/analytics/task/score/op",
                    method="GET",
                    scope=ScopeAll(entity="Task"),
                    params=[],
                    returns=returns,
                    expr_src=expr_src,
                ),
            ],
        )
        return generate_app(ir)

    def test_avg_returns_none_for_empty(self):
        code = self._generate_app_code("avg(map($, .score))")
        # Empty list of items short-circuits to {"result": None}; empty list
        # of non-null values also returns None via the ternary.
        assert '"result": None' in code
        assert "sum(values) / len(values) if values else None" in code

    def test_max_returns_none_for_empty(self):
        code = self._generate_app_code("max(map($, .score))")
        assert "float(max(values)) if values else None" in code

    def test_min_returns_none_for_empty(self):
        code = self._generate_app_code("min(map($, .score))")
        assert "float(min(values)) if values else None" in code

    def test_no_hasattr_in_generated_code(self):
        """Generated analytics code should use direct attribute access, not hasattr."""
        code = self._generate_app_code("sum(map($, .score))")
        # Find the analytics handler section
        handler_start = code.index("def analytics_task_score_op")
        handler_code = code[handler_start:handler_start + 300]
        assert "hasattr" not in handler_code
        assert "getattr" not in handler_code
