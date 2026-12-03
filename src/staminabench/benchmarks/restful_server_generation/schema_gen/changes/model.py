"""Change specification and dependency model"""

from dataclasses import dataclass, field, replace
from typing import Dict, List, Tuple, Optional, Literal, Sequence, Union
from abc import ABC, abstractmethod
from ..ir.model import IR, EntityDef, FieldDef, AnalyticsEndpoint, TypeRef, RefType, ListType, ScopeAll, ScopeEntity, EnumType

# Forward declaration for TestSpec
if False:
    from ..ir.test_model import TestSpec


def _action_field_types(ir: IR, entity_name: str) -> Dict[str, str]:
    """Map "this.<field>" -> IR type string for an entity's scalar fields.

    Passed to conditions_satisfiable so it can reason about integer-window
    emptiness (e.g. an int field guarded by n > 5 AND n < 6 has no satisfying
    value). Only string type names are included (RefType/ListType are skipped —
    comparison guards never target them).
    """
    entity = ir.entities.get(entity_name)
    if entity is None:
        return {}
    return {
        f"this.{name}": f.type
        for name, f in entity.fields.items()
        if isinstance(f.type, str)
    }


def _net_increment_per_field(action) -> Dict[str, "Union[int, float]"]:
    """Sum the IncrementField amounts an action applies to each same-entity field."""
    from ..ir.action_model import IncrementField

    net: Dict[str, "Union[int, float]"] = {}
    for eff in action.effects:
        if isinstance(eff, IncrementField):
            net[eff.field_name] = net.get(eff.field_name, 0) + eff.amount
    return net


def _tighten_bounds_for_increment(fmin, fmax, amount, is_float=False):
    """Shrink (min, max) to the seed range that leaves room for an increment of `amount`.

    Float fields get an extra 0.01 margin against float drift, matching
    `_increment_headroom_value` in test_model.py.
    """
    margin = 0.01 if is_float else 0
    if amount and amount > 0 and fmax is not None:
        fmax = fmax - amount - margin
    elif amount and amount < 0 and fmin is not None:
        fmin = fmin - amount + margin
    return fmin, fmax


def _action_field_constraints(ir: IR, entity_name: str, action=None) -> Dict[str, tuple]:
    """Map "this.<field>" -> (minimum, maximum) for an entity's numeric fields.

    When `action` is given, the bounds of each field it increments are tightened by the
    net increment.
    """
    entity = ir.entities.get(entity_name)
    if entity is None:
        return {}
    net = _net_increment_per_field(action) if action is not None else {}
    out = {}
    for name, f in entity.fields.items():
        if isinstance(f.type, str) and f.type in ("int", "float"):
            fmin, fmax = _tighten_bounds_for_increment(
                f.minimum, f.maximum, net.get(name), is_float=(f.type == "float")
            )
            if fmin is not None or fmax is not None:
                out[f"this.{name}"] = (fmin, fmax)
    return out


def _action_anyall_field_constraints(ir: IR, entity_name: str) -> Dict[tuple, tuple]:
    """Map (list_field, "this.<sub_field>") -> (min, max) for entities referenced by list fields.

    The key format matches the AnyAll sub-bounds in conditions_satisfiable.
    """
    entity = ir.entities.get(entity_name)
    if entity is None:
        return {}
    out = {}
    for lf_name, lf in entity.fields.items():
        if not (isinstance(lf.type, ListType) and isinstance(lf.type.of, RefType)):
            continue
        ref_entity = ir.entities.get(lf.type.of.entity)
        if ref_entity is None:
            continue
        for sub_name, sub_f in ref_entity.fields.items():
            if isinstance(sub_f.type, str) and sub_f.type in ("int", "float"):
                if sub_f.minimum is not None or sub_f.maximum is not None:
                    out[(lf_name, f"this.{sub_name}")] = (sub_f.minimum, sub_f.maximum)
    return out


def extract_field_from_expression(expr: str) -> Optional[str]:
    """Extract field name from operation expression

    Examples:
        max(map($, .score_renamed)) → score_renamed
        sum(map($, .field_name)) → field_name
        count($) → None
    """
    import re

    match = re.search(r"\.\s*(\w+)", expr)
    if match:
        return match.group(1)
    return None


def pluralize(entity_name: str) -> str:
    """Identity function for entity names in paths (no pluralization)

    Examples:
        Task → task
        User → user
        Repository → repository
    """
    return entity_name.lower()


@dataclass(frozen=True)
class ApplyResult:
    """Result of applying a change spec"""

    new_ir: IR


# -----------------------
# 1.1 Change Specification
# -----------------------
def format_field_type(field_type) -> str:
    """Format a field type in human-readable form"""
    if isinstance(field_type, str):
        return field_type

    if isinstance(field_type, RefType):
        if field_type.nullable:
            return f"reference to {field_type.entity}, nullable"
        else:
            return f"reference to {field_type.entity}, non-nullable"

    if isinstance(field_type, ListType):
        inner_type = format_field_type(field_type.of)
        return f"list of {inner_type}"

    return str(field_type)


def format_field_description(field_def: FieldDef) -> str:
    """Format a field definition with type and constraints in human-readable form"""
    # Get base type description
    base_type = format_field_type(field_def.type)

    # Add constraints for numeric and datetime types
    constraints = []
    if field_def.type in ["int", "float", "datetime"]:
        minimum = field_def.minimum
        maximum = field_def.maximum
        if minimum is not None and maximum is not None:
            constraints.append(f"between {minimum} and {maximum} inclusive")
        elif minimum is not None:
            constraints.append(f"minimum {minimum} inclusive")
        elif maximum is not None:
            constraints.append(f"maximum {maximum} inclusive")

    # Add constraints for string types
    if field_def.type == "string":
        if field_def.max_len:
            constraints.append(f"max length {field_def.max_len} inclusive")
        if field_def.min_len:
            constraints.append(f"min length {field_def.min_len} inclusive")

    # Combine type with constraints
    if constraints:
        result = f"{base_type} ({', '.join(constraints)})"
    else:
        result = base_type

    # Add required/nullable modifiers
    modifiers = []
    if field_def.required:
        modifiers.append("required")
    else:
        modifiers.append("optional")

    # Add nullable/non-nullable modifier for non-reference types (references already mention it in type)
    is_reference = isinstance(field_def.type, (RefType, ListType))
    if not is_reference:
        if field_def.nullable:
            modifiers.append("nullable")
        else:
            modifiers.append("non-nullable")

    if modifiers:
        result = f"{', '.join(modifiers)} {result}"

    if field_def.default is not None:
        result += f', default "{field_def.default}"'

    return result


@dataclass(frozen=True)
class ChangeSpec(ABC):
    """Base class for all change specifications"""

    @abstractmethod
    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        """Plan this change and return affected artifacts"""
        pass

    @abstractmethod
    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        """Apply this change to the IR and return test specs"""
        pass

    @abstractmethod
    def natural_language_desc(self, ir: IR = None) -> str:
        """Return a natural language description of this change.

        Args:
            ir: The current IR *before* this change is applied. Optional;
                when provided, removal changes can describe what they remove.
        """
        pass

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Check if this change conflicts with another change

        Returns:
            True if this change conflicts with the other change
        """
        # Default implementation: no conflicts
        return False


@dataclass(frozen=True)
class AddEntity(ChangeSpec):
    entity: EntityDef
    new_enums: Dict[str, "EnumType"] = field(default_factory=dict)

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if adding same entity, or if entity was deleted, or renamed to this name"""
        if isinstance(other, AddEntity):
            return self.entity.name == other.entity.name
        if isinstance(other, DeleteEntity):
            return self.entity.name == other.entity_name
        if isinstance(other, RenameEntity):
            return self.entity.name == other.new_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        field_descs = []
        for field_name, field_def in self.entity.fields.items():
            if field_def.primary:
                continue  # Skip id field
            field_desc = format_field_description(field_def)
            # If the field type is an enum, append allowed values
            if isinstance(field_def.type, str) and field_def.type in self.new_enums:
                enum_vals = ", ".join(self.new_enums[field_def.type].values)
                field_desc += f" (allowed values: {enum_vals})"
            field_descs.append(f"{field_name} ({field_desc})")

        if field_descs:
            fields_str = ", ".join(field_descs)
            return f'Add new entity "{self.entity.name}" with fields: {fields_str}'
        else:
            return f'Add new entity "{self.entity.name}" with only an id field'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(self.entity.name,),
            affected_fields=(),
            affected_ops=(),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Adding entity {self.entity.name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        # Enum names are entity-prefixed. Lesson and LessonFeedback can both derive
        # LessonFeedbackStatus. Overwriting it would break the existing entity's fields.
        collisions = sorted(set(self.new_enums) & set(ir.enums))
        if collisions:
            raise ValueError(
                f"AddEntity '{self.entity.name}' brings enum(s) {collisions} that already "
                f"exist and belong to other entities"
            )

        new_entities = dict(ir.entities)
        new_entities[self.entity.name] = self.entity

        new_enums = dict(ir.enums)
        new_enums.update(self.new_enums)

        new_ir = replace(ir, entities=new_entities, enums=new_enums)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class DeleteEntity(ChangeSpec):
    entity_name: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if deleting same entity, adding same entity, or renaming this entity"""
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        if isinstance(other, AddEntity):
            return self.entity_name == other.entity.name
        if isinstance(other, RenameEntity):
            return self.entity_name == other.old_name
        # Also conflicts with field operations on this entity
        if isinstance(other, (AddField, DeleteField, RenameField)):
            return self.entity_name == other.entity_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Delete entity "{self.entity_name}" and all its endpoints, analytics operations, actions, and reference fields in other entities'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        root = ArtifactId("entity", self.entity_name)
        deletions = dep_graph.topological_delete_order([root])

        affected_entities = []
        affected_fields = []
        affected_ops = []
        affected_exposures = []

        for artifact in deletions:
            if artifact.kind == "entity":
                affected_entities.append(artifact.name)
            elif artifact.kind == "field":
                entity, field = artifact.name.split(".", 1)
                affected_fields.append((entity, field))
            elif artifact.kind == "op":
                affected_ops.append(artifact.name)
            elif artifact.kind == "exposure":
                affected_exposures.append(artifact.name)

        return AffectedArtifacts(
            spec=self,
            affected_entities=tuple(affected_entities),
            affected_fields=tuple(affected_fields),
            affected_ops=tuple(affected_ops),
            affected_exposures=tuple(affected_exposures),
            meta=PlanMeta(
                seed=seed,
                notes=(f"Deleting entity {self.entity_name} and all dependents",),
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_entities = dict(ir.entities)
        new_analytics = list(ir.analytics)

        # Remove entity
        if self.entity_name in new_entities:
            del new_entities[self.entity_name]

        # Find and remove referencing fields in other entities
        fields_removed = []
        for entity_name, entity in list(new_entities.items()):
            fields_to_remove = []
            for field_name, field_def in entity.fields.items():
                # Check if field references the deleted entity
                if (
                    isinstance(field_def.type, RefType)
                    and field_def.type.entity == self.entity_name
                ):
                    fields_to_remove.append(field_name)
                elif (
                    isinstance(field_def.type, ListType)
                    and isinstance(field_def.type.of, RefType)
                    and field_def.type.of.entity == self.entity_name
                ):
                    fields_to_remove.append(field_name)

            # Remove the referencing fields
            if fields_to_remove:
                new_fields = dict(entity.fields)
                for field_name in fields_to_remove:
                    del new_fields[field_name]
                    fields_removed.append((entity_name, field_name))
                new_entities[entity_name] = replace(entity, fields=new_fields)

        # Remove analytics endpoints that reference this entity
        new_analytics = [
            endpoint
            for endpoint in new_analytics
            if not (
                isinstance(endpoint.scope, (ScopeAll, ScopeEntity))
                and endpoint.scope.entity == self.entity_name
            )
        ]

        # Remove actions that belong to this entity. For remaining actions, remove
        # cross-entity effects AND aggregate/anyall conditions that target the deleted
        # entity (a stranded condition would crash test-gen — "Aggregate references
        # unknown entity" — and emit codegen referencing the now-missing repo).
        from ..ir.action_model import CrossEntityEffect, ForEachEffect
        new_actions = {}
        for key, action in ir.actions.items():
            if action.entity == self.entity_name:
                continue
            if action.effects:
                filtered_effects = tuple(
                    e for e in action.effects
                    if not (
                        isinstance(e, (CrossEntityEffect, ForEachEffect))
                        and e.ref_entity == self.entity_name
                    )
                )
                if filtered_effects != action.effects:
                    action = replace(action, effects=filtered_effects)
            if action.conditions:
                filtered_conditions = tuple(
                    c for c in action.conditions
                    if not _condition_refs_entity(c, self.entity_name)
                )
                if filtered_conditions != action.conditions:
                    action = replace(action, conditions=filtered_conditions)
            new_actions[key] = action

        # Find which enum types are still referenced by remaining entities
        referenced_enums = set()
        for entity in new_entities.values():
            for field_def in entity.fields.values():
                if isinstance(field_def.type, str) and field_def.type in ir.enums:
                    referenced_enums.add(field_def.type)

        # Remove orphaned enums
        new_enums = {k: v for k, v in ir.enums.items() if k in referenced_enums}

        new_ir = replace(ir, entities=new_entities, analytics=new_analytics,
                         actions=new_actions, enums=new_enums)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class AddField(ChangeSpec):
    entity_name: str
    field: FieldDef

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if adding same field, deleting same field, or entity was deleted"""
        if isinstance(other, AddField):
            return (
                self.entity_name == other.entity_name
                and self.field.name == other.field.name
            )
        if isinstance(other, DeleteField):
            return (
                self.entity_name == other.entity_name
                and self.field.name == other.field_name
            )
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        # Get base type description without required/nullable (AddField handles those separately)
        base_type = format_field_type(self.field.type)

        # Add constraints for numeric, datetime, and string types
        constraints = []
        if self.field.type in ["int", "float", "datetime"]:
            minimum = self.field.minimum
            maximum = self.field.maximum
            if minimum is not None and maximum is not None:
                constraints.append(f"between {minimum} and {maximum} inclusive")
            elif minimum is not None:
                constraints.append(f"minimum {minimum} inclusive")
            elif maximum is not None:
                constraints.append(f"maximum {maximum} inclusive")

        if self.field.type == "string":
            if self.field.max_len:
                constraints.append(f"max length {self.field.max_len} inclusive")
            if self.field.min_len:
                constraints.append(f"min length {self.field.min_len} inclusive")

        # If the field type is an enum, include allowed values
        if ir is not None and isinstance(self.field.type, str) and self.field.type in ir.enums:
            enum_vals = ", ".join(ir.enums[self.field.type].values)
            constraints.append(f"allowed values: {enum_vals}")

        # Combine type with constraints
        if constraints:
            field_desc = f"{base_type} ({', '.join(constraints)})"
        else:
            field_desc = base_type

        # Build required/nullable spec
        spec = []
        if self.field.required:
            spec.append("required")
        else:
            spec.append("optional")

        is_reference = isinstance(self.field.type, (RefType, ListType))
        if not is_reference:
            if self.field.nullable:
                spec.append("nullable")
            else:
                spec.append("non-nullable")

        spec = " ".join(spec)

        desc = f'Add {spec} field "{self.field.name}" of type {field_desc} to entity "{self.entity_name}"'
        if self.field.default is not None:
            desc += f' with default value "{self.field.default}"'
        return desc

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=((self.entity_name, self.field.name),),
            affected_ops=(),
            affected_exposures=(),
            meta=PlanMeta(
                seed=seed, notes=(f"Adding field {self.entity_name}.{self.field.name}",)
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_entities = dict(ir.entities)

        if self.entity_name in new_entities:
            entity = new_entities[self.entity_name]
            new_fields = dict(entity.fields)
            new_fields[self.field.name] = self.field
            new_entities[self.entity_name] = replace(entity, fields=new_fields)

        new_ir = replace(ir, entities=new_entities)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class RenameEntity(ChangeSpec):
    old_name: str
    new_name: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if old entity was deleted or renamed, new name already exists,
        or another change references the entity being renamed."""
        if isinstance(other, DeleteEntity):
            return self.old_name == other.entity_name
        if isinstance(other, RenameEntity):
            return self.old_name == other.old_name or self.new_name == other.new_name
        if isinstance(other, AddEntity):
            return self.new_name == other.entity.name
        # Any field-level change targeting the entity being renamed conflicts
        if isinstance(other, (AddField, DeleteField, RenameField, ChangeValueConstraint)):
            return other.entity_name == self.old_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Rename entity "{self.old_name}" to "{self.new_name}", updating dependencies and analytics operations endpoints accordingly'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        # Find operations that depend on this entity
        root = ArtifactId("entity", self.old_name)
        dependents = dep_graph.topological_delete_order([root])

        affected_ops = []
        affected_exposures = []

        for artifact in dependents:
            if artifact.kind == "op":
                affected_ops.append(artifact.name)
            elif artifact.kind == "exposure":
                affected_exposures.append(artifact.name)

        return AffectedArtifacts(
            spec=self,
            affected_entities=(self.old_name, self.new_name),
            affected_fields=(),
            affected_ops=tuple(affected_ops),
            affected_exposures=tuple(affected_exposures),
            meta=PlanMeta(
                seed=seed,
                notes=(f"Renaming entity {self.old_name} to {self.new_name}",),
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        # The new name must be fresh — renaming onto an existing entity would silently
        # overwrite it (and its actions). The sampler avoids this, but assert to fail
        # loudly rather than corrupt the IR.
        assert self.new_name not in ir.entities, (
            f"RenameEntity target '{self.new_name}' already exists"
        )

        new_entities = dict(ir.entities)
        new_analytics = list(ir.analytics)

        # Rename entity
        if self.old_name in new_entities:
            entity = new_entities[self.old_name]
            new_entities[self.new_name] = replace(entity, name=self.new_name)
            del new_entities[self.old_name]

        # Update reference fields in other entities that point to the old name
        for entity_name, entity in list(new_entities.items()):
            updated_fields = {}
            changed = False
            for field_name, field_def in entity.fields.items():
                new_field_def = field_def
                # Direct RefType: RefType(entity="OldName")
                if (
                    isinstance(field_def.type, RefType)
                    and field_def.type.entity == self.old_name
                ):
                    new_type = replace(field_def.type, entity=self.new_name)
                    new_field_def = replace(field_def, type=new_type)
                    changed = True
                # ListType wrapping RefType: ListType(of=RefType(entity="OldName"))
                elif (
                    isinstance(field_def.type, ListType)
                    and isinstance(field_def.type.of, RefType)
                    and field_def.type.of.entity == self.old_name
                ):
                    new_inner = replace(field_def.type.of, entity=self.new_name)
                    new_type = replace(field_def.type, of=new_inner)
                    new_field_def = replace(field_def, type=new_type)
                    changed = True
                updated_fields[field_name] = new_field_def
            if changed:
                new_entities[entity_name] = replace(entity, fields=updated_fields)

        # Update analytics endpoints that reference the old entity name
        ent_old_name = self.old_name.lower()
        ent_new_name = self.new_name.lower()

        for i, endpoint in enumerate(new_analytics):
            # Update scope if it references the old entity
            if (
                isinstance(endpoint.scope, (ScopeAll, ScopeEntity))
                and endpoint.scope.entity == self.old_name
            ):
                new_scope = replace(endpoint.scope, entity=self.new_name)

                # Replace entity name in hierarchical path
                # The surrounding `/` delimiters prevent substring matching
                new_path = endpoint.path.replace(
                    f"/analytics/{ent_old_name}/", f"/analytics/{ent_new_name}/"
                )

                new_analytics[i] = replace(endpoint, scope=new_scope, path=new_path)

        # Rename enums OWNED by the renamed entity.
        # Enum names are entity-prefixed (e.g., CatCategory for entity Cat), but a bare
        # `startswith(old_name)` prefix match corrupts a different entity's enum on a name
        # collision (e.g., renaming Record mangles Recording's RecordingStatus). Ownership
        # is established by the enum being referenced from a field of the renamed entity,
        # so only those enums are renamed.
        new_enums = dict(ir.enums)
        renamed_entity = ir.entities.get(self.old_name)
        owned_enums = {
            field_def.type
            for field_def in (renamed_entity.fields.values() if renamed_entity else ())
            if isinstance(field_def.type, str) and field_def.type in new_enums
        }
        # An enum whose derived name already belongs to another enum keeps its old name.
        # A name that this same rename vacates does not count as taken.
        renamable = {
            enum_name for enum_name in owned_enums
            if enum_name.startswith(self.old_name) and len(enum_name) > len(self.old_name)
        }
        enum_rename_map = {}  # old_enum_name -> new_enum_name
        for enum_name in renamable:
            new_enum_name = f"{self.new_name}{enum_name[len(self.old_name):]}"
            if new_enum_name in ir.enums and new_enum_name not in renamable:
                continue
            enum_rename_map[enum_name] = new_enum_name

        from ..ir.model import EnumType
        for old_enum_name, new_enum_name in enum_rename_map.items():
            enum_def = new_enums.pop(old_enum_name)
            new_enums[new_enum_name] = EnumType(name=new_enum_name, values=enum_def.values)

        # Update field types that reference renamed enums (in all entities)
        if enum_rename_map:
            for entity_name, entity in list(new_entities.items()):
                updated_fields = {}
                changed = False
                for field_name, field_def in entity.fields.items():
                    if isinstance(field_def.type, str) and field_def.type in enum_rename_map:
                        updated_fields[field_name] = replace(field_def, type=enum_rename_map[field_def.type])
                        changed = True
                    else:
                        updated_fields[field_name] = field_def
                if changed:
                    new_entities[entity_name] = replace(entity, fields=updated_fields)

        # Update actions that belong to the renamed entity,
        # and update Aggregate/AnyAll conditions that reference the renamed entity
        new_actions = {}
        for key, action in ir.actions.items():
            updated = action
            if action.entity == self.old_name:
                updated = replace(updated, entity=self.new_name)
            # Update ref_entity in conditions for ALL actions
            new_conditions = tuple(
                _rename_entity_in_condition(c, self.old_name, self.new_name)
                for c in updated.conditions
            )
            if new_conditions != updated.conditions:
                updated = replace(updated, conditions=new_conditions)
            # Update ref_entity in effects for ALL actions
            new_effects = tuple(
                _rename_entity_in_effect(e, self.old_name, self.new_name)
                for e in updated.effects
            )
            if new_effects != updated.effects:
                updated = replace(updated, effects=new_effects)
            new_key = f"{updated.entity}.{updated.name}" if action.entity == self.old_name else key
            new_actions[new_key] = updated

        new_ir = replace(ir, entities=new_entities, analytics=new_analytics,
                         actions=new_actions, enums=new_enums)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class AddFunction(ChangeSpec):
    endpoint: AnalyticsEndpoint

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if adding same endpoint or if endpoint was deleted"""
        if isinstance(other, AddFunction):
            return self.endpoint.path == other.endpoint.path
        if isinstance(other, DeleteFunction):
            return self.endpoint.path == other.endpoint_path
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        # Parse endpoint to create better description
        entity_name = getattr(self.endpoint.scope, "entity", "unknown")
        path = self.endpoint.path
        endpoint_display = f"GET {path}"

        # Parse expression to determine operation details
        expr = self.endpoint.expr_src
        if expr == "count($)":
            desc = f"the number of all {entity_name} entities"
        else:
            # Extract field name and operation type from expression
            import re

            field_name = extract_field_from_expression(expr)
            op_type_match = re.match(r"(sum|avg|min|max)\(", expr)
            op_type = op_type_match.group(1) if op_type_match else "unknown"

            if field_name and op_type:
                desc = f'{op_type} of "{field_name}" across all {entity_name} entities'
            else:
                desc = f"operation on {entity_name} entities"

        return f"Add an analytics endpoint at {endpoint_display} that calculates {desc} (returns {self.endpoint.returns})"

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        # Placeholder implementation
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(self.endpoint.path,),
            affected_exposures=(),
            meta=PlanMeta(
                seed=seed, notes=(f"Adding analytics endpoint {self.endpoint.path}",)
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_analytics = list(ir.analytics)
        new_analytics.append(self.endpoint)

        new_ir = replace(ir, analytics=new_analytics)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class DeleteField(ChangeSpec):
    entity_name: str
    field_name: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if deleting same field, adding same field, entity was deleted, or field was renamed"""
        if isinstance(other, DeleteField):
            return (
                self.entity_name == other.entity_name
                and self.field_name == other.field_name
            )
        if isinstance(other, AddField):
            return (
                self.entity_name == other.entity_name
                and self.field_name == other.field.name
            )
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        if isinstance(other, RenameField):
            # Can't delete a field that was just renamed (old name doesn't exist)
            return (
                self.entity_name == other.entity_name
                and self.field_name == other.old_field
            )
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Delete field "{self.field_name}" from entity "{self.entity_name}", and any operations relying on this field'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        root = ArtifactId("field", f"{self.entity_name}.{self.field_name}")
        deletions = dep_graph.topological_delete_order([root])

        affected_fields = []
        affected_ops = []
        affected_exposures = []

        for artifact in deletions:
            if artifact.kind == "field":
                entity, field = artifact.name.split(".", 1)
                affected_fields.append((entity, field))
            elif artifact.kind == "op":
                affected_ops.append(artifact.name)
            elif artifact.kind == "exposure":
                affected_exposures.append(artifact.name)

        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=tuple(affected_fields),
            affected_ops=tuple(affected_ops),
            affected_exposures=tuple(affected_exposures),
            meta=PlanMeta(
                seed=seed,
                notes=(f"Deleting field {self.entity_name}.{self.field_name}",),
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_entities = dict(ir.entities)
        new_analytics = list(ir.analytics)

        # Remove field
        if self.entity_name in new_entities:
            entity = new_entities[self.entity_name]
            new_fields = dict(entity.fields)
            if self.field_name in new_fields:
                del new_fields[self.field_name]
            new_entities[self.entity_name] = replace(entity, fields=new_fields)

        # Remove affected analytics endpoints (those are identified by path in dep graph)
        root = ArtifactId("field", f"{self.entity_name}.{self.field_name}")
        deletions = dep_graph.topological_delete_order([root])
        paths_to_remove = [
            artifact.name for artifact in deletions if artifact.kind == "op"
        ]

        # Filter out endpoints with paths that should be removed
        new_analytics = [ep for ep in new_analytics if ep.path not in paths_to_remove]

        # Remove actions whose status_field is this field
        # For other actions, remove effects that reference this field
        from ..ir.action_model import SetField, IncrementField, ArithExpr, CrossEntityEffect, ForEachEffect
        new_actions = {}
        for key, action in ir.actions.items():
            if action.entity == self.entity_name and action.status_field == self.field_name:
                continue  # Remove the whole action
            if action.effects:
                # Filter out effects referencing the deleted field.
                # For same-entity actions: direct field references (SetField, IncrementField,
                # CrossEntityEffect.ref_field, ForEachEffect.list_field).
                # For all actions: cross-entity effects (ForEachEffect, CrossEntityEffect)
                # whose inner effect targets the deleted field on the deleted entity.
                def _effect_refs_deleted(e, entity_name, fname):
                    # Same-entity direct references
                    if action.entity == entity_name:
                        if isinstance(e, (SetField, IncrementField)) and e.field_name == fname:
                            return True
                        if isinstance(e, SetField) and isinstance(e.value, ArithExpr):
                            if fname in e.value.field_refs():
                                return True
                        if isinstance(e, CrossEntityEffect) and e.ref_field == fname:
                            return True
                        if isinstance(e, ForEachEffect) and e.list_field == fname:
                            return True
                    # Cross-entity: inner effect targets the deleted field on the deleted entity
                    if isinstance(e, (CrossEntityEffect, ForEachEffect)):
                        if e.ref_entity == entity_name and e.effect.field_name == fname:
                            return True
                    return False

                filtered_effects = tuple(
                    e for e in action.effects
                    if not _effect_refs_deleted(e, self.entity_name, self.field_name)
                )
                if filtered_effects != action.effects:
                    action = replace(action, effects=filtered_effects)
            # Remove conditions that reference the deleted field (same entity)
            if action.entity == self.entity_name and action.conditions:
                filtered_conditions = tuple(
                    c for c in action.conditions
                    if not _condition_refs_field(c, self.field_name)
                )
                if filtered_conditions != action.conditions:
                    action = replace(action, conditions=filtered_conditions)
            # Remove cross-entity conditions (AnyAll/Aggregate) that reference
            # the deleted field on this entity from actions on OTHER entities
            if action.conditions:
                filtered_conditions = tuple(
                    c for c in action.conditions
                    if not _condition_refs_entity_field(c, self.entity_name, self.field_name)
                )
                if filtered_conditions != action.conditions:
                    action = replace(action, conditions=filtered_conditions)
            new_actions[key] = action

        new_ir = replace(ir, entities=new_entities, analytics=new_analytics, actions=new_actions)

        return ApplyResult(new_ir=new_ir)


def _condition_refs_field(condition, field_name: str) -> bool:
    """Check if a condition references a given field (for deletion cascade)."""
    from ..ir.action_model import Comparison, IsNull, IsNotNull, And, AnyAll, Aggregate, FieldRef

    if isinstance(condition, Comparison):
        return _expr_refs_field(condition.left, field_name) or _expr_refs_field(condition.right, field_name)
    elif isinstance(condition, (IsNull, IsNotNull)):
        return _expr_refs_field(condition.expr, field_name)
    elif isinstance(condition, And):
        return any(_condition_refs_field(c, field_name) for c in condition.conditions)
    elif isinstance(condition, AnyAll):
        return condition.list_field == field_name
    return False


def _expr_refs_field(expr, field_name: str) -> bool:
    """Check if an expression references a given field."""
    from ..ir.action_model import FieldRef, Aggregate

    if isinstance(expr, FieldRef):
        return expr.path[-1] == field_name
    elif isinstance(expr, Aggregate):
        return expr.list_field == field_name
    return False


def _condition_refs_entity_field(condition, entity_name: str, field_name: str) -> bool:
    """Check if a cross-entity condition references a field on a specific entity.

    Catches AnyAll sub-conditions and Aggregate value_fields that reference
    a field on entity_name — used when that field is deleted.
    """
    from ..ir.action_model import Comparison, And, AnyAll, Aggregate

    if isinstance(condition, Comparison):
        # Aggregates are only generated on the left today, but check both sides so a
        # future right-hand aggregate doesn't escape the cascade.
        for side in (condition.left, condition.right):
            if isinstance(side, Aggregate) and side.ref_entity == entity_name and side.value_field == field_name:
                return True
        return False
    elif isinstance(condition, And):
        return any(_condition_refs_entity_field(c, entity_name, field_name) for c in condition.conditions)
    elif isinstance(condition, AnyAll):
        if condition.ref_entity == entity_name:
            return _condition_refs_field(condition.sub_condition, field_name)
        return False
    return False


def _condition_refs_entity(condition, entity_name: str) -> bool:
    """Check if a condition references an entity via Aggregate/AnyAll ref_entity.

    Used by DeleteEntity to drop conditions that aggregate over (or quantify a list
    of) the deleted entity — otherwise codegen emits repos['<deleted>'] and test-gen
    raises "Aggregate references unknown entity".
    """
    from ..ir.action_model import Comparison, And, AnyAll, Aggregate

    if isinstance(condition, Comparison):
        for side in (condition.left, condition.right):
            if isinstance(side, Aggregate) and side.ref_entity == entity_name:
                return True
        return False
    elif isinstance(condition, And):
        return any(_condition_refs_entity(c, entity_name) for c in condition.conditions)
    elif isinstance(condition, AnyAll):
        return condition.ref_entity == entity_name
    return False


def _rename_entity_in_condition(condition, old_entity: str, new_entity: str):
    """Update ref_entity in Aggregate/AnyAll conditions when an entity is renamed."""
    from ..ir.action_model import Comparison, And, AnyAll, Aggregate

    if isinstance(condition, Comparison):
        new_left = condition.left
        if isinstance(new_left, Aggregate) and new_left.ref_entity == old_entity:
            new_left = replace(new_left, ref_entity=new_entity)
        new_right = condition.right
        if isinstance(new_right, Aggregate) and new_right.ref_entity == old_entity:
            new_right = replace(new_right, ref_entity=new_entity)
        if new_left is not condition.left or new_right is not condition.right:
            return replace(condition, left=new_left, right=new_right)
        return condition
    elif isinstance(condition, And):
        new_subs = tuple(_rename_entity_in_condition(c, old_entity, new_entity) for c in condition.conditions)
        if new_subs != condition.conditions:
            return replace(condition, conditions=new_subs)
        return condition
    elif isinstance(condition, AnyAll):
        if condition.ref_entity == old_entity:
            return replace(condition, ref_entity=new_entity)
        return condition
    return condition


def _rename_entity_in_effect(effect, old_entity: str, new_entity: str):
    """Update ref_entity in CrossEntityEffect/ForEachEffect when an entity is renamed."""
    from ..ir.action_model import CrossEntityEffect, ForEachEffect

    if isinstance(effect, CrossEntityEffect) and effect.ref_entity == old_entity:
        return replace(effect, ref_entity=new_entity)
    elif isinstance(effect, ForEachEffect) and effect.ref_entity == old_entity:
        return replace(effect, ref_entity=new_entity)
    return effect


def _rename_field_in_condition(condition, old_name: str, new_name: str):
    """Recursively rename field references in a Condition AST."""
    from ..ir.action_model import Comparison, IsNull, IsNotNull, And, AnyAll, FieldRef

    if isinstance(condition, Comparison):
        new_left = _rename_field_in_expr(condition.left, old_name, new_name)
        new_right = _rename_field_in_expr(condition.right, old_name, new_name)
        if new_left is not condition.left or new_right is not condition.right:
            return replace(condition, left=new_left, right=new_right)
        return condition
    elif isinstance(condition, (IsNull, IsNotNull)):
        new_expr = _rename_field_in_expr(condition.expr, old_name, new_name)
        if new_expr is not condition.expr:
            return replace(condition, expr=new_expr)
        return condition
    elif isinstance(condition, And):
        new_subs = tuple(_rename_field_in_condition(c, old_name, new_name) for c in condition.conditions)
        if new_subs != condition.conditions:
            return replace(condition, conditions=new_subs)
        return condition
    elif isinstance(condition, AnyAll):
        if condition.list_field == old_name:
            return replace(condition, list_field=new_name)
        return condition
    return condition


def _rename_field_in_expr(expr, old_name: str, new_name: str):
    """Rename a field reference in an expression."""
    from ..ir.action_model import FieldRef, Aggregate

    if isinstance(expr, FieldRef) and expr.path[-1] == old_name:
        new_path = list(expr.path)
        new_path[-1] = new_name
        return FieldRef(path=new_path)
    elif isinstance(expr, Aggregate) and expr.list_field == old_name:
        return replace(expr, list_field=new_name)
    return expr


def _rename_cross_entity_condition_field(condition, entity_name: str, old_name: str, new_name: str):
    """Rename a field referenced in cross-entity conditions (AnyAll/Aggregate).

    When a field on entity_name is renamed, update AnyAll sub-conditions and
    Aggregate value_fields on other entities that reference it.
    """
    from ..ir.action_model import Comparison, And, AnyAll, Aggregate

    if isinstance(condition, Comparison):
        # Check both sides: aggregates are emitted on the left today, but guard against
        # a future right-hand aggregate silently missing the rename.
        new_left, new_right = condition.left, condition.right
        if isinstance(new_left, Aggregate) and new_left.ref_entity == entity_name and new_left.value_field == old_name:
            new_left = replace(new_left, value_field=new_name)
        if isinstance(new_right, Aggregate) and new_right.ref_entity == entity_name and new_right.value_field == old_name:
            new_right = replace(new_right, value_field=new_name)
        if new_left is not condition.left or new_right is not condition.right:
            return replace(condition, left=new_left, right=new_right)
        return condition
    elif isinstance(condition, And):
        new_subs = tuple(
            _rename_cross_entity_condition_field(c, entity_name, old_name, new_name)
            for c in condition.conditions
        )
        if new_subs != condition.conditions:
            return replace(condition, conditions=new_subs)
        return condition
    elif isinstance(condition, AnyAll):
        if condition.ref_entity == entity_name:
            new_sub = _rename_field_in_condition(condition.sub_condition, old_name, new_name)
            if new_sub is not condition.sub_condition:
                return replace(condition, sub_condition=new_sub)
        return condition
    return condition


def _rename_field_in_effect(effect, old_name: str, new_name: str):
    """Rename field references in an Effect."""
    from ..ir.action_model import SetField, IncrementField, ArithExpr, CrossEntityEffect, ForEachEffect
    import re

    if isinstance(effect, SetField):
        new_field_name = new_name if effect.field_name == old_name else effect.field_name
        if isinstance(effect.value, ArithExpr):
            # Replace this.old_name with this.new_name in the expression string
            new_src = re.sub(
                rf'this\.{re.escape(old_name)}(?![a-zA-Z0-9_])',
                f'this.{new_name}',
                effect.value.src,
            )
            new_value = ArithExpr(src=new_src) if new_src != effect.value.src else effect.value
        else:
            new_value = _rename_field_in_expr(effect.value, old_name, new_name)
        if new_field_name != effect.field_name or new_value is not effect.value:
            return replace(effect, field_name=new_field_name, value=new_value)
        return effect
    elif isinstance(effect, IncrementField):
        if effect.field_name == old_name:
            return replace(effect, field_name=new_name)
        return effect
    elif isinstance(effect, CrossEntityEffect):
        new_ref = new_name if effect.ref_field == old_name else effect.ref_field
        if new_ref != effect.ref_field:
            return replace(effect, ref_field=new_ref)
        return effect
    elif isinstance(effect, ForEachEffect):
        new_list = new_name if effect.list_field == old_name else effect.list_field
        if new_list != effect.list_field:
            return replace(effect, list_field=new_list)
        return effect
    return effect


def _rename_cross_entity_inner_field(effect, target_entity: str, old_name: str, new_name: str):
    """Rename a field inside cross-entity/for-each effects that target a specific entity."""
    from ..ir.action_model import CrossEntityEffect, ForEachEffect

    if isinstance(effect, CrossEntityEffect) and effect.ref_entity == target_entity:
        new_inner = _rename_field_in_effect(effect.effect, old_name, new_name)
        if new_inner is not effect.effect:
            return replace(effect, effect=new_inner)
    elif isinstance(effect, ForEachEffect) and effect.ref_entity == target_entity:
        new_inner = _rename_field_in_effect(effect.effect, old_name, new_name)
        if new_inner is not effect.effect:
            return replace(effect, effect=new_inner)
    return effect


@dataclass(frozen=True)
class RenameField(ChangeSpec):
    entity_name: str
    old_field: str
    new_field: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if field was deleted, entity was deleted, or renaming same field"""
        if isinstance(other, DeleteField):
            return (
                self.entity_name == other.entity_name
                and self.old_field == other.field_name
            )
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        if isinstance(other, RenameField):
            return (
                self.entity_name == other.entity_name
                and self.old_field == other.old_field
            )
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Rename field "{self.old_field}" to "{self.new_field}" in entity "{self.entity_name}", updating any dependencies and analytics endpoint paths.'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        # Find operations that depend on this field
        field_id = ArtifactId("field", f"{self.entity_name}.{self.old_field}")
        dependents = dep_graph.topological_delete_order([field_id])
        affected_ops = [
            artifact.name for artifact in dependents if artifact.kind == "op"
        ]

        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(
                (self.entity_name, self.old_field),
                (self.entity_name, self.new_field),
            ),
            affected_ops=tuple(affected_ops),
            affected_exposures=(),
            meta=PlanMeta(
                seed=seed,
                notes=(
                    f"Renaming field {self.entity_name}.{self.old_field} to {self.new_field}",
                ),
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_entities = dict(ir.entities)
        new_analytics = list(ir.analytics)

        # Update entity fields
        if self.entity_name in new_entities:
            entity = new_entities[self.entity_name]
            if self.old_field in entity.fields:
                new_fields = dict(entity.fields)
                field_def = new_fields[self.old_field]
                new_fields[self.new_field] = replace(field_def, name=self.new_field)
                del new_fields[self.old_field]
                new_entities[self.entity_name] = replace(entity, fields=new_fields)

        # Update analytics endpoints that reference this field
        import re

        entity_name = self.entity_name.lower()

        for i, endpoint in enumerate(new_analytics):
            # Check if endpoint uses this entity and field
            if (
                isinstance(endpoint.scope, (ScopeAll, ScopeEntity))
                and endpoint.scope.entity == self.entity_name
            ):
                # Replace .old_field with .new_field in expression
                # Use word-boundary regex to avoid substring matches
                # (e.g. renaming "size" must not affect "size_final")
                if f".{self.old_field}" in endpoint.expr_src:
                    new_expr = re.sub(
                        rf"\.{re.escape(self.old_field)}(?![a-zA-Z0-9_])",
                        f".{self.new_field}",
                        endpoint.expr_src,
                    )

                    # Replace field name in hierarchical path
                    # Pattern: /analytics/{entities}/{old_field}/{op} → /analytics/{entities}/{new_field}/{op}
                    new_path = re.sub(
                        rf"/analytics/{entity_name}/{self.old_field}/([^/]+)$",
                        rf"/analytics/{entity_name}/{self.new_field}/\1",
                        endpoint.path,
                    )

                    new_analytics[i] = replace(
                        endpoint, expr_src=new_expr, path=new_path
                    )

        # Update actions whose status_field, conditions, or effects reference the renamed field
        new_actions = {}
        for key, action in ir.actions.items():
            if action.entity == self.entity_name:
                updated = action
                if action.status_field == self.old_field:
                    updated = replace(updated, status_field=self.new_field)
                # Update FieldRef paths in conditions
                new_conditions = tuple(
                    _rename_field_in_condition(c, self.old_field, self.new_field)
                    for c in updated.conditions
                )
                if new_conditions != updated.conditions:
                    updated = replace(updated, conditions=new_conditions)
                # Update field references in effects
                new_effects = tuple(
                    _rename_field_in_effect(e, self.old_field, self.new_field)
                    for e in updated.effects
                )
                if new_effects != updated.effects:
                    updated = replace(updated, effects=new_effects)
                new_actions[key] = updated
            else:
                # Also update cross-entity/for-each effects on OTHER entities
                # that target the renamed entity's field
                updated = action
                new_effects = tuple(
                    _rename_cross_entity_inner_field(e, self.entity_name, self.old_field, self.new_field)
                    for e in updated.effects
                )
                if new_effects != updated.effects:
                    updated = replace(updated, effects=new_effects)
                # Also update cross-entity conditions (AnyAll/Aggregate) on OTHER
                # entities that reference the renamed field on this entity
                if updated.conditions:
                    new_conditions = tuple(
                        _rename_cross_entity_condition_field(
                            c, self.entity_name, self.old_field, self.new_field
                        )
                        for c in updated.conditions
                    )
                    if new_conditions != updated.conditions:
                        updated = replace(updated, conditions=new_conditions)
                new_actions[key] = updated

        new_ir = replace(ir, entities=new_entities, analytics=new_analytics, actions=new_actions)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class DeleteFunction(ChangeSpec):
    endpoint_path: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts if deleting same endpoint or if endpoint was just added"""
        if isinstance(other, DeleteFunction):
            return self.endpoint_path == other.endpoint_path
        if isinstance(other, AddFunction):
            return self.endpoint_path == other.endpoint.path
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Delete analytics endpoint "{self.endpoint_path}"'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        # Placeholder implementation
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(self.endpoint_path,),
            affected_exposures=(),
            meta=PlanMeta(
                seed=seed, notes=(f"Deleting analytics endpoint {self.endpoint_path}",)
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        # Remove endpoint from analytics list
        new_analytics = [ep for ep in ir.analytics if ep.path != self.endpoint_path]

        new_ir = replace(ir, analytics=new_analytics)

        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class ChangeFieldType(ChangeSpec):
    entity_name: str
    field_name: str
    new_type: TypeRef

    def natural_language_desc(self, ir: IR = None) -> str:
        type_str = format_field_type(self.new_type)
        desc = f'Change type of field "{self.field_name}" in entity "{self.entity_name}" to {type_str}'
        # If the new type is an enum, include allowed values
        if ir is not None and isinstance(self.new_type, str) and self.new_type in ir.enums:
            enum_vals = ", ".join(ir.enums[self.new_type].values)
            desc += f' (allowed values: {enum_vals})'
        return desc

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        # Placeholder implementation
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=((self.entity_name, self.field_name),),
            affected_ops=(),
            affected_exposures=(),
            meta=PlanMeta(
                seed=seed,
                notes=(f"Changing type of {self.entity_name}.{self.field_name}",),
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        # Placeholder implementation
        new_entities = dict(ir.entities)
        if self.entity_name in new_entities:
            entity = new_entities[self.entity_name]
            if self.field_name in entity.fields:
                new_fields = dict(entity.fields)
                field_def = new_fields[self.field_name]
                new_fields[self.field_name] = replace(field_def, type=self.new_type)
                new_entities[self.entity_name] = replace(entity, fields=new_fields)
        new_ir = replace(ir, entities=new_entities)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class ChangeValueConstraint(ChangeSpec):
    entity_name: str
    field_name: str

    new_min_len: Optional[int] = None
    new_max_len: Optional[int] = None
    new_minimum: Optional[float] = None
    new_maximum: Optional[float] = None

    def _validate(self, ir: IR):
        # one of the values is not None
        assert (
            self.new_max_len is not None
            or self.new_min_len is not None
            or self.new_minimum is not None
            or self.new_maximum is not None
        ), "change is empty"
        field = ir.entities[self.entity_name].fields[self.field_name]
        # An enum field's type is the enum name (a str in ir.enums). Numeric/length
        # bounds are meaningless on it — reject so we never emit an incoherent schema
        # (e.g. type: MatchPriority + minimum: 1.0).
        if isinstance(field.type, str) and field.type in ir.enums:
            raise ValueError(
                f"Cannot set numeric/length constraints on enum field "
                f"{self.entity_name}.{self.field_name} (enum type {field.type})"
            )
        if field.type in ["int", "float"]:
            assert self.new_minimum is not None or self.new_maximum is not None, (
                "new values for numeric limits not specified"
            )
            assert self.new_min_len is None and self.new_max_len is None, (
                "attempting to change string length limits for numeric type"
            )
        if field.type == "string":
            assert self.new_min_len is not None or self.new_max_len is not None, (
                "new values for string length limits not specified"
            )
            assert self.new_minimum is None and self.new_maximum is None, (
                "attempting to set numeric values limits on a string field"
            )

    def conflicts(self, other: "ChangeSpec") -> bool:
        """Conflicts with field deletion, type changes, or same field constraint changes"""
        if isinstance(other, DeleteField):
            return (
                self.entity_name == other.entity_name
                and self.field_name == other.field_name
            )

        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name

        if isinstance(other, ChangeFieldType):
            return (
                self.entity_name == other.entity_name
                and self.field_name == other.field_name
            )

        if isinstance(other, ChangeValueConstraint):
            return (
                self.entity_name == other.entity_name
                and self.field_name == other.field_name
            )

        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        """Generate natural language description of the constraint change"""
        changes = []

        if self.new_minimum is not None:
            changes.append(f"minimum to {self.new_minimum} inclusive")
        if self.new_maximum is not None:
            changes.append(f"maximum to {self.new_maximum} inclusive")
        if self.new_max_len is not None:
            changes.append(f"max length to {self.new_max_len} inclusive")
        if self.new_min_len is not None:
            changes.append(f"min length to {self.new_min_len} inclusive")

        changes_str = ", ".join(changes)
        return f'Change constraints on "{self.entity_name}.{self.field_name}": set {changes_str}'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=((self.entity_name, self.field_name),),
            affected_ops=(),
            affected_exposures=(),
            meta=PlanMeta(
                seed=seed,
                notes=(
                    f"Changing constraints on {self.entity_name}.{self.field_name}",
                ),
            ),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        self._validate(ir)

        new_entities = dict(ir.entities)
        entity = ir.entities[self.entity_name]
        new_fields = dict(entity.fields)

        old_field_def = ir.entities[self.entity_name].fields[self.field_name]
        new_field_def = replace(
            old_field_def,
            min_len=self.new_min_len
            if self.new_min_len is not None
            else old_field_def.min_len,
            max_len=self.new_max_len
            if self.new_max_len is not None
            else old_field_def.max_len,
            minimum=self.new_minimum
            if self.new_minimum is not None
            else old_field_def.minimum,
            maximum=self.new_maximum
            if self.new_maximum is not None
            else old_field_def.maximum,
        )
        new_fields[self.field_name] = new_field_def
        new_entities[self.entity_name] = replace(entity, fields=new_fields)
        new_ir = replace(ir, entities=new_entities)

        # Tightening numeric bounds can retroactively invalidate an existing action
        # effect that targets this field: a SetField literal sampled against the old
        # bounds may now fall out of range, or an IncrementField amount may exceed the
        # new headroom. The ground-truth action then 409s on its own happy path, so a
        # correct agent fails the happy-path test. Reject the change (both samplers
        # discard on ValueError and re-sample) rather than emit an impossible scenario.
        self._reject_if_breaks_effects(ir, new_field_def)

        self._reject_if_breaks_guards(ir, new_field_def)

        return ApplyResult(new_ir=new_ir)

    def _reject_if_breaks_guards(self, ir: IR, new_field_def) -> None:
        """Raise ValueError if the new bounds make an existing guard on this field unsatisfiable."""
        from ..ir.action_model import conditions_satisfiable

        if new_field_def.type not in ("int", "float"):
            return
        if new_field_def.minimum is None and new_field_def.maximum is None:
            return

        field_key = f"this.{self.field_name}"
        types = {field_key: new_field_def.type}
        for action in ir.actions.values():
            if action.entity != self.entity_name:
                continue
            if not action.conditions:
                continue
            # The action's own increments shrink the range a guard-satisfying seed may use.
            amount = _net_increment_per_field(action).get(self.field_name)
            fmin, fmax = _tighten_bounds_for_increment(
                new_field_def.minimum, new_field_def.maximum, amount,
                is_float=(new_field_def.type == "float"),
            )
            constraints = {field_key: (fmin, fmax)}
            if not conditions_satisfiable(action.conditions, types, constraints):
                raise ValueError(
                    f"Changing bounds on {self.entity_name}.{self.field_name} to "
                    f"[{new_field_def.minimum}, {new_field_def.maximum}] makes an existing "
                    f"guard on action '{action.name}' unsatisfiable (happy path can't be seeded)."
                )

    def _reject_if_breaks_effects(self, ir: IR, new_field_def) -> None:
        """Raise ValueError if the new numeric bounds break an effect on this field."""
        from ..ir.action_model import (
            SetField, IncrementField, CrossEntityEffect, ForEachEffect,
            group_cross_entity_effects, composed_effects_feasible,
        )

        if new_field_def.type not in ("int", "float"):
            return  # only numeric bounds can invalidate numeric effects

        lo = new_field_def.minimum
        hi = new_field_def.maximum
        if lo is None and hi is None:
            return  # no bounds to violate

        def _check(chain, action) -> None:
            if composed_effects_feasible(chain, new_field_def):
                return
            raise ValueError(
                f"Tightening bounds on {self.entity_name}.{self.field_name} to [{lo}, {hi}] "
                f"leaves no starting value for the effects action '{action.name}' applies to "
                f"it (the action would 409 on its happy path)."
            )

        for action in ir.actions.values():
            if action.entity == self.entity_name:
                same_entity_chain = [
                    e for e in action.effects
                    if isinstance(e, (SetField, IncrementField))
                    and e.field_name == self.field_name
                ]
                if same_entity_chain:
                    _check(same_entity_chain, action)
            for group_effects in group_cross_entity_effects(action.effects).values():
                representative = group_effects[0]
                if (representative.ref_entity == self.entity_name
                        and representative.effect.field_name == self.field_name):
                    _check([e.effect for e in group_effects], action)


# -----------------------
# 1.1b Action Change Specifications
# -----------------------

from ..ir.action_model import ActionDef as ActionDefType, Condition, Effect, condition_to_nl, effect_to_nl


@dataclass(frozen=True)
class AddEnumField(ChangeSpec):
    """Add an enum-typed field to an entity."""
    entity_name: str
    field_name: str
    enum_name: str
    default_value: str
    initial_values: Tuple[str, ...] = ()  # If non-empty, creates enum with these values

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, AddField):
            return self.entity_name == other.entity_name and self.field_name == other.field.name
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        if isinstance(other, AddEnumField):
            return self.entity_name == other.entity_name and self.field_name == other.field_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        values_str = ", ".join(self.initial_values) if self.initial_values else self.default_value
        return (
            f'Add required non-nullable enum field "{self.field_name}" of type {self.enum_name} '
            f'(allowed values: {values_str}) '
            f'to entity "{self.entity_name}" with default value "{self.default_value}"'
        )

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=((self.entity_name, self.field_name),),
            affected_ops=(),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Adding enum field {self.entity_name}.{self.field_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        from ..ir.model import EnumType
        new_entities = dict(ir.entities)
        new_enums = dict(ir.enums)

        # Create enum type if it doesn't exist
        if self.enum_name not in new_enums:
            values = list(self.initial_values) if self.initial_values else [self.default_value]
            if self.default_value not in values:
                values.insert(0, self.default_value)
            new_enums[self.enum_name] = EnumType(name=self.enum_name, values=values)

        # Validate default is a valid enum member
        enum_values = new_enums[self.enum_name].values
        if self.default_value not in enum_values:
            raise ValueError(
                f"AddEnumField: default '{self.default_value}' not in enum {self.enum_name} "
                f"values {enum_values}"
            )

        # Add field to entity
        entity = new_entities[self.entity_name]
        new_fields = dict(entity.fields)
        new_fields[self.field_name] = FieldDef(
            name=self.field_name,
            type=self.enum_name,
            required=True,
            default=self.default_value,
        )
        new_entities[self.entity_name] = replace(entity, fields=new_fields)
        new_ir = replace(ir, entities=new_entities, enums=new_enums)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class AddEnumValue(ChangeSpec):
    """Add a new value to an existing enum type."""
    enum_name: str
    new_value: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, AddEnumValue):
            return self.enum_name == other.enum_name and self.new_value == other.new_value
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Add value "{self.new_value}" to enum type {self.enum_name}'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Adding value {self.new_value} to enum {self.enum_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        from ..ir.model import EnumType
        new_enums = dict(ir.enums)
        enum_def = new_enums[self.enum_name]
        new_values = list(enum_def.values) + [self.new_value]
        new_enums[self.enum_name] = EnumType(name=self.enum_name, values=new_values)
        new_ir = replace(ir, enums=new_enums)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class AddAction(ChangeSpec):
    """Add an action to an entity."""
    action: ActionDefType

    def conflicts(self, other: "ChangeSpec") -> bool:
        key = f"{self.action.entity}.{self.action.name}"
        if isinstance(other, AddAction):
            other_key = f"{other.action.entity}.{other.action.name}"
            return key == other_key
        if isinstance(other, RemoveAction):
            return self.action.entity == other.entity_name and self.action.name == other.action_name
        if isinstance(other, DeleteEntity):
            return self.action.entity == other.entity_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        from_str = ", ".join(self.action.from_values)
        desc = (
            f'Add action "{self.action.name}" to entity "{self.action.entity}": '
            f'when {self.action.status_field} is {from_str}, '
            f'transition to {self.action.target_value}'
        )
        if self.action.effects:
            eff_descs = [effect_to_nl(e) for e in self.action.effects]
            desc += f'. Side effects: {"; ".join(eff_descs)}'
        if self.action.conditions:
            cond_descs = [condition_to_nl(c, self.action.entity) for c in self.action.conditions]
            desc += f'. Conditions: {", and ".join(cond_descs)}'
        return desc

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.action.entity}.{self.action.name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Adding action {self.action.entity}.{self.action.name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        from ..ir.action_model import action_effects_feasible

        new_actions = dict(ir.actions)
        key = f"{self.action.entity}.{self.action.name}"
        if not action_effects_feasible(self.action, ir.entities):
            raise ValueError(
                f"Action {key} applies effects whose composed value falls outside a "
                f"target field's bounds for every starting value (the action would 409 "
                f"on its happy path)."
            )
        new_actions[key] = self.action
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class RemoveAction(ChangeSpec):
    """Remove an action from an entity."""
    entity_name: str
    action_name: str

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, AddAction):
            return self.entity_name == other.action.entity and self.action_name == other.action.name
        if isinstance(other, RemoveAction):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        if isinstance(other, (AddConditionToAction, RemoveConditionFromAction)):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        return f'Remove action "{self.action_name}" from entity "{self.entity_name}"'

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.entity_name}.{self.action_name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Removing action {self.entity_name}.{self.action_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_actions = dict(ir.actions)
        key = f"{self.entity_name}.{self.action_name}"
        if key in new_actions:
            del new_actions[key]
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class AddConditionToAction(ChangeSpec):
    """Add a guard condition to an existing action."""
    entity_name: str
    action_name: str
    condition: Condition

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, RemoveAction):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        cond_nl = condition_to_nl(self.condition, self.entity_name)
        return (
            f'Add condition to action "{self.action_name}" on "{self.entity_name}": '
            f'{cond_nl}'
        )

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.entity_name}.{self.action_name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Adding condition to {self.entity_name}.{self.action_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        from ..ir.action_model import conditions_satisfiable
        new_actions = dict(ir.actions)
        key = f"{self.entity_name}.{self.action_name}"
        action = new_actions[key]
        new_conditions = tuple(action.conditions) + (self.condition,)
        if not conditions_satisfiable(new_conditions, _action_field_types(ir, self.entity_name), _action_field_constraints(ir, self.entity_name, action), _action_anyall_field_constraints(ir, self.entity_name)):
            raise ValueError(
                f"Adding condition to {key} would create contradictory guards "
                f"(unsatisfiable). Existing: {len(action.conditions)} conditions, "
                f"new: {self.condition}"
            )
        new_actions[key] = replace(action, conditions=new_conditions)
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class RemoveConditionFromAction(ChangeSpec):
    """Remove a guard condition from an existing action by index."""
    entity_name: str
    action_name: str
    condition_index: int

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, RemoveAction):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        base = (
            f'Remove condition #{self.condition_index + 1} from action '
            f'"{self.action_name}" on "{self.entity_name}"'
        )
        if ir is not None:
            key = f"{self.entity_name}.{self.action_name}"
            action = ir.actions.get(key)
            if action and 0 <= self.condition_index < len(action.conditions):
                cond_nl = condition_to_nl(action.conditions[self.condition_index], self.entity_name)
                base += f' (removing: {cond_nl})'
        return base

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.entity_name}.{self.action_name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Removing condition from {self.entity_name}.{self.action_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_actions = dict(ir.actions)
        key = f"{self.entity_name}.{self.action_name}"
        action = new_actions[key]
        conditions = list(action.conditions)
        if 0 <= self.condition_index < len(conditions):
            conditions.pop(self.condition_index)
        new_actions[key] = replace(action, conditions=tuple(conditions))
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class ModifyCondition(ChangeSpec):
    """Replace an existing guard condition on an action with a new one."""
    entity_name: str
    action_name: str
    condition_index: int
    new_condition: Condition

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, RemoveAction):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        if isinstance(other, RemoveConditionFromAction):
            return (self.entity_name == other.entity_name
                    and self.action_name == other.action_name
                    and self.condition_index == other.condition_index)
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        cond_nl = condition_to_nl(self.new_condition, self.entity_name)
        base = (
            f'Modify condition #{self.condition_index + 1} on action '
            f'"{self.action_name}" on "{self.entity_name}" to: {cond_nl}'
        )
        if ir is not None:
            key = f"{self.entity_name}.{self.action_name}"
            action = ir.actions.get(key)
            if action and 0 <= self.condition_index < len(action.conditions):
                old_nl = condition_to_nl(action.conditions[self.condition_index], self.entity_name)
                base += f' (was: {old_nl})'
        return base

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.entity_name}.{self.action_name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Modifying condition on {self.entity_name}.{self.action_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        from ..ir.action_model import conditions_satisfiable
        new_actions = dict(ir.actions)
        key = f"{self.entity_name}.{self.action_name}"
        action = new_actions[key]
        conditions = list(action.conditions)
        assert 0 <= self.condition_index < len(conditions), (
            f"condition_index {self.condition_index} out of range for "
            f"{self.entity_name}.{self.action_name} (has {len(conditions)} conditions)"
        )
        conditions[self.condition_index] = self.new_condition
        new_conditions = tuple(conditions)
        if not conditions_satisfiable(new_conditions, _action_field_types(ir, self.entity_name), _action_field_constraints(ir, self.entity_name, action), _action_anyall_field_constraints(ir, self.entity_name)):
            raise ValueError(
                f"Modifying condition on {key} would create contradictory guards "
                f"(unsatisfiable). Conditions after modification: {len(new_conditions)} conditions"
            )
        new_actions[key] = replace(action, conditions=new_conditions)
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class AddEffect(ChangeSpec):
    """Add a side effect to an existing action."""
    entity_name: str
    action_name: str
    effect: Effect

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, RemoveAction):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        eff_nl = effect_to_nl(self.effect)
        return (
            f'Add effect to action "{self.action_name}" on "{self.entity_name}": '
            f'{eff_nl}'
        )

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.entity_name}.{self.action_name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Adding effect to {self.entity_name}.{self.action_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        from ..ir.action_model import conditions_satisfiable, action_effects_feasible
        new_actions = dict(ir.actions)
        key = f"{self.entity_name}.{self.action_name}"
        action = new_actions[key]
        new_effects = tuple(action.effects) + (self.effect,)
        new_action = replace(action, effects=new_effects)

        # The new effect composes with the existing effects on its target field.
        if not action_effects_feasible(new_action, ir.entities):
            raise ValueError(
                f"Adding effect to {key} makes a target field's composed effect value "
                f"fall outside its bounds for every starting value (the action would 409 "
                f"on its happy path)."
            )

        # A new increment also shrinks the range in which the existing guards can hold.
        if action.conditions:
            if not conditions_satisfiable(
                action.conditions,
                _action_field_types(ir, self.entity_name),
                _action_field_constraints(ir, self.entity_name, new_action),
                _action_anyall_field_constraints(ir, self.entity_name),
            ):
                raise ValueError(
                    f"Adding effect to {key} leaves no headroom for an existing guard "
                    f"(the increment would push a guard-satisfied value out of bounds "
                    f"and 409 the happy path)."
                )

        new_actions[key] = new_action
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


@dataclass(frozen=True)
class RemoveEffect(ChangeSpec):
    """Remove a side effect from an existing action, matched by content."""
    entity_name: str
    action_name: str
    effect: "Effect"  # The actual effect to remove (matched by equality)

    def conflicts(self, other: "ChangeSpec") -> bool:
        if isinstance(other, RemoveAction):
            return self.entity_name == other.entity_name and self.action_name == other.action_name
        if isinstance(other, DeleteEntity):
            return self.entity_name == other.entity_name
        if isinstance(other, RemoveEffect):
            return (
                self.entity_name == other.entity_name
                and self.action_name == other.action_name
                and self.effect == other.effect
            )
        return False

    def natural_language_desc(self, ir: IR = None) -> str:
        eff_nl = effect_to_nl(self.effect)
        return (
            f'Remove the effect that {eff_nl} from action '
            f'"{self.action_name}" on "{self.entity_name}"'
        )

    def plan(self, ir: IR, dep_graph, seed: int) -> "AffectedArtifacts":
        return AffectedArtifacts(
            spec=self,
            affected_entities=(),
            affected_fields=(),
            affected_ops=(f"{self.entity_name}.{self.action_name}",),
            affected_exposures=(),
            meta=PlanMeta(seed=seed, notes=(f"Removing effect from {self.entity_name}.{self.action_name}",)),
        )

    def apply(self, ir: IR, dep_graph) -> ApplyResult:
        new_actions = dict(ir.actions)
        key = f"{self.entity_name}.{self.action_name}"
        action = new_actions[key]
        effects = list(action.effects)
        # This loop removes the first matching effect by content equality.
        for i, e in enumerate(effects):
            if e == self.effect:
                effects.pop(i)
                break
        else:
            # The change description promises this removal. A missing effect means it went
            # stale, e.g. an earlier change in the same bundle rebuilt it.
            raise ValueError(
                f"RemoveEffect on {key} found no effect equal to {self.effect!r}; "
                f"current effects: {list(action.effects)!r}"
            )
        new_actions[key] = replace(action, effects=tuple(effects))
        new_ir = replace(ir, actions=new_actions)
        return ApplyResult(new_ir=new_ir)


# -----------------------
# 1.2 Dependency Graph
# -----------------------
@dataclass(frozen=True)
class ArtifactId:
    kind: Literal["entity", "field", "op", "exposure"]
    name: str  # field uses "Entity.field"


@dataclass
class DepGraph:
    forward: Dict[ArtifactId, List[ArtifactId]] = field(default_factory=dict)
    reverse: Dict[ArtifactId, List[ArtifactId]] = field(default_factory=dict)

    def dependents(self, node: ArtifactId) -> List[ArtifactId]:
        return self.forward.get(node, [])

    def causes(self, node: ArtifactId) -> List[ArtifactId]:
        return self.reverse.get(node, [])

    def add_edge(self, src: ArtifactId, dst: ArtifactId) -> None:
        if src not in self.forward:
            self.forward[src] = []
        if dst not in self.reverse:
            self.reverse[dst] = []
        self.forward[src].append(dst)
        self.reverse[dst].append(src)

    def topological_delete_order(self, roots: Sequence[ArtifactId]) -> List[ArtifactId]:
        """Returns safe deletion order for roots and dependents"""
        to_delete = set()
        queue = list(roots)

        # BFS to collect all dependents
        while queue:
            node = queue.pop(0)
            if node in to_delete:
                continue
            to_delete.add(node)
            queue.extend(self.dependents(node))

        # Simple topological sort (dependents before causes)
        result = []
        remaining = set(to_delete)

        while remaining:
            # Find nodes with no remaining dependencies
            ready = []
            for node in remaining:
                deps_in_remaining = [
                    dep for dep in self.causes(node) if dep in remaining
                ]
                if not deps_in_remaining:
                    ready.append(node)

            if not ready:
                # Break cycles by picking any node
                ready = [next(iter(remaining))]

            for node in ready:
                result.append(node)
                remaining.remove(node)

        return result


# -----------------------
# 1.3 Plans & Results
# -----------------------
@dataclass(frozen=True)
class PlanMeta:
    seed: int
    notes: Tuple[str, ...] = tuple()


@dataclass(frozen=True)
class AffectedArtifacts:
    spec: ChangeSpec
    affected_entities: Tuple[str, ...]
    affected_fields: Tuple[Tuple[str, str], ...]
    affected_ops: Tuple[str, ...]
    affected_exposures: Tuple[str, ...]
    meta: PlanMeta


@dataclass(frozen=True)
class ChangeResult:
    new_ir: IR
    plan: AffectedArtifacts
    tests: "TestBundle"


# Test specs for changes
@dataclass(frozen=True)
class TestBundle:
    specs: List["TestSpec"]
    fixtures: "FixtureData"
