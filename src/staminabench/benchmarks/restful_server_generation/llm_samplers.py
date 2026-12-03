"""LLM-driven spec and change samplers for REST API benchmarks.

Uses strands ai_functions to generate realistic, coherent API specs and
changes. The LLM controls creativity (names, relationships, constraints)
while a categorical distribution controls change-type frequencies.
"""

from __future__ import annotations

import logging
import re
import numpy as np
from functools import lru_cache
from pathlib import Path
from typing import Optional, List, Dict, Union

from pydantic import BaseModel, Field
from ai_functions import ai_function
from strands.models.bedrock import BedrockModel

from staminabench.framework.interfaces import Change, SpecSampler, ChangeSampler
from staminabench.benchmarks.restful_server_generation.rest_benchmark import RESTChangeBundle
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import (
    IR, EntityDef, FieldDef, AnalyticsEndpoint, ScopeAll, RefType, ListType,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
    AddEntity, DeleteEntity, AddField, DeleteField,
    RenameEntity, RenameField, AddFunction, DeleteFunction,
    ChangeValueConstraint, ChangeSpec,
    AddEnumField, AddEnumValue, AddAction, RemoveAction,
    AddConditionToAction, RemoveConditionFromAction, ModifyCondition,
    AddEffect as AddEffectChange, RemoveEffect as RemoveEffectChange,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
    ActionDef, Comparison, FieldRef, Literal, CompOp,
    SetField, IncrementField, ArithExpr, validate_arith_expr,
    Aggregate, AnyAll, clamp_increment_amount,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.generator import (
    DEFAULT_CHANGE_WEIGHTS, check_conflicts,
)
from staminabench.benchmarks.restful_server_generation.schema_gen.rng_utils import ensure_rng

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pydantic models for structured LLM output
# ---------------------------------------------------------------------------

class FieldSpec(BaseModel):
    name: str = Field(description="Field name in snake_case")
    type: str = Field(description="One of: string, int, float, bool, datetime")
    required: bool = True
    nullable: bool = False
    min_len: Optional[int] = Field(default=None, description="For string fields: minimum length")
    max_len: Optional[int] = Field(default=None, description="For string fields: maximum length")
    minimum: Optional[Union[float, str]] = Field(
        default=None,
        description="For int/float: minimum value. For datetime: earliest allowed (YYYY-MM-DD hh:mm:ss)",
    )
    maximum: Optional[Union[float, str]] = Field(
        default=None,
        description="For int/float: maximum value. For datetime: latest allowed (YYYY-MM-DD hh:mm:ss)",
    )


class EnumFieldSpec(BaseModel):
    """An enum-typed field on an entity (e.g., status, priority)."""
    field_name: str = Field(description="Field name in snake_case (e.g., 'status', 'priority')")
    enum_name: str = Field(description="Enum type name in PascalCase, prefixed by entity (e.g., 'OrderStatus')")
    values: List[str] = Field(description="Enum values in snake_case (at least 2, first is default)")
    default_value: str = Field(description="Default value (must be in values list)")


class EntitySpec(BaseModel):
    name: str = Field(description="Entity name in PascalCase (e.g., 'Project', 'TaskItem')")
    fields: List[FieldSpec]
    enum_fields: List[EnumFieldSpec] = Field(
        default_factory=list,
        description="Enum-typed fields for this entity (e.g., status with values like pending/active/completed)"
    )


class AnalyticsSpec(BaseModel):
    entity_name: str = Field(description="Name of the entity this analytics endpoint operates on")
    operation: str = Field(description="One of: count, sum, avg, max, min")
    field_name: Optional[str] = Field(
        default=None,
        description="For sum/avg/max/min: the numeric field to aggregate. Not needed for count.",
    )


class RefFieldSpec(BaseModel):
    """A reference field pointing to another entity."""
    owner_entity: str = Field(description="Entity to add the reference field to")
    target_entity: str = Field(description="Entity being referenced")
    field_name: str = Field(description="Name for the reference field (snake_case)")


class ActionSpec(BaseModel):
    """Specification for a new action (status transition)."""
    entity_name: str = Field(description="Entity this action belongs to")
    action_name: str = Field(description="Action name in snake_case (e.g., 'approve', 'archive')")
    status_field: str = Field(description="The enum field to transition (e.g., 'status')")
    from_values: List[str] = Field(description="Valid current values to transition from")
    target_value: str = Field(description="New value after the action succeeds")


class ConditionSpec(BaseModel):
    """Specification for a guard condition on an action.

    For simple conditions: field_name + operator + value (e.g., amount > 100).
    For aggregate conditions: set condition_type to 'aggregate', fill aggregate_func,
        list_field, and optionally aggregate_value_field.
    For anyall conditions: set condition_type to 'anyall', fill quantifier, list_field,
        and sub_field_name + operator + value.
    """
    condition_type: str = Field(
        default="simple",
        description="One of: simple, aggregate, anyall",
    )
    field_name: str = Field(default="", description="For simple: numeric field to compare (e.g., 'amount')")
    operator: str = Field(default=">", description="One of: >, >=, <, <=, ==, !=")
    value: float = Field(default=0, description="Threshold value to compare against")
    # Aggregate-specific
    aggregate_func: str = Field(default="", description="For aggregate: 'count' or 'sum'")
    list_field: str = Field(default="", description="For aggregate/anyall: name of the list reference field")
    aggregate_value_field: str = Field(
        default="",
        description="For aggregate sum: field name on referenced entity to sum",
    )
    # AnyAll-specific
    quantifier: str = Field(default="", description="For anyall: 'any' or 'all'")
    sub_field_name: str = Field(
        default="",
        description="For anyall: field name on referenced entity to check",
    )


class EffectSpec(BaseModel):
    """Specification for a side effect on an action."""
    field_name: str = Field(description="Field to modify when action fires (for simple effects)")
    effect_type: str = Field(description="One of: set, increment, cross_entity, for_each")
    value: Union[str, int, float, bool] = Field(
        default=0,
        description="For 'set': the literal value or an arithmetic expression like 'this.price * this.quantity'. "
                    "For 'increment': the amount to add (negative to decrement). "
                    "Not used for cross_entity/for_each."
    )
    # Cross-entity effect fields
    ref_field: str = Field(
        default="",
        description="For cross_entity: the single-ref field name. For for_each: the list-ref field name."
    )
    target_entity_field: str = Field(
        default="",
        description="For cross_entity/for_each: field name on the referenced entity to modify."
    )
    target_effect_type: str = Field(
        default="set",
        description="For cross_entity/for_each: inner effect type ('set' or 'increment')."
    )
    target_value: Union[str, int, float, bool] = Field(
        default=0,
        description="For cross_entity/for_each: the value to set or increment amount on the referenced entity."
    )


class ChangeItem(BaseModel):
    """A single change to apply to the spec.

    Required fields per change type:
    - add_entity: entity (EntitySpec with name and fields)
    - delete_entity: entity_name
    - add_field: target_entity + field (FieldSpec)
    - add_ref_field: ref_field (RefFieldSpec with owner_entity, target_entity, field_name)
    - add_list_ref_field: ref_field (RefFieldSpec with owner_entity, target_entity, field_name)
    - delete_field: target_entity + field_name
    - rename_entity: entity_name + new_entity_name
    - rename_field: target_entity + field_name + new_field_name
    - add_analytics: analytics (AnalyticsSpec)
    - delete_analytics: analytics_path (e.g. "/analytics/order/total/sum")
    - change_constraint: target_entity + field_name + constraint values
    - add_enum_field: target_entity + field_name + enum_name + enum_values
    - add_enum_value: enum_name + enum_value
    - add_action: action (ActionSpec)
    - remove_action: target_entity + action_name
    - add_condition: target_entity + action_name + condition (ConditionSpec)
    - remove_condition: target_entity + action_name + condition_index
    - add_effect: target_entity + action_name + effect (EffectSpec)
    - remove_effect: target_entity + action_name + effect_index
    """
    type: str = Field(description="The change type")

    # For add_entity
    entity: Optional[EntitySpec] = None

    # For delete_entity, rename_entity
    entity_name: Optional[str] = None

    # For rename_entity
    new_entity_name: Optional[str] = None

    # For add_field, delete_field, rename_field, change_constraint, add_enum_field
    target_entity: Optional[str] = None
    field_name: Optional[str] = None

    # For add_field
    field: Optional[FieldSpec] = None

    # For add_ref_field, add_list_ref_field
    ref_field: Optional[RefFieldSpec] = None

    # For rename_field
    new_field_name: Optional[str] = None

    # For change_constraint (string)
    new_min_len: Optional[int] = None
    new_max_len: Optional[int] = None
    # For change_constraint (numeric)
    new_minimum: Optional[float] = None
    new_maximum: Optional[float] = None

    # For add_analytics
    analytics: Optional[AnalyticsSpec] = None

    # For delete_analytics
    analytics_path: Optional[str] = None

    # For add_enum_field
    enum_name: Optional[str] = None
    enum_values: Optional[List[str]] = Field(
        default=None, description="Values for the enum (first is the default)"
    )

    # For add_enum_value
    enum_value: Optional[str] = Field(
        default=None, description="New value to add to an existing enum"
    )

    # For add_action
    action: Optional[ActionSpec] = None

    # For remove_action, add_condition, remove_condition, add_effect, remove_effect
    action_name: Optional[str] = None

    # For add_condition
    condition: Optional[ConditionSpec] = None

    # For remove_condition
    condition_index: Optional[int] = Field(
        default=None, description="0-based index of the condition to remove"
    )

    # For add_effect
    effect: Optional[EffectSpec] = None

    # For remove_effect
    effect_index: Optional[int] = Field(
        default=None, description="0-based index of the effect to remove"
    )


class ChangeOutput(BaseModel):
    """A set of changes to apply to the spec."""
    reasoning: str = Field(description="Brief explanation of why these changes make sense")
    changes: List[ChangeItem]


class InitialSpecOutput(BaseModel):
    """The initial API specification."""
    system_description: str = Field(description="Brief description of what this API system is for")
    entities: List[EntitySpec]
    analytics: List[AnalyticsSpec] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Conversion helpers
# ---------------------------------------------------------------------------

_TYPE_NORMALIZE = {
    "integer": "int",
    "number": "float",
    "double": "float",
    "boolean": "bool",
    "str": "string",
}

_VALID_FIELD_TYPES = {"string", "int", "float", "bool", "datetime"}

# Aggregate-condition guardrails. A count guard demands up to N prereq entities per
# test, so cap the threshold; sum prereqs create at most this many items, bounding the
# achievable sum. (Kept in step with the random sampler's count threshold range 1..3.)
_MAX_COUNT_THRESHOLD = 5
_SUM_PREREQ_ITEMS = 2

# Suffixes (and the "id_" prefix) that imply a foreign-key reference. A *scalar* field
# must not use them — genuine references are typed by entity name and never carry an _id
# suffix. Misnaming an int "user_id" misleads the agent into building FK validation the
# spec never asked for.
_FK_NAME_RE = re.compile(r"(?:^id_)|(?:_(?:id|ids|fk|ref|uuid))$")


def _is_misleading_scalar_name(name: str, field_type) -> bool:
    """True if a scalar field's name implies a reference (e.g. 'user_id': int)."""
    if not isinstance(field_type, str):       # RefType/ListType are genuine refs — exempt
        return False
    if field_type not in _VALID_FIELD_TYPES:
        return False                          # enum-name types: not FK-shaped, leave alone
    return bool(_FK_NAME_RE.search(name))


def _field_spec_to_field_def(spec: FieldSpec) -> Optional[FieldDef]:
    # Field names are emitted verbatim as model attributes; one with a leading space
    # or other illegal character (e.g. ' hourly_rate') produces a server that won't
    # import (IndentationError/SyntaxError). Returning None drops it → caller re-samples.
    if not _is_valid_py_identifier(spec.name):
        logger.warning(f"Invalid field name '{spec.name}' (not a Python identifier), skipping field")
        return None
    field_type = _TYPE_NORMALIZE.get(spec.type, spec.type)
    if field_type not in _VALID_FIELD_TYPES:
        logger.warning(f"Invalid field type '{spec.type}' for field '{spec.name}', skipping")
        return None
    # Reject scalar fields whose name implies a reference (user_id: int, ...). Returning
    # None drops the field; the caller re-samples on retry.
    if _is_misleading_scalar_name(spec.name, field_type):
        logger.warning(
            f"Rejecting scalar field '{spec.name}' (type {field_type}): name implies a "
            f"reference but type is scalar."
        )
        return None
    minimum = spec.minimum
    maximum = spec.maximum
    min_len = spec.min_len
    max_len = spec.max_len
    if field_type == "datetime":
        # Datetime uses string bounds, not numeric; clear inapplicable constraints
        min_len = None
        max_len = None
        # Validate datetime bounds format if provided
        if minimum is not None:
            minimum = _validate_datetime_bound(minimum)
        if maximum is not None:
            maximum = _validate_datetime_bound(maximum)
    elif field_type in ("int", "float"):
        # Numeric types: ensure bounds are numeric
        if isinstance(minimum, str):
            minimum = None
        if isinstance(maximum, str):
            maximum = None
        # FieldSpec types bounds as Union[float, str], so pydantic coerces an integer
        # bound (e.g. 2000) to a float (2000.0). For int fields that float then leaks
        # into the YAML (`maximum: 2000.0`) and generated test data, making a correct
        # int-validating agent 400 on setup. Cast back to int here.
        if field_type == "int":
            if minimum is not None:
                minimum = int(minimum)
            if maximum is not None:
                maximum = int(maximum)
    # Reject impossible bound ranges (mirrors the ChangeValueConstraint guard). A
    # min>max numeric field crashes test-data generation (np.integers low>=high) and
    # makes every value violate the GT pydantic ge/le, so the caller re-samples instead.
    if minimum is not None and maximum is not None and minimum > maximum:
        logger.warning(f"Rejecting field '{spec.name}': minimum {minimum} > maximum {maximum}")
        return None
    if min_len is not None and max_len is not None and min_len > max_len:
        logger.warning(f"Rejecting field '{spec.name}': min_len {min_len} > max_len {max_len}")
        return None
    return FieldDef(
        name=spec.name,
        type=field_type,
        required=spec.required,
        nullable=spec.nullable,
        min_len=min_len,
        max_len=max_len,
        minimum=minimum,
        maximum=maximum,
    )


def _validate_datetime_bound(value) -> Optional[str]:
    """Validate a datetime bound value. Returns the string if valid, None otherwise."""
    from datetime import datetime as _dt
    if isinstance(value, str):
        try:
            _dt.strptime(value, "%Y-%m-%d %H:%M:%S")
            return value
        except ValueError:
            return None
    return None


def _is_valid_py_identifier(name: str) -> bool:
    """An entity/field name must be a valid Python identifier (and not a keyword): the
    codegen uses entity names verbatim as class/type names (e.g. MemoryRepo[Name]) and
    field names as attributes, so a name with a space ('PromoC ampaign') or other illegal
    character produces a server that won't import (SyntaxError)."""
    import keyword
    return bool(name) and name.isidentifier() and not keyword.iskeyword(name)


def _entity_spec_to_entity_def(spec: EntitySpec) -> Optional[EntityDef]:
    # Reject an entity whose name can't be a Python class identifier — the GT server
    # would otherwise fail to import. Caller returns None → the change is re-sampled.
    if not _is_valid_py_identifier(spec.name):
        logger.warning(f"Invalid entity name '{spec.name}' (not a Python identifier), skipping")
        return None
    fields = {"id": FieldDef(name="id", type="string", primary=True)}
    for fs in spec.fields:
        if fs.name == "id":
            continue
        # _field_spec_to_field_def rejects invalid field names (and types/bounds).
        field_def = _field_spec_to_field_def(fs)
        if field_def is not None:
            fields[fs.name] = field_def
    return EntityDef(name=spec.name, fields=fields)


def _analytics_spec_to_endpoint(spec: AnalyticsSpec, ir: IR) -> AnalyticsEndpoint:
    entity_lower = spec.entity_name.lower()
    op = spec.operation
    if op == "count":
        path = f"/analytics/{entity_lower}/count"
        expr = "count($)"
        returns = "int"
    else:
        field_name = spec.field_name
        path = f"/analytics/{entity_lower}/{field_name}/{op}"
        expr = f"{op}(map($, .{field_name}))"
        if op == "avg":
            returns = "float"
        else:
            # Use the field's actual type — sum/max/min of floats returns float
            entity = ir.entities.get(spec.entity_name)
            field_def = entity.fields.get(field_name) if entity else None
            returns = field_def.type if field_def and isinstance(field_def.type, str) else "int"
    return AnalyticsEndpoint(
        path=path, method="GET", scope=ScopeAll(entity=spec.entity_name),
        params=[], returns=returns, expr_src=expr,
    )


def change_item_to_change_spec(item: ChangeItem, current_ir: IR) -> Optional[ChangeSpec]:
    """Convert a single ChangeItem to a ChangeSpec. Returns None if invalid."""
    match item.type:
        case "add_entity":
            if item.entity is None:
                return None
            entity_def = _entity_spec_to_entity_def(item.entity)
            if entity_def is None:
                return None
            return AddEntity(entity=entity_def)

        case "delete_entity":
            if item.entity_name is None or item.entity_name not in current_ir.entities:
                return None
            if len(current_ir.entities) <= 1:
                return None
            return DeleteEntity(entity_name=item.entity_name)

        case "add_field":
            if item.target_entity is None or item.field is None:
                return None
            if item.target_entity not in current_ir.entities:
                return None
            field_def = _field_spec_to_field_def(item.field)
            if field_def is None:
                return None
            return AddField(entity_name=item.target_entity, field=field_def)

        case "add_ref_field":
            if item.ref_field is None:
                return None
            rf = item.ref_field
            if rf.owner_entity not in current_ir.entities:
                return None
            if rf.target_entity not in current_ir.entities:
                return None
            if rf.owner_entity == rf.target_entity:
                return None
            if not _is_valid_py_identifier(rf.field_name):
                return None
            owner = current_ir.entities[rf.owner_entity]
            if rf.field_name in owner.fields:
                return None
            # Check no existing ref to same target
            for f in owner.fields.values():
                if isinstance(f.type, RefType) and f.type.entity == rf.target_entity:
                    return None
            return AddField(
                entity_name=rf.owner_entity,
                field=FieldDef(
                    name=rf.field_name,
                    type=RefType(entity=rf.target_entity, nullable=True),
                    required=False, nullable=True,
                ),
            )

        case "add_list_ref_field":
            if item.ref_field is None:
                return None
            rf = item.ref_field
            if rf.owner_entity not in current_ir.entities:
                return None
            if rf.target_entity not in current_ir.entities:
                return None
            if rf.owner_entity == rf.target_entity:
                return None
            if not _is_valid_py_identifier(rf.field_name):
                return None
            owner = current_ir.entities[rf.owner_entity]
            if rf.field_name in owner.fields:
                return None
            for f in owner.fields.values():
                if (isinstance(f.type, ListType)
                    and isinstance(f.type.of, RefType)
                    and f.type.of.entity == rf.target_entity):
                    return None
            return AddField(
                entity_name=rf.owner_entity,
                field=FieldDef(
                    name=rf.field_name,
                    type=ListType(of=RefType(entity=rf.target_entity, nullable=False)),
                    required=False,
                ),
            )

        case "delete_field":
            if item.target_entity is None or item.field_name is None:
                return None
            if item.target_entity not in current_ir.entities:
                return None
            entity = current_ir.entities[item.target_entity]
            if item.field_name not in entity.fields or item.field_name == "id":
                return None
            non_id = [n for n in entity.fields if n != "id"]
            if len(non_id) < 2:
                return None
            return DeleteField(entity_name=item.target_entity, field_name=item.field_name)

        case "rename_entity":
            if item.entity_name is None or item.new_entity_name is None:
                return None
            if item.entity_name not in current_ir.entities:
                return None
            if item.new_entity_name in current_ir.entities:
                return None
            if not _is_valid_py_identifier(item.new_entity_name):
                return None
            # Reject capitalization-only renames that produce identical URL paths
            if item.entity_name.lower() == item.new_entity_name.lower():
                return None
            return RenameEntity(old_name=item.entity_name, new_name=item.new_entity_name)

        case "rename_field":
            if item.target_entity is None or item.field_name is None or item.new_field_name is None:
                return None
            if item.target_entity not in current_ir.entities:
                return None
            entity = current_ir.entities[item.target_entity]
            if item.field_name not in entity.fields or item.field_name == "id":
                return None
            if item.new_field_name in entity.fields:
                return None
            if not _is_valid_py_identifier(item.new_field_name):
                return None
            return RenameField(
                entity_name=item.target_entity,
                old_field=item.field_name,
                new_field=item.new_field_name,
            )

        case "add_operation" | "add_analytics":
            if item.analytics is None:
                return None
            analytics = item.analytics
            if analytics.operation not in ("count", "sum", "avg", "max", "min"):
                return None
            if analytics.entity_name not in current_ir.entities:
                return None
            if analytics.operation != "count":
                # Only count aggregates the whole entity. Every other operation needs a field.
                if not analytics.field_name:
                    return None
                entity = current_ir.entities[analytics.entity_name]
                if analytics.field_name not in entity.fields:
                    return None
                field = entity.fields[analytics.field_name]
                if field.type not in ("int", "float"):
                    return None
            endpoint = _analytics_spec_to_endpoint(analytics, current_ir)
            if any(ep.path == endpoint.path for ep in current_ir.analytics):
                return None
            return AddFunction(endpoint=endpoint)

        case "delete_operation" | "delete_analytics":
            if item.analytics_path is None:
                return None
            if not any(ep.path == item.analytics_path for ep in current_ir.analytics):
                return None
            return DeleteFunction(endpoint_path=item.analytics_path)

        case "change_constraint" | "value_constraint_change":
            if item.target_entity is None or item.field_name is None:
                return None
            if item.field_name == "id":
                return None
            if all(v is None for v in [item.new_min_len, item.new_max_len, item.new_minimum, item.new_maximum]):
                return None
            if item.target_entity not in current_ir.entities:
                return None
            entity = current_ir.entities[item.target_entity]
            if item.field_name not in entity.fields:
                return None
            field = entity.fields[item.field_name]
            # Reject constraint changes on enum fields (numeric/length bounds are
            # incoherent on an enum). Returning None drops this change; the sampler
            # re-samples a different change type on retry.
            if isinstance(field.type, str) and field.type in current_ir.enums:
                return None
            new_minimum = item.new_minimum
            new_maximum = item.new_maximum
            if field.type in ("int", "float"):
                if new_minimum is None and new_maximum is None:
                    return None
                # new_minimum/new_maximum are typed Optional[float], so pydantic stores
                # an integer bound as a float. Cast back to int for int fields so the YAML
                # and generated test data stay integral (see _field_spec_to_field_def).
                if field.type == "int":
                    if new_minimum is not None:
                        new_minimum = int(new_minimum)
                    if new_maximum is not None:
                        new_maximum = int(new_maximum)
            elif field.type == "string":
                if item.new_min_len is None and item.new_max_len is None:
                    return None
            elif field.type == "bool":
                return None
            # Validate consistency
            if new_minimum is not None and new_maximum is not None:
                if new_minimum > new_maximum:
                    return None
            if item.new_min_len is not None and item.new_max_len is not None:
                if item.new_min_len > item.new_max_len:
                    return None
            return ChangeValueConstraint(
                entity_name=item.target_entity,
                field_name=item.field_name,
                new_min_len=item.new_min_len,
                new_max_len=item.new_max_len,
                new_minimum=new_minimum,
                new_maximum=new_maximum,
            )

        case "add_enum_field":
            if item.target_entity is None or item.field_name is None:
                return None
            if item.target_entity not in current_ir.entities:
                return None
            if not _is_valid_py_identifier(item.field_name):
                return None
            entity = current_ir.entities[item.target_entity]
            if item.field_name in entity.fields:
                return None
            # Build enum name: use provided or generate from entity + field.
            # enum_name becomes a Python class name (`class {enum_name}(str, Enum)`),
            # so it must be a valid identifier or the server won't import.
            enum_name = item.enum_name or f"{item.target_entity}{item.field_name.title().replace('_', '')}"
            if not _is_valid_py_identifier(enum_name):
                return None
            values = item.enum_values or ["active", "inactive"]
            if len(values) < 2:
                return None
            if len(set(values)) != len(values):
                return None  # duplicate enum values are incoherent
            default_value = values[0]
            return AddEnumField(
                entity_name=item.target_entity,
                field_name=item.field_name,
                enum_name=enum_name,
                default_value=default_value,
                initial_values=tuple(values),
            )

        case "add_enum_value":
            enum_name = item.enum_name
            new_value = item.enum_value
            if enum_name is None or new_value is None:
                return None
            if enum_name not in current_ir.enums:
                return None
            if new_value in current_ir.enums[enum_name].values:
                return None
            return AddEnumValue(enum_name=enum_name, new_value=new_value)

        case "add_action":
            if item.action is None:
                return None
            a = item.action
            # action_name becomes a Python def name in codegen (f"{name}_{entity}");
            # a space or other illegal char -> SyntaxError -> server won't import.
            if not _is_valid_py_identifier(a.action_name):
                return None
            if a.entity_name not in current_ir.entities:
                return None
            # Verify the status_field is an enum field
            entity = current_ir.entities[a.entity_name]
            if a.status_field not in entity.fields:
                return None
            field_type = entity.fields[a.status_field].type
            if not isinstance(field_type, str) or field_type not in current_ir.enums:
                return None
            enum_values = current_ir.enums[field_type].values
            # Validate from_values and target_value
            if not a.from_values or not a.target_value:
                return None
            for v in a.from_values:
                if v not in enum_values:
                    return None
            if a.target_value not in enum_values:
                return None
            if a.target_value in a.from_values:
                return None
            # Check action name doesn't already exist
            action_key = f"{a.entity_name}.{a.action_name}"
            if action_key in current_ir.actions:
                return None
            action_def = ActionDef(
                entity=a.entity_name,
                name=a.action_name,
                status_field=a.status_field,
                from_values=tuple(a.from_values),
                target_value=a.target_value,
            )
            return AddAction(action=action_def)

        case "remove_action":
            entity_name = item.target_entity or item.entity_name
            if entity_name is None or item.action_name is None:
                return None
            action_key = f"{entity_name}.{item.action_name}"
            if action_key not in current_ir.actions:
                return None
            return RemoveAction(entity_name=entity_name, action_name=item.action_name)

        case "add_condition":
            entity_name = item.target_entity or item.entity_name
            if entity_name is None or item.action_name is None or item.condition is None:
                return None
            action_key = f"{entity_name}.{item.action_name}"
            if action_key not in current_ir.actions:
                return None
            entity = current_ir.entities.get(entity_name)
            if entity is None:
                return None

            condition = _parse_condition_spec(item.condition, entity, current_ir)
            if condition is None:
                return None

            return AddConditionToAction(
                entity_name=entity_name,
                action_name=item.action_name,
                condition=condition,
            )

        case "modify_condition":
            entity_name = item.target_entity or item.entity_name
            if entity_name is None or item.action_name is None:
                return None
            if item.condition_index is None or item.condition is None:
                return None
            action_key = f"{entity_name}.{item.action_name}"
            if action_key not in current_ir.actions:
                return None
            action = current_ir.actions[action_key]
            if item.condition_index < 0 or item.condition_index >= len(action.conditions):
                return None
            entity = current_ir.entities.get(entity_name)
            if entity is None:
                return None

            new_condition = _parse_condition_spec(item.condition, entity, current_ir)
            if new_condition is None:
                return None

            return ModifyCondition(
                entity_name=entity_name,
                action_name=item.action_name,
                condition_index=item.condition_index,
                new_condition=new_condition,
            )

        case "remove_condition":
            entity_name = item.target_entity or item.entity_name
            if entity_name is None or item.action_name is None or item.condition_index is None:
                return None
            action_key = f"{entity_name}.{item.action_name}"
            if action_key not in current_ir.actions:
                return None
            action = current_ir.actions[action_key]
            if item.condition_index < 0 or item.condition_index >= len(action.conditions):
                return None
            return RemoveConditionFromAction(
                entity_name=entity_name,
                action_name=item.action_name,
                condition_index=item.condition_index,
            )

        case "add_effect":
            entity_name = item.target_entity or item.entity_name
            if entity_name is None or item.action_name is None or item.effect is None:
                return None
            action_key = f"{entity_name}.{item.action_name}"
            if action_key not in current_ir.actions:
                return None
            action = current_ir.actions[action_key]
            entity = current_ir.entities.get(entity_name)
            if entity is None:
                return None
            eff = item.effect

            # For cross-entity/for-each, validation uses ref_field not field_name
            if eff.effect_type in ("cross_entity", "for_each"):
                # Delegate all validation to _effect_spec_to_effect
                # which checks ref_field, target_entity_field, etc.
                field_def = FieldDef(name="_dummy", type="string")  # placeholder
                effect = _effect_spec_to_effect(eff, field_def, entity=entity, ir=current_ir)
            else:
                # Validate field exists, isn't primary, isn't the status field
                if eff.field_name not in entity.fields:
                    return None
                if entity.fields[eff.field_name].primary:
                    return None
                if eff.field_name == action.status_field:
                    return None
                # Check not already targeted by existing effects
                for existing_eff in action.effects:
                    if isinstance(existing_eff, (SetField, IncrementField)):
                        if existing_eff.field_name == eff.field_name:
                            return None
                field_def = entity.fields[eff.field_name]
                effect = _effect_spec_to_effect(eff, field_def, entity=entity, ir=current_ir)
            if effect is None:
                return None
            # The same-field check above misses cross-entity and for-each effects.
            # An exact duplicate would double the change the description promises.
            if effect in action.effects:
                return None
            return AddEffectChange(
                entity_name=entity_name,
                action_name=item.action_name,
                effect=effect,
            )

        case "remove_effect":
            entity_name = item.target_entity or item.entity_name
            if entity_name is None or item.action_name is None or item.effect_index is None:
                return None
            action_key = f"{entity_name}.{item.action_name}"
            if action_key not in current_ir.actions:
                return None
            action = current_ir.actions[action_key]
            if item.effect_index < 0 or item.effect_index >= len(action.effects):
                return None
            return RemoveEffectChange(
                entity_name=entity_name,
                action_name=item.action_name,
                effect=action.effects[item.effect_index],
            )

    # Unrecognized change type: drop it (the model occasionally returns more changes
    # than requested types, or an out-of-vocabulary type). The caller filters None and
    # re-samples, rather than aborting the whole batch.
    logger.warning(f"Unrecognized change type, skipping: {item.type}")
    return None


def _parse_condition_spec(spec: ConditionSpec, entity: EntityDef, ir: IR):
    """Convert a ConditionSpec pydantic model to a Condition AST node.

    Returns None if the spec is invalid.
    """
    op_map = {
        ">": CompOp.GT, ">=": CompOp.GTE,
        "<": CompOp.LT, "<=": CompOp.LTE,
        "==": CompOp.EQ, "!=": CompOp.NEQ,
    }

    ctype = spec.condition_type

    if ctype == "aggregate":
        if spec.aggregate_func not in ("count", "sum"):
            return None
        if spec.list_field not in entity.fields:
            return None
        field_def = entity.fields[spec.list_field]
        if not isinstance(field_def.type, ListType) or not isinstance(field_def.type.of, RefType):
            return None
        ref_entity_name = field_def.type.of.entity

        if spec.aggregate_func == "count":
            comp_op = op_map.get(spec.operator)
            if comp_op is None:
                return None
            try:
                count_val = int(spec.value)
            except (ValueError, TypeError):
                return None
            # A count is always >= 0, and satisfying/violating the guard means creating
            # up to `count_val` prerequisite entities per test. Reject thresholds that are
            # negative (impossible or tautological), zero (trivial), or so large they
            # would demand an absurd number of prereqs. Keep in step with the random
            # sampler, which only emits count thresholds in 1..3.
            if count_val < 1 or count_val > _MAX_COUNT_THRESHOLD:
                return None
            return Comparison(
                left=Aggregate(func="count", list_field=spec.list_field, ref_entity=ref_entity_name),
                op=comp_op,
                right=Literal(value=count_val),
            )
        else:  # sum
            ref_entity = ir.entities.get(ref_entity_name)
            if ref_entity is None or spec.aggregate_value_field not in ref_entity.fields:
                return None
            vf_def = ref_entity.fields[spec.aggregate_value_field]
            if vf_def.type not in ("int", "float"):
                return None
            comp_op = op_map.get(spec.operator)
            if comp_op is None:
                return None
            sum_val = spec.value
            if vf_def.type == "int":
                sum_val = int(sum_val)
            # Test generation creates at most _SUM_PREREQ_ITEMS prereq entities, so the
            # largest achievable sum is that many items at the value field's maximum. A
            # GT/GTE threshold above what those items can reach is unsatisfiable; a
            # non-positive GT/GTE/EQ threshold is trivial/tautological for a
            # non-negative-bounded field. Reject both so the guard is always testable.
            if vf_def.maximum is not None:
                max_sum = vf_def.maximum * _SUM_PREREQ_ITEMS
                if comp_op == CompOp.GT and sum_val >= max_sum:
                    return None  # need sum > sum_val, but sum can't exceed max_sum
                if comp_op == CompOp.GTE and sum_val > max_sum:
                    return None  # need sum >= sum_val, but sum can't reach it
            if comp_op in (CompOp.GT, CompOp.GTE, CompOp.EQ) and sum_val <= 0:
                return None
            return Comparison(
                left=Aggregate(func="sum", list_field=spec.list_field, ref_entity=ref_entity_name,
                               value_field=spec.aggregate_value_field),
                op=comp_op,
                right=Literal(value=sum_val),
            )

    elif ctype == "anyall":
        if spec.quantifier not in ("any", "all"):
            return None
        if spec.list_field not in entity.fields:
            return None
        field_def = entity.fields[spec.list_field]
        if not isinstance(field_def.type, ListType) or not isinstance(field_def.type.of, RefType):
            return None
        ref_entity_name = field_def.type.of.entity
        ref_entity = ir.entities.get(ref_entity_name)
        if ref_entity is None:
            return None
        # Build sub-condition on the referenced entity
        if spec.sub_field_name not in ref_entity.fields:
            return None
        sub_field_def = ref_entity.fields[spec.sub_field_name]
        if sub_field_def.type not in ("int", "float"):
            return None
        comp_op = op_map.get(spec.operator)
        if comp_op is None:
            return None
        threshold = spec.value
        try:
            if sub_field_def.type == "int":
                threshold = int(threshold)
            else:
                threshold = float(threshold)
        except (ValueError, TypeError):
            return None
        sub_cond = Comparison(
            left=FieldRef(path=["this", spec.sub_field_name]),
            op=comp_op,
            right=Literal(value=threshold),
        )
        return AnyAll(
            quantifier=spec.quantifier,
            list_field=spec.list_field,
            ref_entity=ref_entity_name,
            sub_condition=sub_cond,
        )

    else:  # "simple" or default
        if spec.field_name not in entity.fields:
            return None
        field_def = entity.fields[spec.field_name]
        if field_def.type not in ("int", "float"):
            return None
        comp_op = op_map.get(spec.operator)
        if comp_op is None:
            return None
        threshold = spec.value
        try:
            if field_def.type == "int":
                threshold = int(threshold)
            else:
                threshold = float(threshold)
        except (ValueError, TypeError):
            return None
        return Comparison(
            left=FieldRef(path=["this", spec.field_name]),
            op=comp_op,
            right=Literal(value=threshold),
        )


_MISLEADING_BARE_KEYWORDS = frozenset({
    "now", "today", "current", "timestamp", "datetime", "date", "time",
    "uuid", "random", "auto", "null", "none", "undefined", "default",
})


def _is_misleading_string_value(value: str) -> bool:
    """Reject strings that look like function calls or datetime-like keywords."""
    if re.fullmatch(r'[\w.]+\(.*\)', value):
        return True
    return value.lower() in _MISLEADING_BARE_KEYWORDS


def _coerce_literal_value(value, field_type: str):
    """Coerce an LLM-supplied SetField literal to the field's Python type.

    Raises ValueError/TypeError on values that can't be coerced (caller treats that
    as "resample this effect"). datetime values are validated against the canonical
    format and kept as strings.
    """
    if field_type == "int":
        return int(value)
    if field_type == "float":
        return float(value)
    if field_type == "bool":
        return bool(value)
    if field_type == "datetime":
        from datetime import datetime as _dt
        _dt.strptime(str(value), "%Y-%m-%d %H:%M:%S")  # validate format
        return str(value)
    return value


def _clamp_literal_to_bounds(value, field_def: FieldDef):
    """Clamp a numeric SetField literal into the field's [minimum, maximum] bounds.

    The GT bounds-guards SetField effects (same-entity and cross-entity/for-each) and
    409s the action if a literal is out of range, which would fail the action's own
    happy-path test. Clamping at sampling time keeps the effect satisfiable. Non-numeric
    fields are returned unchanged.
    """
    if field_def.type not in ("int", "float"):
        return value
    if field_def.minimum is not None and value < field_def.minimum:
        value = int(field_def.minimum) if field_def.type == "int" else field_def.minimum
    if field_def.maximum is not None and value > field_def.maximum:
        value = int(field_def.maximum) if field_def.type == "int" else field_def.maximum
    return value


def _effect_spec_to_effect(spec: "EffectSpec", field_def: FieldDef, entity: EntityDef = None, ir: IR = None):
    """Convert an EffectSpec pydantic model to an action_model Effect."""
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import CrossEntityEffect, ForEachEffect

    if spec.effect_type == "increment":
        if field_def.type not in ("int", "float"):
            return None
        try:
            amount = int(spec.value) if field_def.type == "int" else float(spec.value)
        except (ValueError, TypeError):
            return None  # LLM returned non-numeric value (e.g. ArithExpr string)
        amount = clamp_increment_amount(amount, field_def)
        if amount == 0:
            return None  # nothing left to increment after clamping to the field range
        return IncrementField(field_name=spec.field_name, amount=amount)

    if spec.effect_type == "set":
        # Check if it's an arithmetic expression (contains "this.")
        if isinstance(spec.value, str) and "this." in spec.value:
            if not validate_arith_expr(spec.value):
                return None
            arith = ArithExpr(src=spec.value)
            # Every this.<field> must be an existing numeric field on the entity.
            # Otherwise the server raises AttributeError (500) and test-assertion eval
            # crashes when computing the expected value.
            if entity is not None:
                for ref in arith.field_refs():
                    ref_def = entity.fields.get(ref)
                    if ref_def is None or ref_def.type not in ("int", "float"):
                        return None
            return SetField(field_name=spec.field_name, value=arith)
        # Literal value
        value = spec.value
        # Reject function-call-looking strings and datetime-like keywords
        if isinstance(value, str) and _is_misleading_string_value(value):
            return None
        try:
            value = _coerce_literal_value(value, field_def.type)
        except (ValueError, TypeError):
            return None
        value = _clamp_literal_to_bounds(value, field_def)
        return SetField(field_name=spec.field_name, value=Literal(value=value))

    if spec.effect_type in ("cross_entity", "for_each") and entity and ir:
        ref_field_name = spec.ref_field
        if not ref_field_name or ref_field_name not in entity.fields:
            return None

        ref_field_def = entity.fields[ref_field_name]

        # Determine the referenced entity
        if spec.effect_type == "cross_entity":
            if not isinstance(ref_field_def.type, RefType):
                return None
            ref_entity_name = ref_field_def.type.entity
        else:  # for_each
            if not (isinstance(ref_field_def.type, ListType) and isinstance(ref_field_def.type.of, RefType)):
                return None
            ref_entity_name = ref_field_def.type.of.entity

        ref_entity = ir.entities.get(ref_entity_name)
        if not ref_entity or spec.target_entity_field not in ref_entity.fields:
            return None

        target_fdef = ref_entity.fields[spec.target_entity_field]

        # Field references in cross-entity target_value are rejected. Tests would treat
        # them as literal strings, such as 'this.work_date'.
        if isinstance(spec.target_value, str) and "this." in spec.target_value:
            return None

        # Build inner effect (only simple literals, no ArithExpr for cross-entity)
        try:
            if spec.target_effect_type == "increment":
                if target_fdef.type not in ("int", "float"):
                    return None
                amount = int(spec.target_value) if target_fdef.type == "int" else float(spec.target_value)
                amount = clamp_increment_amount(amount, target_fdef)
                if amount == 0:
                    return None  # nothing left to increment after clamping
                inner = IncrementField(field_name=spec.target_entity_field, amount=amount)
            else:  # "set"
                value = spec.target_value
                # Reject function-call-looking strings and datetime-like keywords
                if isinstance(value, str) and _is_misleading_string_value(value):
                    return None
                value = _coerce_literal_value(value, target_fdef.type)
                value = _clamp_literal_to_bounds(value, target_fdef)
                inner = SetField(field_name=spec.target_entity_field, value=Literal(value=value))
        except (ValueError, TypeError):
            return None

        if spec.effect_type == "cross_entity":
            return CrossEntityEffect(ref_field=ref_field_name, ref_entity=ref_entity_name, effect=inner)
        else:
            return ForEachEffect(list_field=ref_field_name, ref_entity=ref_entity_name, effect=inner)

    return None


def change_output_to_change_specs(
    output: ChangeOutput,
    current_ir: IR,
    existing_specs: Optional[List[ChangeSpec]] = None,
) -> List[ChangeSpec]:
    """Convert LLM change output to list of ChangeSpecs, skipping invalid ones.

    Validates each change against the incrementally-updated IR so that e.g.
    a rename_entity followed by a constraint_change on the old name is rejected.
    """
    accepted = list(existing_specs) if existing_specs else []
    new_specs = []
    # Replay already-accepted specs so evolving_ir reflects renames/deletes
    # from previous retry rounds — prevents validating against stale IR.
    evolving_ir = current_ir
    for prev_cs in accepted:
        try:
            from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
            dep_graph = DepBuilder().build(evolving_ir)
            apply_result = prev_cs.apply(evolving_ir, dep_graph)
            evolving_ir = apply_result.new_ir
        except (KeyError, AssertionError, AttributeError, ValueError):
            pass  # skip if replay fails (shouldn't happen)
    for item in output.changes:
        cs = change_item_to_change_spec(item, evolving_ir)
        if cs is None:
            logger.warning(f"Filtered out invalid change: type={item.type}")
            continue
        if check_conflicts(cs, accepted):
            logger.warning(f"Filtered out conflicting change: type={item.type}")
            continue
        # Apply to get the updated IR for subsequent validations
        try:
            from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
            dep_graph = DepBuilder().build(evolving_ir)
            apply_result = cs.apply(evolving_ir, dep_graph)
        except (KeyError, AssertionError, AttributeError, ValueError) as e:
            logger.warning(f"Filtered out change that failed to apply: type={item.type} ({e})")
            continue
        evolving_ir = apply_result.new_ir
        accepted.append(cs)
        new_specs.append(cs)
    return new_specs


# ---------------------------------------------------------------------------
# Domain topics
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _load_domain_topics() -> tuple:
    topics_file = Path(__file__).parent / "domain_topics.txt"
    return tuple(
        line.strip() for line in topics_file.read_text().splitlines()
        if line.strip()
    )


def _sample_topic(rng) -> str:
    topics = _load_domain_topics()
    if rng is not None:
        idx = rng.integers(0, len(topics))
        return topics[idx]
    import random
    return random.choice(topics)


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

INITIAL_SPEC_SYSTEM_PROMPT = """\
You are designing REST API specifications for a coding benchmark. \
Your goal is to create realistic, coherent API designs that would be \
challenging but fair for a developer to implement.

Guidelines:
- Design the API for the specific domain described in the prompt
- Use meaningful, descriptive names for entities and fields
- Include appropriate constraints (string lengths, numeric ranges)
- Keep it focused: {num_entities} entities with 2-5 fields each
- Add {num_analytics} analytics endpoints that compute useful aggregations
- Field types must be one of: string, int, float, bool, datetime
- datetime fields store values in YYYY-MM-DD hh:mm:ss format (e.g., "2024-03-15 14:30:00"). \
Use datetime for date/time fields instead of string
- Entity names must be PascalCase (e.g., TaskItem, not task_item)
- Field names must be snake_case (e.g., due_date, not dueDate)
- Do NOT name a plain numeric/string field with an `_id`, `_ref`, `_fk`, or `_uuid` \
suffix. Those names are reserved for reference fields (which point at another entity). \
A standalone scalar should have a descriptive name (e.g., sku, external_code, \
legacy_number) — never user_id, order_id, etc.
- IMPORTANT: Each entity MUST have at least one enum_field (e.g., status, priority, \
category) with 3-4 realistic values. Enum names must be PascalCase prefixed by entity \
name (e.g., OrderStatus, TaskPriority). The first value in the list is the default.
"""

# Per-change-type instructions for the LLM.
# Used to build a focused prompt when we've already sampled the type.
CHANGE_TYPE_INSTRUCTIONS = {
    "add_entity": (
        'Add a new entity that fits the domain. Set "entity" with an EntitySpec '
        "(name in PascalCase, 2-5 fields with realistic names/types/constraints). "
        "Do NOT duplicate existing entity names."
    ),
    "delete_entity": (
        'Delete an existing entity. Set "entity_name" to one of the current entities. '
        "Pick one that makes sense to remove (e.g., less central). "
        "There must be at least 2 entities for deletion to be valid."
    ),
    "add_field": (
        'Add a primitive field to an existing entity. Set "target_entity" and "field" '
        "(FieldSpec with name, type from string/int/float/bool/datetime, and constraints). "
        "Pick a field that makes sense for the entity's domain. "
        "Use datetime type for date/time fields (format: YYYY-MM-DD hh:mm:ss). "
        "Do NOT use an `_id`/`_ref`/`_fk`/`_uuid` suffix on a plain scalar field — "
        "those names are reserved for reference fields."
    ),
    "add_ref_field": (
        "Add a single reference field from one entity to another. "
        'Set "ref_field" with owner_entity, target_entity (must differ), and field_name. '
        "The field name should describe the relationship (e.g., 'author' for a ref to User). "
        "Don't add a ref if one already exists between these entities."
    ),
    "add_list_ref_field": (
        "Add a list reference field (one-to-many) from one entity to another. "
        'Set "ref_field" with owner_entity, target_entity (must differ), and field_name. '
        "Use a plural name (e.g., 'comments' for a list ref to Comment). "
        "Don't add a list ref if one already exists between these entities."
    ),
    "delete_field": (
        'Delete a field from an entity. Set "target_entity" and "field_name". '
        "Never delete 'id'. The entity must keep at least 1 non-id field."
    ),
    "rename_entity": (
        'Rename an entity. Set "entity_name" (current name) and "new_entity_name" (PascalCase). '
        "The new name must not already exist."
    ),
    "rename_field": (
        'Rename a field. Set "target_entity", "field_name" (current), and "new_field_name" (snake_case). '
        "Never rename 'id'. New name must not already exist on the entity."
    ),
    "add_operation": (
        'Add an analytics endpoint. Set "analytics" with entity_name, operation '
        "(count/sum/avg/max/min), and field_name (for non-count, must be int/float). "
        "Don't duplicate existing analytics paths."
    ),
    "delete_operation": (
        'Delete an analytics endpoint. Set "analytics_path" to the full path '
        '(e.g., "/analytics/order/total/sum"). Must be an existing endpoint.'
    ),
    "value_constraint_change": (
        'Modify constraints on a field. Set "target_entity" and "field_name". '
        "For string fields: set new_min_len/new_max_len. "
        "For int/float fields: set new_minimum/new_maximum. "
        "Don't mix string and numeric constraints."
    ),
    "add_enum_field": (
        'Add an enum-typed field to an entity. Set "target_entity", "field_name" (snake_case), '
        '"enum_name" (PascalCase, prefixed by entity name, e.g., "OrderStatus"), '
        'and "enum_values" (list of snake_case values, first is default). '
        "Example: entity=Order, field=status, enum_name=OrderStatus, enum_values=[pending, active, completed]."
    ),
    "add_enum_value": (
        'Add a new value to an existing enum. Set "enum_name" to an existing enum '
        'and "enum_value" to the new value (snake_case). The value must not already exist.'
    ),
    "add_action": (
        'Add a status-transition action to an entity with an enum field. '
        'Set "action" with entity_name, action_name (snake_case verb like "approve", "archive"), '
        "status_field (the enum field to transition), from_values (valid current values), "
        "and target_value (new value). from_values and target_value must be existing enum values, "
        "and target_value must not appear in from_values."
    ),
    "remove_action": (
        'Remove an action from an entity. Set "target_entity" and "action_name". '
        "Must be an existing action."
    ),
    "add_condition": (
        'Add a guard condition to an existing action. Set "target_entity", "action_name", '
        'and "condition". Three condition types are supported:\n'
        '1. Simple: condition_type="simple", field_name (numeric), operator, value.\n'
        '2. Aggregate: condition_type="aggregate", aggregate_func ("count" or "sum"), '
        'list_field (a list reference field on the entity), operator, value. '
        'For sum: also set aggregate_value_field (numeric field on the referenced entity).\n'
        '3. AnyAll: condition_type="anyall", quantifier ("any" or "all"), '
        'list_field, sub_field_name (numeric field on referenced entity), operator, value.'
    ),
    "modify_condition": (
        'Modify an existing guard condition on an action. Set "target_entity", "action_name", '
        '"condition_index" (0-based index of the condition to replace), and "condition" with '
        'the new condition spec. See add_condition for condition types.'
    ),
    "remove_condition": (
        'Remove a guard condition from an action. Set "target_entity", "action_name", '
        'and "condition_index" (0-based index). The action must have conditions.'
    ),
    "add_effect": (
        'Add a side effect to an action. Set "target_entity", "action_name", '
        'and "effect" with field_name, effect_type ("set", "increment", "cross_entity", or "for_each"), and value. '
        "For 'increment': value is the amount (int or float, can be negative). "
        "For 'set': value is a literal (int, float, string, bool) or an arithmetic expression "
        'using "this.field" references (e.g., "this.price * this.quantity"). '
        "For 'cross_entity': set ref_field (a single-ref field), target_entity_field, target_effect_type, target_value. "
        "For 'for_each': set ref_field (a list-ref field), target_entity_field, target_effect_type, target_value. "
        "Don't target the status field or fields that already have effects on this action. "
        "String values must be plain literal strings — never use function-like or "
        "dynamic-looking values such as 'now', 'today', 'timestamp', 'uuid', "
        "'now()', 'datetime.now()', etc. Use concrete static values instead."
    ),
    "remove_effect": (
        'Remove a side effect from an action. Set "target_entity", "action_name", '
        'and "effect_index" (0-based index). The action must have effects.'
    ),
}

STRUCTURED_CHANGE_SYSTEM_PROMPT = """\
You are evolving a REST API specification. You will be given the current spec \
and a list of specific change types to fill in. For each change type, provide \
realistic details that fit the domain.

Guidelines:
- Entity names must be PascalCase, field names must be snake_case
- Field types must be one of: string, int, float, bool, datetime
- datetime fields store values in YYYY-MM-DD hh:mm:ss format (e.g., "2024-03-15 14:30:00"). \
Use datetime for date/time fields instead of string
- Only reference entities and fields that exist in the current spec
- Make changes realistic (like real-world API evolution)
- Return exactly one ChangeItem per requested change type, in the same order
- All string values in effects must be plain static literals (e.g., "archived", \
"none", "completed") — never use dynamic/function-like values such as "now", \
"today", "timestamp", "uuid()", "datetime.now()", etc.
"""


# ---------------------------------------------------------------------------
# AI Functions
# ---------------------------------------------------------------------------

@ai_function
def _generate_initial_spec(
    num_entities: int, num_analytics: int, domain_topic: str
) -> InitialSpecOutput:
    return f"""\
Design a REST API for the following domain: {domain_topic}

The API should have {num_entities} entities and {num_analytics} analytics endpoints.
Create realistic entities with meaningful field names and types that fit this domain.
Each entity should have 2-5 fields (an 'id' field will be added automatically, don't include it).
Each entity MUST have at least one enum_field (e.g., status, priority, category) with 3-4 values.
"""


@ai_function
def _generate_structured_changes(
    current_spec_description: str,
    change_instructions: str,
) -> ChangeOutput:
    return f"""\
Here is the current API specification:

{current_spec_description}

Generate the following changes. For each one, fill in the required fields:

{change_instructions}

Return one ChangeItem per requested change, in the same order. \
Make sure all entity and field references match what currently exists in the spec.
"""


# Apply system prompts
_generate_initial_spec = _generate_initial_spec.replace(
    system_prompt=INITIAL_SPEC_SYSTEM_PROMPT
)
_generate_structured_changes = _generate_structured_changes.replace(
    system_prompt=STRUCTURED_CHANGE_SYSTEM_PROMPT,
)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_initial_spec(output: InitialSpecOutput) -> Optional[str]:
    if not output.entities:
        return "No entities provided"
    seen_names = set()
    for entity in output.entities:
        if entity.name in seen_names:
            return f"Duplicate entity name: {entity.name}"
        seen_names.add(entity.name)
        if not entity.fields:
            return f"Entity {entity.name} has no fields"
        seen_fields = set()
        for field in entity.fields:
            if field.name in seen_fields:
                return f"Duplicate field name {field.name} in entity {entity.name}"
            seen_fields.add(field.name)
            normalized_type = _TYPE_NORMALIZE.get(field.type, field.type)
            if normalized_type not in _VALID_FIELD_TYPES:
                return f"Invalid field type '{field.type}' for {entity.name}.{field.name}"
            if _is_misleading_scalar_name(field.name, normalized_type):
                return (
                    f"Scalar field {entity.name}.{field.name} (type {normalized_type}) "
                    f"has a reference-implying name; rename it without an _id/_ref/_fk/_uuid suffix"
                )
    # Map entity name -> {field_name: normalized_type} for analytics validation below.
    entity_field_types = {}
    for entity in output.entities:
        field_types = {}
        for field in entity.fields:
            field_types[field.name] = _TYPE_NORMALIZE.get(field.type, field.type)
        for ef in entity.enum_fields:
            field_types[ef.field_name] = ef.enum_name  # enum-typed
        entity_field_types[entity.name] = field_types
        for ef in entity.enum_fields:
            if len(ef.values) < 2:
                return f"Enum {ef.enum_name} on {entity.name} needs at least 2 values"
            if len(set(ef.values)) != len(ef.values):
                return f"Enum {ef.enum_name} on {entity.name} has duplicate values"
            if ef.default_value not in ef.values:
                return f"Enum {ef.enum_name} default '{ef.default_value}' not in values"
    for analytics in output.analytics:
        if analytics.entity_name not in seen_names:
            return f"Analytics references unknown entity: {analytics.entity_name}"
        if analytics.operation not in ("count", "sum", "avg", "max", "min"):
            return f"Invalid analytics operation: {analytics.operation}"
        if analytics.operation != "count":
            if not analytics.field_name:
                return f"Analytics {analytics.operation} requires field_name"
            # sum/avg/max/min must target a numeric field that exists on the entity
            field_types = entity_field_types[analytics.entity_name]
            ftype = field_types.get(analytics.field_name)
            if ftype is None:
                return (
                    f"Analytics {analytics.operation} on {analytics.entity_name} "
                    f"references unknown field '{analytics.field_name}'"
                )
            if ftype not in ("int", "float"):
                return (
                    f"Analytics {analytics.operation} on "
                    f"{analytics.entity_name}.{analytics.field_name} requires a numeric "
                    f"field, got '{ftype}'"
                )
    return None


def spec_output_to_ir(output: InitialSpecOutput) -> IR:
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import EnumType

    entities = {}
    enums = {}

    for es in output.entities:
        entity_def = _entity_spec_to_entity_def(es)
        if entity_def is None:
            continue  # invalid entity name — drop it (validate_initial_spec re-samples)
        # Add enum fields
        new_fields = dict(entity_def.fields)
        for ef in es.enum_fields:
            if ef.field_name in new_fields:
                continue  # skip if conflicts with a regular field
            if not _is_valid_py_identifier(ef.field_name):
                continue  # invalid enum field name — skip
            if not _is_valid_py_identifier(ef.enum_name):
                continue  # enum_name becomes a class name — must be a valid identifier
            values = list(ef.values)
            default = ef.default_value if ef.default_value in values else values[0]
            enums[ef.enum_name] = EnumType(name=ef.enum_name, values=values)
            new_fields[ef.field_name] = FieldDef(
                name=ef.field_name,
                type=ef.enum_name,
                required=True,
                default=default,
            )
        entities[entity_def.name] = EntityDef(name=entity_def.name, fields=new_fields)

    # Build a partial IR so _analytics_spec_to_endpoint can look up field types
    partial_ir = IR(
        schema_version="1.0",
        name=output.system_description[:60].replace(" ", "-").lower(),
        enums=enums,
        entities=entities,
        analytics=[],
    )
    analytics = [_analytics_spec_to_endpoint(ans, partial_ir) for ans in output.analytics]
    return IR(
        schema_version="1.0",
        name=partial_ir.name,
        enums=enums,
        entities=entities,
        analytics=analytics,
    )


# ---------------------------------------------------------------------------
# LLMSpecSampler
# ---------------------------------------------------------------------------

class LLMSpecSampler(SpecSampler):
    """Samples initial specs using an LLM."""

    def __init__(
        self,
        num_entities: int = 2,
        num_analytics: int = 2,
        model_id: Optional[str] = None,
        topic: Optional[str] = None,
    ):
        self.num_entities = num_entities
        self.num_analytics = num_analytics
        self.model_id = model_id
        self.topic = topic

    def sample(self, scenario_id: int, scenario_dir, rng) -> IR:
        topic = self.topic if self.topic else _sample_topic(rng)
        logger.info(f"LLM generating initial spec for scenario {scenario_id}, topic: {topic}")

        kwargs = {}
        if self.model_id:
            kwargs["model"] = BedrockModel(model_id=self.model_id)

        gen_fn = _generate_initial_spec.replace(
            system_prompt=INITIAL_SPEC_SYSTEM_PROMPT.format(
                num_entities=self.num_entities,
                num_analytics=self.num_analytics,
            ),
            **kwargs,
        )

        max_retries = 3
        for attempt in range(max_retries):
            output = gen_fn(
                num_entities=self.num_entities,
                num_analytics=self.num_analytics,
                domain_topic=topic,
            )
            error = validate_initial_spec(output)
            if error is None:
                break
            logger.warning(f"LLM spec validation failed (attempt {attempt + 1}): {error}")
            if attempt == max_retries - 1:
                raise ValueError(f"LLM failed to generate valid spec after {max_retries} attempts: {error}")

        ir = spec_output_to_ir(output)
        logger.info(
            f"LLM generated spec: {len(ir.entities)} entities, "
            f"{len(ir.analytics)} analytics ({output.system_description})"
        )
        return ir


# ---------------------------------------------------------------------------
# LLMChangeSampler — structured: we pick types, LLM fills details
# ---------------------------------------------------------------------------

class LLMChangeSampler(ChangeSampler):
    """Samples changes using an LLM with controlled type distribution.

    Change types are sampled from a categorical distribution (same weights as
    the programmatic ChangeGenerator). The LLM then fills in realistic details
    for each pre-selected type. This prevents LLM bias toward certain change
    types (e.g., always adding, never deleting or adding references).
    """

    def __init__(
        self,
        model_id: Optional[str] = None,
        change_weights: Optional[Dict[str, float]] = None,
    ):
        self.model_id = model_id
        # Merge user overrides with defaults
        weights = dict(DEFAULT_CHANGE_WEIGHTS)
        if change_weights:
            for k, v in change_weights.items():
                if k in weights:
                    weights[k] = v
        self.change_weights = weights

    def _sample_change_types(self, rng, n: int, spec: IR) -> List[str]:
        """Sample n change types from the categorical distribution.

        Filters out impossible types given the current IR state (e.g., can't
        delete_entity if only 1 entity, can't add_ref if < 2 entities).
        """
        rng = ensure_rng(rng)

        # Build feasible weights based on current spec
        feasible = dict(self.change_weights)
        n_entities = len(spec.entities)
        n_analytics = len(spec.analytics)

        if n_entities <= 1:
            feasible["delete_entity"] = 0
        if n_entities < 2:
            feasible["add_ref_field"] = 0
            feasible["add_list_ref_field"] = 0
        if n_analytics == 0:
            feasible["delete_operation"] = 0

        # Check if any constrainable fields exist (int, float, or string)
        has_constrainable = False
        for entity in spec.entities.values():
            for f in entity.fields.values():
                if f.primary:
                    continue
                if f.type in ("int", "float", "string"):
                    has_constrainable = True
                    break
            if has_constrainable:
                break
        if not has_constrainable:
            feasible["value_constraint_change"] = 0

        # Phase 2 feasibility checks
        has_enums = bool(spec.enums)
        has_actions = bool(spec.actions)
        has_enum_fields = any(
            isinstance(f.type, str) and f.type in spec.enums
            for entity in spec.entities.values()
            for f in entity.fields.values()
        )

        if not has_enums:
            feasible["add_enum_value"] = 0
        if not has_enum_fields:
            # Need at least one enum field to add actions
            feasible["add_action"] = 0
        if not has_actions:
            feasible["remove_action"] = 0
            feasible["add_condition"] = 0
            feasible["modify_condition"] = 0
            feasible["remove_condition"] = 0
            feasible["add_effect"] = 0
            feasible["remove_effect"] = 0
        else:
            # remove/modify_condition only if some action has conditions
            if not any(a.conditions for a in spec.actions.values()):
                feasible["remove_condition"] = 0
                feasible["modify_condition"] = 0
            # remove_effect only if some action has effects
            if not any(a.effects for a in spec.actions.values()):
                feasible["remove_effect"] = 0

        names = sorted(feasible.keys())
        raw = np.array([feasible[n_] for n_ in names])
        total = raw.sum()
        if total == 0:
            # Fallback: allow everything
            raw = np.ones(len(names))
        probs = raw / raw.sum()
        return [str(rng.choice(names, p=probs)) for _ in range(n)]

    def _get_entity_summary(self, spec: IR) -> str:
        from staminabench.benchmarks.restful_server_generation.schema_gen.ir.action_model import (
            effect_to_nl, condition_to_nl,
        )
        lines = ["Current entities and fields:"]
        for name, entity in spec.entities.items():
            field_parts = []
            for f in entity.fields.values():
                if f.name == "id":
                    continue
                if isinstance(f.type, RefType):
                    field_parts.append(f"{f.name} (ref -> {f.type.entity})")
                elif isinstance(f.type, ListType) and isinstance(f.type.of, RefType):
                    field_parts.append(f"{f.name} (list ref -> {f.type.of.entity})")
                else:
                    field_parts.append(f"{f.name} ({f.type})")
            lines.append(f"  - {name}: {', '.join(field_parts)}")

        if spec.enums:
            lines.append("Current enums:")
            for enum_name, enum_def in spec.enums.items():
                lines.append(f"  - {enum_name}: [{', '.join(enum_def.values)}]")

        analytics = [ep.path for ep in spec.analytics]
        if analytics:
            lines.append(f"Current analytics: {', '.join(analytics)}")

        if spec.actions:
            lines.append("Current actions:")
            for key, action in spec.actions.items():
                from_str = ", ".join(action.from_values)
                desc = f"  - {key}: {action.status_field} [{from_str}] -> {action.target_value}"
                if action.conditions:
                    cond_strs = [condition_to_nl(c, action.entity) for c in action.conditions]
                    desc += f" (conditions: {'; '.join(cond_strs)})"
                if action.effects:
                    eff_strs = [effect_to_nl(e) for e in action.effects]
                    desc += f" (effects: {'; '.join(eff_strs)})"
                lines.append(desc)

        return "\n".join(lines)

    def _build_change_instructions(self, change_types: List[str]) -> str:
        """Build numbered instructions for each sampled change type."""
        parts = []
        for i, ct in enumerate(change_types, 1):
            instruction = CHANGE_TYPE_INSTRUCTIONS.get(ct, f"Generate a {ct} change.")
            parts.append(f"{i}. **{ct}**: {instruction}")
        return "\n".join(parts)

    def sample(self, spec: IR, rng, n_changes: int = 1) -> Change:
        from staminabench.benchmarks.restful_server_generation.describe_schema import describe_schema

        # Step 1: Sample change types from our distribution (filtered by what's feasible)
        change_types = self._sample_change_types(rng, n_changes, spec)
        logger.info(f"Sampled change types: {change_types}")

        # Step 2: Build prompt with type-specific instructions
        spec_description = describe_schema(spec)
        entity_summary = self._get_entity_summary(spec)
        change_instructions = self._build_change_instructions(change_types)

        kwargs = {}
        if self.model_id:
            kwargs["model"] = BedrockModel(model_id=self.model_id)

        # Step 3: Ask LLM to fill in details
        all_change_specs: List[ChangeSpec] = []
        max_rounds = 10

        for round_idx in range(max_rounds):
            n_missing = n_changes - len(all_change_specs)
            if n_missing <= 0:
                break

            # Re-sample types for missing slots (original types may be structurally conflicting)
            if round_idx == 0:
                remaining_types = change_types
            else:
                remaining_types = self._sample_change_types(rng, n_missing, spec)
                logger.warning(
                    f"round {round_idx + 1}, re-sampled {n_missing} new types: {remaining_types}"
                )

            instructions = self._build_change_instructions(remaining_types)

            change_fn = _generate_structured_changes.replace(
                system_prompt=STRUCTURED_CHANGE_SYSTEM_PROMPT + "\n\n" + entity_summary,
                **kwargs,
            )
            output = change_fn(
                current_spec_description=spec_description,
                change_instructions=instructions,
            )

            # Override each ChangeItem's type with our sampled type
            # (in case the LLM changed it)
            for j, item in enumerate(output.changes):
                if j < len(remaining_types):
                    item.type = remaining_types[j]

            new_specs = change_output_to_change_specs(
                output, spec, existing_specs=all_change_specs,
            )
            all_change_specs.extend(new_specs)

            if len(all_change_specs) >= n_changes:
                break

            # Missing slots are re-sampled fresh at the top of the next round
            # (round_idx > 0 branch) rather than retrying the same failing types.
            logger.warning(
                f"Have {len(all_change_specs)}/{n_changes} valid changes after "
                f"round {round_idx + 1}; re-sampling for the next round"
            )

        if not all_change_specs:
            raise ValueError("LLM failed to produce any valid changes after retries")

        if len(all_change_specs) < n_changes:
            raise ValueError(
                f"LLM produced only {len(all_change_specs)}/{n_changes} valid changes after retries"
            )

        all_change_specs = all_change_specs[:n_changes]
        # Generate NL descriptions against intermediate IRs so that each
        # change's description reflects the IR state it was generated against.
        from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
        descriptions = []
        evolving_ir = spec
        dep_builder = DepBuilder()
        for cs in all_change_specs:
            descriptions.append(cs.natural_language_desc(ir=evolving_ir))
            graph = dep_builder.build(evolving_ir)
            evolving_ir = cs.apply(evolving_ir, graph).new_ir
        logger.info(f"LLM generated {len(all_change_specs)} changes: {'; '.join(descriptions)}")

        return Change(data=RESTChangeBundle(specs=all_change_specs), descriptions=descriptions)
