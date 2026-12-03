"""Main schema generation using IR"""

import numpy as np
from typing import Union, Optional
from ..ir.model import IR, AnalyticsEndpoint, ScopeAll, EnumType
from ..ir.action_model import ActionDef, Comparison, FieldRef, Literal, CompOp
from .sampling import sample_entity_names
from .entity_gen import create_entity_ir
from ..rng_utils import ensure_rng


# Action name pool
_ACTION_NAMES = [
    "activate", "deactivate", "approve", "reject", "archive",
    "submit", "cancel", "promote", "demote", "suspend",
    "resume", "finalize", "close", "reopen",
]


def generate_schema_ir(
    num_entities: int,
    num_operations: int,
    num_links: int,
    name: str = None,
    rng: Optional[Union[int, np.random.Generator]] = None
) -> IR:
    """Generate a complete schema as IR

    Args:
        num_entities: Number of entities to generate
        num_operations: Number of analytics operations to generate
        num_links: Number of relationships (currently unused, controlled by entity gen)
        name: Schema name (auto-generated if not provided)
        rng: Random number generator (numpy Generator) or seed (int)
    """
    rng = ensure_rng(rng)

    if name is None:
        name = f"generated-api-{num_entities}e-{num_operations}o-{num_links}l"

    # Generate entities — enums are collected as a side effect
    enums = {}
    entity_names = sample_entity_names(num_entities, rng=rng)
    entities = {}

    for i, entity_name in enumerate(entity_names):
        existing = entity_names[:i] if i > 0 else []
        entity_def = create_entity_ir(entity_name, existing, rng=rng, enums_out=enums)
        entities[entity_name] = entity_def

    # Generate analytics endpoints
    analytics = _generate_analytics(entities, entity_names, num_operations, rng)

    # Generate actions for entities that have enum fields
    actions = _generate_actions(entities, enums, rng)

    return IR(
        schema_version="0.1",
        name=name,
        enums=enums,
        entities=entities,
        analytics=analytics,
        actions=actions,
    )


def _generate_analytics(entities, entity_names, num_operations, rng):
    """Generate analytics endpoints."""
    analytics = []
    if num_operations <= 0 or not entities:
        return analytics

    op_types = ["count", "sum", "avg", "max", "min"]
    field_types = ["int", "float"]
    seen_paths = set()

    for _ in range(num_operations):
        entity_name = str(rng.choice(entity_names))
        entity = entities[entity_name]
        op_type = str(rng.choice(op_types))

        numeric_fields = [
            name
            for name, field_def in entity.fields.items()
            if isinstance(field_def.type, str) and field_def.type in field_types
        ]

        entity_lower = entity_name.lower()

        if op_type in ["sum", "avg", "max", "min"] and numeric_fields:
            field_name = str(rng.choice(numeric_fields))
            path = f"/analytics/{entity_lower}/{field_name}/{op_type}"
            expr = f"{op_type}(map($, .{field_name}))"
            returns = (
                "float" if op_type == "avg" else entity.fields[field_name].type
            )
        else:
            path = f"/analytics/{entity_lower}/count"
            expr = "count($)"
            returns = "int"

        if path in seen_paths:
            continue
        seen_paths.add(path)

        endpoint = AnalyticsEndpoint(
            path=path,
            method="GET",
            scope=ScopeAll(entity=entity_name),
            params=[],
            returns=returns,
            expr_src=expr,
        )
        analytics.append(endpoint)

    return analytics


def _generate_actions(entities, enums, rng):
    """Generate actions for entities that have enum fields.

    For each entity with an enum field, generate 1-3 actions that transition
    between enum values.
    """
    actions = {}

    for entity_name, entity in entities.items():
        # Find enum fields on this entity
        enum_fields = []
        for field_name, field_def in entity.fields.items():
            if isinstance(field_def.type, str) and field_def.type in enums:
                enum_fields.append((field_name, field_def.type))

        if not enum_fields:
            continue

        # Pick one enum field to build actions on (keep it simple)
        status_field, enum_name = enum_fields[rng.integers(len(enum_fields))]
        values = enums[enum_name].values

        if len(values) < 2:
            continue

        # Generate 1-3 actions
        num_actions = min(int(rng.integers(1, 4)), len(values) - 1)
        available_names = list(_ACTION_NAMES)
        rng.shuffle(available_names)

        for i in range(num_actions):
            if not available_names:
                break

            action_name = available_names.pop()

            # Pick from_values and target_value
            n_from = int(rng.integers(1, min(3, len(values)) + 1))
            from_indices = rng.choice(len(values), size=n_from, replace=False)
            from_values = tuple(str(values[j]) for j in sorted(from_indices))

            remaining = [v for v in values if v not in from_values]
            if not remaining:
                continue
            target_value = str(rng.choice(remaining))

            # Maybe add a guard condition (30% chance)
            conditions = ()
            if rng.random() < 0.3:
                cond = _random_condition(entity, rng)
                if cond is not None:
                    conditions = (cond,)

            key = f"{entity_name}.{action_name}"
            actions[key] = ActionDef(
                entity=entity_name,
                name=action_name,
                status_field=status_field,
                from_values=from_values,
                target_value=target_value,
                conditions=conditions,
            )

    return actions


def _random_condition(entity, rng):
    """Generate a random Comparison guard on a numeric field."""
    numeric_fields = [
        (name, f) for name, f in entity.fields.items()
        if isinstance(f.type, str) and f.type in ("int", "float") and not f.primary
    ]
    if not numeric_fields:
        return None

    field_name, field_def = numeric_fields[rng.integers(len(numeric_fields))]
    op = rng.choice([CompOp.GT, CompOp.GTE, CompOp.LT, CompOp.LTE])

    if field_def.minimum is not None and field_def.maximum is not None:
        threshold = rng.uniform(field_def.minimum, field_def.maximum)
    elif field_def.minimum is not None:
        threshold = field_def.minimum + int(rng.integers(1, 100))
    else:
        threshold = int(rng.integers(1, 100))

    if field_def.type == "int":
        threshold = int(threshold)
    else:
        threshold = round(float(threshold), 2)

    # A strict op at a range endpoint, such as LT at min, excludes every valid value.
    # The threshold moves one step inward so the seeder can satisfy it.
    lo, hi = field_def.minimum, field_def.maximum
    step = 1 if field_def.type == "int" else 0.01
    if op == CompOp.LT and lo is not None and threshold <= lo:
        threshold = lo + step
    elif op == CompOp.GT and hi is not None and threshold >= hi:
        threshold = hi - step
    elif op == CompOp.LTE and lo is not None and threshold < lo:
        threshold = lo
    elif op == CompOp.GTE and hi is not None and threshold > hi:
        threshold = hi
    if field_def.type == "float":
        threshold = round(float(threshold), 2)
    # A strict op can never hold on a single-point range.
    if lo is not None and hi is not None and lo == hi:
        op = CompOp.GTE if op in (CompOp.GT, CompOp.GTE) else CompOp.LTE
        threshold = lo

    return Comparison(
        left=FieldRef(path=["this", field_name]),
        op=op,
        right=Literal(value=threshold),
    )
