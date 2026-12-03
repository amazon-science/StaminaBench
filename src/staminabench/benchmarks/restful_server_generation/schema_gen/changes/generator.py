"""Change generator - samples random changes"""

import calendar
import numpy as np
from dataclasses import dataclass, field
from typing import List, Optional, Union, Dict
from .model import (
    DeleteEntity, AddEntity, AddField, RenameEntity, RenameField,
    ChangeValueConstraint, DeleteField, AddFunction, DeleteFunction, ChangeSpec,
    AddEnumField, AddEnumValue, AddAction, RemoveAction,
    AddConditionToAction, RemoveConditionFromAction,
    AddEffect, RemoveEffect, ModifyCondition,
)
from ..ir.model import (
    IR, EntityDef, FieldDef, AnalyticsEndpoint, RefType, ListType, EnumType,
    numeric_sampling_window,
)
from ..ir.action_model import (
    ActionDef, Comparison, FieldRef, Literal, CompOp,
    SetField, IncrementField, ArithExpr, Aggregate, AnyAll,
    CrossEntityEffect, ForEachEffect, clamp_increment_amount,
)
from ..schemagen.sampling import sample_new_entity_name, sample_new_field_name
from ..rng_utils import ensure_rng


def check_conflicts(new_change: ChangeSpec, existing_changes: List[ChangeSpec]) -> bool:
    """Check if a new change conflicts with existing changes

    Uses polymorphic conflicts() method on each change type.

    Returns:
        True if there is a conflict, False otherwise
    """
    for existing in existing_changes:
        # Check both directions: new conflicts with existing, or existing conflicts with new
        if new_change.conflicts(existing) or existing.conflicts(new_change):
            return True
    return False


# Default weights for change type sampling.
# Keys match the change type names used in sample_changes().
# Weights are relative (normalized to probabilities internally).
DEFAULT_CHANGE_WEIGHTS: Dict[str, float] = {
    "add_entity": 0.10,
    "delete_entity": 0.04,
    "add_field": 0.20,
    "add_ref_field": 0.05,
    "add_list_ref_field": 0.03,
    "delete_field": 0.05,
    "rename_entity": 0.10,
    "rename_field": 0.10,
    "add_operation": 0.15,
    "delete_operation": 0.05,
    "value_constraint_change": 0.10,
    # Action-related changes
    "add_enum_field": 0.08,
    "add_enum_value": 0.04,
    "add_action": 0.08,
    "remove_action": 0.03,
    "add_condition": 0.04,
    "modify_condition": 0.03,
    "remove_condition": 0.02,
    "add_effect": 0.06,
    "remove_effect": 0.02,
}


class ChangeGenerator:
    def __init__(
        self,
        rng: Optional[Union[int, np.random.Generator]] = None,
        change_weights: Optional[Dict[str, float]] = None,
    ):
        """Initialize change generator

        Args:
            rng: Random number generator (numpy Generator) or seed (int)
            change_weights: Optional dict overriding weights for change types.
                Keys are change type names (see DEFAULT_CHANGE_WEIGHTS).
                Missing keys use default weights. Extra keys are ignored.
        """
        if rng is None:
            rng = 42  # Default seed
        self.rng = ensure_rng(rng)

        # Merge user overrides with defaults
        weights = dict(DEFAULT_CHANGE_WEIGHTS)
        if change_weights:
            for k, v in change_weights.items():
                if k in weights:
                    weights[k] = v
        self.change_weights = weights

    def _build_distribution(self) -> tuple:
        """Build normalized probability distribution from weights.

        Returns (names, probs) tuple ready for rng.choice().
        """
        names = sorted(self.change_weights.keys())
        raw = np.array([self.change_weights[n] for n in names])
        probs = raw / raw.sum()
        return names, probs

    def sample_changes(self, ir: IR, n_changes: int) -> List[ChangeSpec]:
        """Sample N random changes from the IR, ensuring we return exactly n_changes

        Changes are generated incrementally - each change is applied to the IR before
        generating the next one, ensuring consistency (e.g., can't reference deleted entities).
        """
        changes = []
        current_ir = ir  # Track the evolving IR
        max_attempts = n_changes * 10  # Prevent infinite loops
        attempts = 0

        names, probs = self._build_distribution()

        while len(changes) < n_changes and attempts < max_attempts:
            attempts += 1
            change_type = str(self.rng.choice(names, p=probs))
            change = self._generate_change(change_type, current_ir, changes)

            # Only add valid changes that don't conflict with existing changes
            if change is not None and not check_conflicts(change, changes):
                # Apply the change to get the updated IR for the next iteration
                from .dependency import DepBuilder

                dep_builder = DepBuilder()
                dep_graph = dep_builder.build(current_ir)
                try:
                    apply_result = change.apply(current_ir, dep_graph)
                except ValueError:
                    # Change would create invalid state (e.g. contradictory conditions).
                    # Discard it and try another.
                    continue
                changes.append(change)
                current_ir = apply_result.new_ir

        return changes

    def _generate_change(self, change_type: str, ir: IR, existing: List[ChangeSpec]) -> Optional[ChangeSpec]:
        """Dispatch to the appropriate generator for a change type."""
        if change_type == "add_entity":
            return self._generate_add_entity(ir)

        elif change_type == "delete_entity" and len(ir.entities) > 1:
            entity_name = str(self.rng.choice(sorted(ir.entities.keys())))
            return DeleteEntity(entity_name=entity_name)

        elif change_type == "add_field" and ir.entities:
            entity_name = str(self.rng.choice(sorted(ir.entities.keys())))
            entity = ir.entities[entity_name]
            field = self._generate_random_field(entity)
            return AddField(entity_name=entity_name, field=field)

        elif change_type == "add_ref_field" and len(ir.entities) >= 2:
            return self._generate_add_ref_field(ir)

        elif change_type == "add_list_ref_field" and len(ir.entities) >= 2:
            return self._generate_add_list_ref_field(ir)

        elif change_type == "delete_field" and ir.entities:
            return self._generate_delete_field(ir)

        elif change_type == "rename_entity" and ir.entities:
            current_entity_names = sorted(ir.entities.keys())
            old_name = str(self.rng.choice(current_entity_names))
            new_name = sample_new_entity_name(old_name, current_entity_names, rng=self.rng)
            return RenameEntity(old_name=old_name, new_name=new_name)

        elif change_type == "rename_field" and ir.entities:
            return self._generate_rename_field(ir)

        elif change_type == "add_operation" and ir.entities:
            endpoint = self._generate_add_operation(ir)
            if endpoint:
                return AddFunction(endpoint=endpoint)

        elif change_type == "delete_operation" and ir.analytics:
            endpoint = self.rng.choice(ir.analytics)
            return DeleteFunction(endpoint_path=endpoint.path)

        elif change_type == "value_constraint_change":
            return self._generate_value_constraint_change(ir)

        elif change_type == "add_enum_field":
            return self._generate_add_enum_field(ir)

        elif change_type == "add_enum_value":
            return self._generate_add_enum_value(ir)

        elif change_type == "add_action":
            return self._generate_add_action(ir)

        elif change_type == "remove_action" and ir.actions:
            return self._generate_remove_action(ir)

        elif change_type == "add_condition" and ir.actions:
            return self._generate_add_condition(ir)

        elif change_type == "modify_condition" and ir.actions:
            return self._generate_modify_condition(ir)

        elif change_type == "remove_condition" and ir.actions:
            return self._generate_remove_condition(ir)

        elif change_type == "add_effect" and ir.actions:
            return self._generate_add_effect(ir)

        elif change_type == "remove_effect" and ir.actions:
            return self._generate_remove_effect(ir)

        return None

    def _generate_delete_field(self, ir: IR) -> Optional[DeleteField]:
        """Generate a delete field change."""
        entity_name = str(self.rng.choice(sorted(ir.entities.keys())))
        entity = ir.entities[entity_name]
        non_id_fields = [
            name
            for name, f in sorted(entity.fields.items())
            if name != "id" and not f.primary
        ]
        if len(non_id_fields) >= 2:
            field_name = str(self.rng.choice(non_id_fields))
            return DeleteField(entity_name=entity_name, field_name=field_name)
        return None

    def _generate_rename_field(self, ir: IR) -> Optional[RenameField]:
        """Generate a rename field change."""
        entity_name = str(self.rng.choice(sorted(ir.entities.keys())))
        entity = ir.entities[entity_name]
        non_id_fields = [
            name
            for name, f in sorted(entity.fields.items())
            if name != "id" and not f.primary
        ]
        if non_id_fields:
            old_field = str(self.rng.choice(non_id_fields))
            new_field = sample_new_field_name(old_field, non_id_fields, rng=self.rng)
            return RenameField(
                entity_name=entity_name,
                old_field=old_field,
                new_field=new_field,
            )
        return None

    def _generate_add_ref_field(self, ir: IR) -> Optional[AddField]:
        """Generate a reference field (single ref to another entity)."""
        from ..schemagen.sampling import sample_field_name

        entity_names = sorted(ir.entities.keys())
        # Pick the entity to add the field to
        owner_name = str(self.rng.choice(entity_names))
        owner = ir.entities[owner_name]

        # Pick a target entity (different from owner)
        targets = [n for n in entity_names if n != owner_name]
        if not targets:
            return None
        target_name = str(self.rng.choice(targets))

        # Check if owner already has a ref to this target (avoid duplicates)
        for f in owner.fields.values():
            if isinstance(f.type, RefType) and f.type.entity == target_name:
                return None

        # Generate field name based on target entity
        existing_fields = set(owner.fields.keys())
        field_name = target_name.lower()
        if field_name in existing_fields:
            field_name = sample_field_name("ref", existing_fields, rng=self.rng)

        return AddField(
            entity_name=owner_name,
            field=FieldDef(
                name=field_name,
                type=RefType(entity=target_name, nullable=True),
                required=False,
                nullable=True,
            ),
        )

    def _generate_add_list_ref_field(self, ir: IR) -> Optional[AddField]:
        """Generate a list reference field (list of refs to another entity)."""
        from ..schemagen.sampling import sample_field_name

        entity_names = sorted(ir.entities.keys())
        owner_name = str(self.rng.choice(entity_names))
        owner = ir.entities[owner_name]

        targets = [n for n in entity_names if n != owner_name]
        if not targets:
            return None
        target_name = str(self.rng.choice(targets))

        # Check if owner already has a list ref to this target
        for f in owner.fields.values():
            if (isinstance(f.type, ListType)
                and isinstance(f.type.of, RefType)
                and f.type.of.entity == target_name):
                return None

        existing_fields = set(owner.fields.keys())
        # Pluralize target name for list field
        field_name = target_name.lower() + "s"
        if field_name in existing_fields:
            field_name = sample_field_name("refs", existing_fields, rng=self.rng)

        return AddField(
            entity_name=owner_name,
            field=FieldDef(
                name=field_name,
                type=ListType(of=RefType(entity=target_name, nullable=False)),
                required=False,
            ),
        )

    def _generate_add_entity(self, ir: "IR") -> AddEntity:
        """Generate a random new entity that doesn't collide with existing entities"""
        from ..schemagen.sampling import sample_entity_names
        from ..schemagen.entity_gen import create_entity_ir

        # Get existing entity names to avoid collisions
        existing_entities = set(ir.entities.keys())

        # Sample a single entity name that doesn't exist
        new_names = sample_entity_names(1, existing_entities, rng=self.rng)
        name = new_names[0]

        # Use create_entity_ir for better field generation with relationships
        # Collect any new enums created alongside the entity
        new_enums = {}
        entity_def = create_entity_ir(name, sorted(ir.entities.keys()), rng=self.rng, enums_out=new_enums)

        return AddEntity(entity=entity_def, new_enums=new_enums)

    def _generate_random_field(self, entity: "EntityDef") -> FieldDef:
        """Generate a random field that doesn't collide with existing fields"""
        from ..schemagen.sampling import sample_field_name

        field_types = ["string", "int", "bool", "float", "datetime"]
        field_type = str(self.rng.choice(field_types))

        # Get existing field names to avoid collisions
        existing_fields = set(entity.fields.keys())

        # Sample a field name that doesn't exist
        name = sample_field_name(field_type, existing_fields, rng=self.rng)

        return FieldDef(
            name=name, type=field_type, required=bool(self.rng.choice([True, False]))
        )

    def _generate_add_operation(self, ir: "IR") -> Optional[AnalyticsEndpoint]:
        """Generate a random analytics endpoint using the same logic as schema generation"""
        from ..ir.model import AnalyticsEndpoint, ScopeAll

        if not ir.entities:
            return None

        # Try multiple times to generate a unique endpoint
        for _ in range(10):
            # Pick random entity and operation type (same as generate_schema_ir)
            # Sort entity names for deterministic selection
            entity_names = sorted(ir.entities.keys())
            entity_name = str(self.rng.choice(entity_names))
            entity = ir.entities[entity_name]

            op_types = ["count", "sum", "avg", "max", "min"]
            op_type = str(self.rng.choice(op_types))

            # Find numeric fields for aggregation operations
            # Sort fields for deterministic iteration
            numeric_fields = [
                name
                for name, field_def in sorted(entity.fields.items())
                if isinstance(field_def.type, str) and field_def.type in ("int", "float")
            ]
            # datetime fields are eligible for min/max only
            minmax_fields = numeric_fields + [
                name
                for name, field_def in sorted(entity.fields.items())
                if field_def.type == "datetime"
            ]

            # Generate path and expression (use entity name as-is)
            entity_lower = entity_name.lower()

            if op_type in ["sum", "avg"] and numeric_fields:
                field_name = str(self.rng.choice(numeric_fields))
                path = f"/analytics/{entity_lower}/{field_name}/{op_type}"
                expr = f"{op_type}(map($, .{field_name}))"
                returns = (
                    "float" if op_type == "avg" else entity.fields[field_name].type
                )
            elif op_type in ["max", "min"] and minmax_fields:
                field_name = str(self.rng.choice(minmax_fields))
                path = f"/analytics/{entity_lower}/{field_name}/{op_type}"
                expr = f"{op_type}(map($, .{field_name}))"
                returns = entity.fields[field_name].type
            else:
                # Default to count
                path = f"/analytics/{entity_lower}/count"
                expr = "count($)"
                returns = "int"

            # Check if endpoint with this path already exists
            if any(ep.path == path for ep in ir.analytics):
                continue  # Try again with different endpoint

            return AnalyticsEndpoint(
                path=path,
                method="GET",
                scope=ScopeAll(entity=entity_name),
                params=[],
                returns=returns,
                expr_src=expr,
            )

        # Failed to generate unique endpoint after 10 tries
        return None

    def _generate_value_constraint_change(self, ir: "IR") -> Optional[ChangeValueConstraint]:
        """Generate a constraint modification change"""
        if not ir.entities:
            return None

        # Find all fields with constraints
        # Sort entities and fields for deterministic iteration order
        constrained_fields = []
        for entity_name, entity in sorted(ir.entities.items()):
            for field_name, field in sorted(entity.fields.items()):
                # Skip primary fields
                if field.primary:
                    continue

                # Check for numeric fields with constraints
                if field.type in ['int', 'float']:
                    if field.minimum is not None or field.maximum is not None:
                        constrained_fields.append((entity_name, field_name, field))
                # Check for string fields with constraints
                elif field.type == 'string':
                    if field.max_len is not None:
                        constrained_fields.append((entity_name, field_name, field))

        if not constrained_fields:
            return None  # No fields to modify

        # Pick a random field (integer index avoids numpy-str_ leaking from rng.choice
        # over a list of tuples)
        entity_name, field_name, field = constrained_fields[
            self.rng.integers(len(constrained_fields))
        ]

        # Choose strategy: tighten (40%), relax (40%), shift (20%)
        strategy = str(self.rng.choice(['tighten', 'relax', 'shift'], p=[0.4, 0.4, 0.2]))

        if field.type in ['int', 'float']:
            return self._generate_numeric_constraint_change(
                entity_name, field_name, field, strategy
            )
        elif field.type == 'string':
            return self._generate_string_constraint_change(
                entity_name, field_name, field, strategy
            )

        return None

    def _generate_numeric_constraint_change(
        self, entity_name: str, field_name: str, field: FieldDef, strategy: str
    ) -> ChangeValueConstraint:
        """Generate constraint changes for numeric fields"""
        old_min = field.minimum
        old_max = field.maximum
        new_min = None
        new_max = None

        if strategy == 'tighten':
            # Narrow the range
            if old_min is not None and old_max is not None:
                range_size = old_max - old_min
                if range_size > 10:  # Only tighten if there's room
                    new_min = old_min + range_size * 0.2
                    new_max = old_max - range_size * 0.2
                    # Round for int fields
                    if field.type == 'int':
                        new_min = int(new_min)
                        new_max = int(new_max)
                else:
                    # Small range, just relax instead
                    new_max = old_max + 50
            elif old_min is not None:
                new_min = old_min + 10
            elif old_max is not None:
                new_max = old_max - 10

        elif strategy == 'relax':
            # Widen the range
            if old_min is not None:
                new_min = max(0, old_min - 10) if old_min > 10 else 0
            if old_max is not None:
                new_max = old_max + 50

        elif strategy == 'shift':
            # Shift range up or down (cast rng.choice — numpy ints would leak into the IR)
            if old_min is not None and old_max is not None:
                shift = int(self.rng.choice([10, 20, -10, -20]))
                new_min = max(0, old_min + shift)
                new_max = old_max + shift
            elif old_min is not None:
                new_min = max(0, old_min + int(self.rng.choice([5, 10, 15])))
            elif old_max is not None:
                new_max = old_max + int(self.rng.choice([10, 20, 30]))

        return ChangeValueConstraint(
            entity_name=entity_name,
            field_name=field_name,
            new_minimum=new_min,
            new_maximum=new_max
        )

    def _generate_string_constraint_change(
        self, entity_name: str, field_name: str, field: FieldDef, strategy: str
    ) -> ChangeValueConstraint:
        """Generate constraint changes for string fields"""
        old_max_len = field.max_len
        new_max_len = None

        if strategy == 'tighten':
            # Reduce max length (but keep reasonable minimum)
            if old_max_len and old_max_len > 20:
                new_max_len = max(20, old_max_len // 2)
            else:
                # Too small to tighten, relax instead
                new_max_len = (old_max_len or 50) * 2

        elif strategy == 'relax':
            # Increase max length
            new_max_len = (old_max_len or 50) * 2

        elif strategy == 'shift':
            # Small adjustment (cast rng.choice — numpy ints would leak into the IR)
            adjustment = int(self.rng.choice([-20, -10, 10, 20]))
            new_max_len = max(10, (old_max_len or 50) + adjustment)

        return ChangeValueConstraint(
            entity_name=entity_name,
            field_name=field_name,
            new_max_len=new_max_len
        )

    # --- Action-related change generators ---

    _ENUM_NAMES = [
        "Status", "Priority", "Category", "Phase", "Level", "Mode", "Stage", "Tier",
    ]

    _ENUM_VALUES = {
        "Status": ["active", "inactive", "pending", "archived"],
        "Priority": ["low", "medium", "high", "critical"],
        "Category": ["general", "urgent", "routine"],
        "Phase": ["planning", "execution", "review", "complete"],
        "Level": ["basic", "standard", "premium"],
        "Mode": ["manual", "automatic", "hybrid"],
        "Stage": ["initial", "intermediate", "final"],
        "Tier": ["free", "pro", "enterprise"],
    }

    _ACTION_NAMES = [
        "activate", "deactivate", "approve", "reject", "archive",
        "escalate", "close", "reopen", "promote", "demote",
        "suspend", "resume", "finalize", "reset_state",
    ]

    def _generate_add_enum_field(self, ir: IR) -> Optional[AddEnumField]:
        if not ir.entities:
            return None

        entity_name = str(self.rng.choice(sorted(ir.entities.keys())))
        entity = ir.entities[entity_name]

        # Pick an enum name that doesn't clash with existing field names
        for _ in range(10):
            enum_base = str(self.rng.choice(self._ENUM_NAMES))
            field_name = enum_base.lower()
            enum_name = f"{entity_name}{enum_base}"

            if field_name not in entity.fields:
                # If enum already exists in IR, use its actual values
                if enum_name in ir.enums:
                    values = list(ir.enums[enum_name].values)
                else:
                    values = self._ENUM_VALUES.get(enum_base, ["value_a", "value_b", "value_c"])
                default_value = values[0]

                return AddEnumField(
                    entity_name=entity_name,
                    field_name=field_name,
                    enum_name=enum_name,
                    default_value=default_value,
                    initial_values=tuple(values),
                )
        return None

    def _generate_add_enum_value(self, ir: IR) -> Optional[AddEnumValue]:
        if not ir.enums:
            return None

        enum_name = str(self.rng.choice(sorted(ir.enums.keys())))
        enum_def = ir.enums[enum_name]
        existing = set(enum_def.values)

        # Generate a new value name
        candidates = [
            f"new_{len(existing) + 1}",
            f"extra_{self.rng.integers(100)}",
            "special", "custom", "extended", "legacy",
        ]
        for candidate in candidates:
            if candidate not in existing:
                return AddEnumValue(enum_name=enum_name, new_value=candidate)
        return None

    def _generate_add_action(self, ir: IR) -> Optional[AddAction]:
        """Generate a new action on an entity that has an enum field."""
        # Find entities with enum fields
        candidates = []
        for entity_name, entity in sorted(ir.entities.items()):
            for field_name, field_def in sorted(entity.fields.items()):
                if isinstance(field_def.type, str) and field_def.type in ir.enums:
                    candidates.append((entity_name, field_name, field_def.type))

        if not candidates:
            return None

        entity_name, status_field, enum_name = candidates[self.rng.integers(len(candidates))]
        enum_values = ir.enums[enum_name].values

        if len(enum_values) < 2:
            return None

        # Pick from_values and target_value
        n_from = self.rng.integers(1, min(3, len(enum_values)) + 1)
        indices = self.rng.choice(len(enum_values), size=n_from, replace=False)
        from_values = tuple(enum_values[i] for i in sorted(indices))

        # Target must be different from all from_values
        remaining = [v for v in enum_values if v not in from_values]
        if not remaining:
            return None
        target_value = str(self.rng.choice(remaining))

        # Pick an action name that doesn't already exist
        existing_action_names = {
            a.name for key, a in ir.actions.items() if a.entity == entity_name
        }
        available_names = [n for n in self._ACTION_NAMES if n not in existing_action_names]
        if not available_names:
            return None
        action_name = str(self.rng.choice(available_names))

        # Optionally add a condition (30% chance)
        conditions = ()
        if self.rng.random() < 0.3:
            cond = self._generate_random_condition(ir, entity_name)
            if cond is not None:
                conditions = (cond,)

        action = ActionDef(
            entity=entity_name,
            name=action_name,
            status_field=status_field,
            from_values=from_values,
            target_value=target_value,
            conditions=conditions,
        )
        return AddAction(action=action)

    def _generate_remove_action(self, ir: IR) -> Optional[RemoveAction]:
        if not ir.actions:
            return None
        key = self.rng.choice(sorted(ir.actions.keys()))
        action = ir.actions[key]
        return RemoveAction(entity_name=action.entity, action_name=action.name)

    def _generate_add_condition(self, ir: IR) -> Optional[AddConditionToAction]:
        if not ir.actions:
            return None
        key = self.rng.choice(sorted(ir.actions.keys()))
        action = ir.actions[key]

        cond = self._generate_random_condition(ir, action.entity)
        if cond is None:
            return None

        return AddConditionToAction(
            entity_name=action.entity,
            action_name=action.name,
            condition=cond,
        )

    def _generate_remove_condition(self, ir: IR) -> Optional[RemoveConditionFromAction]:
        # Find actions with conditions
        actions_with_conds = [
            (key, a) for key, a in sorted(ir.actions.items()) if a.conditions
        ]
        if not actions_with_conds:
            return None

        key, action = actions_with_conds[self.rng.integers(len(actions_with_conds))]
        idx = int(self.rng.integers(len(action.conditions)))
        return RemoveConditionFromAction(
            entity_name=action.entity,
            action_name=action.name,
            condition_index=idx,
        )

    def _generate_modify_condition(self, ir: IR) -> Optional["ModifyCondition"]:
        """Replace an existing condition with a new one (different operator/threshold)."""
        actions_with_conds = [
            (key, a) for key, a in sorted(ir.actions.items()) if a.conditions
        ]
        if not actions_with_conds:
            return None

        key, action = actions_with_conds[self.rng.integers(len(actions_with_conds))]
        idx = int(self.rng.integers(len(action.conditions)))

        new_cond = self._generate_random_condition(ir, action.entity)
        if new_cond is None:
            return None

        return ModifyCondition(
            entity_name=action.entity,
            action_name=action.name,
            condition_index=idx,
            new_condition=new_cond,
        )

    def _generate_add_effect(self, ir: IR) -> Optional[AddEffect]:
        """Generate an effect for a random action.

        Can produce: SetField, IncrementField, ArithExpr, CrossEntityEffect, ForEachEffect.
        """
        if not ir.actions:
            return None

        key = self.rng.choice(sorted(ir.actions.keys()))
        action = ir.actions[key]
        entity = ir.entities.get(action.entity)
        if not entity:
            return None

        # Find fields suitable for effects (non-primary, non-enum, non-reference, non-list)
        # Also exclude the status_field (already transitioned by the action)
        # And exclude fields already targeted by existing effects
        existing_effect_fields = set()
        existing_cross_fields = set()
        for eff in action.effects:
            if isinstance(eff, (SetField, IncrementField)):
                existing_effect_fields.add(eff.field_name)
            elif isinstance(eff, CrossEntityEffect):
                existing_cross_fields.add(eff.ref_field)
            elif isinstance(eff, ForEachEffect):
                existing_cross_fields.add(eff.list_field)

        numeric_fields = []
        string_fields = []
        bool_fields = []
        datetime_fields = []
        ref_fields = []  # single refs (RefType)
        list_ref_fields = []  # list refs (ListType(of=RefType))
        for fname, fdef in sorted(entity.fields.items()):
            if fdef.primary or fname == action.status_field:
                continue
            if fname in existing_effect_fields:
                continue
            if isinstance(fdef.type, str):
                if fdef.type in ("int", "float"):
                    numeric_fields.append((fname, fdef))
                elif fdef.type == "string":
                    string_fields.append((fname, fdef))
                elif fdef.type == "bool":
                    bool_fields.append((fname, fdef))
                elif fdef.type == "datetime":
                    datetime_fields.append((fname, fdef))
            elif isinstance(fdef.type, RefType) and fname not in existing_cross_fields:
                ref_fields.append((fname, fdef))
            elif (isinstance(fdef.type, ListType) and isinstance(fdef.type.of, RefType)
                  and fname not in existing_cross_fields):
                list_ref_fields.append((fname, fdef))

        # Candidates: increment, set literal, set arith_expr, set string/bool/datetime,
        #             cross_entity, for_each
        candidates = []
        if numeric_fields:
            candidates.append(("increment", numeric_fields))
        if string_fields or bool_fields or datetime_fields:
            candidates.append(("set", string_fields + bool_fields + datetime_fields))
        if numeric_fields:
            candidates.append(("set_numeric", numeric_fields))
        if len(numeric_fields) >= 2:
            candidates.append(("arith_expr", numeric_fields))
        if ref_fields:
            candidates.append(("cross_entity", ref_fields))
        if list_ref_fields:
            candidates.append(("for_each", list_ref_fields))

        if not candidates:
            return None

        choice = candidates[self.rng.integers(len(candidates))]
        kind, fields = choice
        fname, fdef = fields[self.rng.integers(len(fields))]

        if kind == "increment":
            if fdef.type == "int":
                amount = int(self.rng.choice([1, 2, 5, 10, -1]))
            else:
                amount = float(self.rng.choice([0.5, 1.0, 2.0, -0.5]))
            amount = clamp_increment_amount(amount, fdef)
            if amount == 0:
                return None
            effect = IncrementField(field_name=fname, amount=amount)
        elif kind == "arith_expr":
            effect = self._generate_arith_expr_effect(fname, fdef, numeric_fields)
        elif kind == "set_numeric":
            val = self._sample_in_bounds_numeric(fdef, 0, 100)
            effect = SetField(field_name=fname, value=Literal(value=val))
        elif kind == "cross_entity":
            effect = self._generate_cross_entity_effect(ir, fname, fdef)
            if effect is None:
                return None
        elif kind == "for_each":
            effect = self._generate_for_each_effect(ir, fname, fdef)
            if effect is None:
                return None
        else:
            if fdef.type == "bool":
                val = bool(self.rng.choice([True, False]))
            elif fdef.type == "datetime":
                val = self._generate_random_datetime()
            else:
                val = str(self.rng.choice(["processed", "updated", "modified", "completed"]))
            effect = SetField(field_name=fname, value=Literal(value=val))

        return AddEffect(
            entity_name=action.entity,
            action_name=action.name,
            effect=effect,
        )

    def _generate_cross_entity_effect(self, ir: IR, ref_field: str, ref_field_def: FieldDef):
        """Generate a CrossEntityEffect on a single-ref field."""
        ref_entity_name = ref_field_def.type.entity
        ref_entity = ir.entities.get(ref_entity_name)
        if not ref_entity:
            return None

        inner_effect = self._generate_inner_effect(ref_entity)
        if inner_effect is None:
            return None

        return CrossEntityEffect(
            ref_field=ref_field,
            ref_entity=ref_entity_name,
            effect=inner_effect,
        )

    def _generate_for_each_effect(self, ir: IR, list_field: str, list_field_def: FieldDef):
        """Generate a ForEachEffect on a list-ref field."""
        ref_entity_name = list_field_def.type.of.entity
        ref_entity = ir.entities.get(ref_entity_name)
        if not ref_entity:
            return None

        inner_effect = self._generate_inner_effect(ref_entity)
        if inner_effect is None:
            return None

        return ForEachEffect(
            list_field=list_field,
            ref_entity=ref_entity_name,
            effect=inner_effect,
        )

    def _generate_inner_effect(self, ref_entity: EntityDef):
        """Generate a simple SetField or IncrementField on a referenced entity."""
        # Find suitable fields on the referenced entity
        numeric = []
        string = []
        bool_f = []
        datetime_f = []
        for fname, fdef in sorted(ref_entity.fields.items()):
            if fdef.primary:
                continue
            if isinstance(fdef.type, str):
                if fdef.type in ("int", "float"):
                    numeric.append((fname, fdef))
                elif fdef.type == "string":
                    string.append((fname, fdef))
                elif fdef.type == "bool":
                    bool_f.append((fname, fdef))
                elif fdef.type == "datetime":
                    datetime_f.append((fname, fdef))

        candidates = []
        if numeric:
            candidates.append(("increment", numeric))
            candidates.append(("set_numeric", numeric))
        if string or bool_f or datetime_f:
            candidates.append(("set", string + bool_f + datetime_f))

        if not candidates:
            return None

        choice = candidates[self.rng.integers(len(candidates))]
        kind, fields = choice
        fname, fdef = fields[self.rng.integers(len(fields))]

        if kind == "increment":
            if fdef.type == "int":
                amount = int(self.rng.choice([1, 2, 5, -1]))
            else:
                amount = float(self.rng.choice([0.5, 1.0, -0.5]))
            amount = clamp_increment_amount(amount, fdef)
            if amount == 0:
                return None
            return IncrementField(field_name=fname, amount=amount)
        elif kind == "set_numeric":
            val = self._sample_in_bounds_numeric(fdef, 0, 50)
            return SetField(field_name=fname, value=Literal(value=val))
        else:
            if fdef.type == "bool":
                val = bool(self.rng.choice([True, False]))
            elif fdef.type == "datetime":
                val = self._generate_random_datetime()
            else:
                val = str(self.rng.choice(["processed", "updated", "modified"]))
            return SetField(field_name=fname, value=Literal(value=val))

    def _generate_remove_effect(self, ir: IR) -> Optional[RemoveEffect]:
        """Remove an effect from an action that has effects."""
        actions_with_effects = [
            (key, a) for key, a in sorted(ir.actions.items()) if a.effects
        ]
        if not actions_with_effects:
            return None

        key, action = actions_with_effects[self.rng.integers(len(actions_with_effects))]
        idx = int(self.rng.integers(len(action.effects)))
        return RemoveEffect(
            entity_name=action.entity,
            action_name=action.name,
            effect=action.effects[idx],
        )

    def _sample_in_bounds_numeric(self, fdef, lo_default, hi_default):
        """Sample a numeric SetField value that respects the field's min/max bounds.

        SetField literals are clamped at generation so a same-entity effect can never
        push the field past its constraints (which would make the action 409 at runtime
        and break happy-path tests).
        """
        lo, hi = numeric_sampling_window(fdef, lo_default, hi_default)
        if fdef.type == "int":
            return int(self.rng.integers(int(lo), int(hi) + 1))
        value = round(float(self.rng.uniform(float(lo), float(hi))), 2)
        # Rounding to 2 decimals can push the value just past a bound.
        return min(max(value, float(lo)), float(hi))

    def _generate_arith_expr_effect(self, target_fname, target_fdef, numeric_fields):
        """Generate a SetField with an ArithExpr value combining numeric fields."""
        # Pick 1-2 source fields (can include the target field itself)
        source_fields = [f for f in numeric_fields if f[0] != target_fname]
        if not source_fields:
            source_fields = numeric_fields  # fallback: use all including target

        n_sources = min(int(self.rng.integers(1, 3)), len(source_fields))
        chosen_indices = self.rng.choice(len(source_fields), size=n_sources, replace=False)
        sources = [source_fields[i] for i in chosen_indices]

        # Build expression from templates
        ops = ["+", "-", "*"]
        if len(sources) == 1:
            src_name = sources[0][0]
            # Single source: this.field * constant or this.field + constant
            op = str(self.rng.choice(ops))
            if op == "*":
                const = int(self.rng.integers(2, 6))
                expr_str = f"this.{src_name} * {const}"
            else:
                const = int(self.rng.integers(1, 20))
                expr_str = f"this.{src_name} {op} {const}"
        else:
            # Two sources: this.a + this.b or this.a * this.b
            a_name = sources[0][0]
            b_name = sources[1][0]
            op = str(self.rng.choice(["+", "-", "*"]))
            # Optionally add a constant
            if self.rng.random() < 0.3:
                const = int(self.rng.integers(1, 10))
                expr_str = f"this.{a_name} {op} this.{b_name} + {const}"
            else:
                expr_str = f"this.{a_name} {op} this.{b_name}"

        return SetField(field_name=target_fname, value=ArithExpr(src=expr_str))

    def _generate_random_datetime(self) -> str:
        """Generate a random valid datetime string in YYYY-MM-DD hh:mm:ss format."""
        year = int(self.rng.integers(2020, 2026))
        month = int(self.rng.integers(1, 13))
        max_day = calendar.monthrange(year, month)[1]
        day = int(self.rng.integers(1, max_day + 1))
        hour = int(self.rng.integers(0, 24))
        minute = int(self.rng.integers(0, 60))
        second = int(self.rng.integers(0, 60))
        return f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"

    def _generate_random_condition(self, ir: IR, entity_name: str):
        """Generate a random condition on the entity.

        With 70% chance: simple numeric Comparison.
        With 20% chance: aggregate condition (count/sum on a list ref field).
        With 10% chance: anyall condition (any/all on a list ref field).
        """
        entity = ir.entities.get(entity_name)
        if not entity:
            return None

        # Gather candidates — numeric and datetime fields support comparison conditions
        numeric_fields = [
            (name, f) for name, f in sorted(entity.fields.items())
            if isinstance(f.type, str) and f.type in ("int", "float") and not f.primary
        ]
        datetime_fields = [
            (name, f) for name, f in sorted(entity.fields.items())
            if f.type == "datetime" and not f.primary
        ]
        list_ref_fields = [
            (name, f) for name, f in sorted(entity.fields.items())
            if isinstance(f.type, ListType) and isinstance(f.type.of, RefType)
        ]

        # Decide which type
        roll = float(self.rng.random())
        if roll < 0.2 and list_ref_fields:
            return self._generate_aggregate_condition(ir, entity_name, list_ref_fields)
        elif roll < 0.3 and list_ref_fields:
            return self._generate_anyall_condition(ir, entity_name, list_ref_fields)

        # Default: simple comparison (numeric or datetime)
        comparable_fields = numeric_fields + datetime_fields
        if not comparable_fields:
            # Fallback to aggregate if possible
            if list_ref_fields:
                return self._generate_aggregate_condition(ir, entity_name, list_ref_fields)
            return None

        field_name, field_def = comparable_fields[self.rng.integers(len(comparable_fields))]
        op = self.rng.choice([CompOp.GT, CompOp.GTE, CompOp.LT, CompOp.LTE])

        # Pick a reasonable threshold
        if field_def.type == "datetime":
            threshold = self._generate_random_datetime()
            if field_def.minimum is not None and threshold < field_def.minimum:
                threshold = field_def.minimum
            if field_def.maximum is not None and threshold > field_def.maximum:
                threshold = field_def.maximum
        elif field_def.minimum is not None and field_def.maximum is not None:
            threshold = self.rng.uniform(field_def.minimum, field_def.maximum)
        elif field_def.minimum is not None:
            threshold = field_def.minimum + self.rng.integers(1, 100)
        else:
            threshold = self.rng.integers(1, 100)

        if field_def.type == "int":
            threshold = int(threshold)
        elif field_def.type == "float":
            threshold = round(float(threshold), 2)

        # A strict op at a range endpoint, such as `field < 0` with min=0, excludes every
        # valid value. The threshold moves one step inward so the seeder can satisfy it.
        if field_def.type in ("int", "float"):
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

    def _generate_aggregate_condition(self, ir, entity_name, list_ref_fields):
        """Generate count(this.field) > N or sum(this.field.value_field) > N."""
        field_name, field_def = list_ref_fields[self.rng.integers(len(list_ref_fields))]
        ref_entity_name = field_def.type.of.entity
        ref_entity = ir.entities.get(ref_entity_name)
        if not ref_entity:
            return None

        # Choose count or sum
        func = str(self.rng.choice(["count", "sum"]))

        if func == "count":
            threshold = int(self.rng.integers(1, 4))  # count > 0, > 1, > 2, > 3
            op = self.rng.choice([CompOp.GT, CompOp.GTE])
            return Comparison(
                left=Aggregate(func="count", list_field=field_name, ref_entity=ref_entity_name),
                op=op,
                right=Literal(value=threshold),
            )
        else:  # sum
            # Find numeric fields on the referenced entity
            ref_numeric = [
                (n, f) for n, f in sorted(ref_entity.fields.items())
                if isinstance(f.type, str) and f.type in ("int", "float") and not f.primary
            ]
            if not ref_numeric:
                # Fall back to count
                return Comparison(
                    left=Aggregate(func="count", list_field=field_name, ref_entity=ref_entity_name),
                    op=CompOp.GT,
                    right=Literal(value=0),
                )
            vf_name, vf_def = ref_numeric[self.rng.integers(len(ref_numeric))]
            # Reasonable threshold
            if vf_def.minimum is not None and vf_def.maximum is not None:
                threshold = round(float(self.rng.uniform(vf_def.minimum, vf_def.maximum)), 2)
            else:
                threshold = round(float(self.rng.integers(10, 100)), 2)
            op = self.rng.choice([CompOp.GT, CompOp.GTE])
            return Comparison(
                left=Aggregate(func="sum", list_field=field_name, ref_entity=ref_entity_name, value_field=vf_name),
                op=op,
                right=Literal(value=threshold),
            )

    def _generate_anyall_condition(self, ir, entity_name, list_ref_fields):
        """Generate any/all(this.field, item.sub_field op value)."""
        field_name, field_def = list_ref_fields[self.rng.integers(len(list_ref_fields))]
        ref_entity_name = field_def.type.of.entity
        ref_entity = ir.entities.get(ref_entity_name)
        if not ref_entity:
            return None

        # Generate a sub-condition on the referenced entity's fields
        sub_cond = self._generate_simple_comparison(ref_entity)
        if sub_cond is None:
            return None

        quantifier = str(self.rng.choice(["any", "all"]))
        return AnyAll(
            quantifier=quantifier,
            list_field=field_name,
            ref_entity=ref_entity_name,
            sub_condition=sub_cond,
        )

    def _generate_simple_comparison(self, entity: EntityDef):
        """Generate a simple Comparison on a numeric field."""
        numeric_fields = [
            (name, f) for name, f in sorted(entity.fields.items())
            if isinstance(f.type, str) and f.type in ("int", "float") and not f.primary
        ]
        if not numeric_fields:
            return None

        field_name, field_def = numeric_fields[self.rng.integers(len(numeric_fields))]
        op = self.rng.choice([CompOp.GT, CompOp.GTE, CompOp.LT, CompOp.LTE])

        if field_def.minimum is not None and field_def.maximum is not None:
            threshold = self.rng.uniform(field_def.minimum, field_def.maximum)
        elif field_def.minimum is not None:
            threshold = field_def.minimum + self.rng.integers(1, 100)
        else:
            threshold = self.rng.integers(1, 100)

        if field_def.type == "int":
            threshold = int(threshold)
        else:
            threshold = round(float(threshold), 2)

        return Comparison(
            left=FieldRef(path=["this", field_name]),
            op=op,
            right=Literal(value=threshold),
        )
