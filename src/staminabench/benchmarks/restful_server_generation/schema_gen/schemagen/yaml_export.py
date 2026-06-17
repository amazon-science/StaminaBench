"""Convert IR to YAML schema format"""

from typing import Dict, Any
import numpy as np
from ..ir.model import IR, FieldDef, RefType, ListType, ScopeAll, ScopeEntity
from ..ir.action_model import (
    ActionDef, Condition, Comparison, IsNull, IsNotNull, And, AnyAll,
    FieldRef, Literal, ArithExpr, Aggregate, CompOp,
    Effect, SetField, IncrementField, CrossEntityEffect, ForEachEffect,
)


def _to_native(obj):
    """Recursively coerce numpy scalars to native Python types.

    Sampling uses numpy RNGs, and a numpy str/int/bool scalar that slips into the IR
    serializes as a `!!python/object/apply:numpy...` YAML tag that can't be reloaded.
    This is the single serialization boundary, so sanitize everything here.
    """
    if isinstance(obj, dict):
        return {_to_native(k): _to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_native(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


def ir_to_yaml_dict(ir: IR) -> Dict[str, Any]:
    """Convert IR to YAML dictionary format"""
    schema = {
        "schema": ir.schema_version,
        "name": ir.name,
        "defaults": {"id_type": "string", "crud": True},
    }

    # Convert enums
    if ir.enums:
        types = {}
        for enum_name, enum_def in ir.enums.items():
            types[enum_name] = {"kind": "enum", "values": enum_def.values}
        schema["types"] = types

    # Convert entities (sort for deterministic YAML output)
    entities = {}
    for entity_name, entity_def in sorted(ir.entities.items()):
        entity_dict = {"fields": {}}

        for field_name, field_def in sorted(entity_def.fields.items()):
            field_dict = convert_field_to_yaml(field_def)
            entity_dict["fields"][field_name] = field_dict

        entities[entity_name] = entity_dict

    schema["entities"] = entities

    # Convert analytics endpoints
    if ir.analytics:
        analytics = []
        for endpoint in ir.analytics:
            endpoint_dict = {
                "path": endpoint.path,
                "method": endpoint.method,
                "scope": convert_scope_to_yaml(endpoint.scope),
                "returns": convert_type_to_yaml(endpoint.returns),
                "expr": endpoint.expr_src,
            }
            analytics.append(endpoint_dict)
        schema["analytics"] = analytics

    # Convert actions
    if ir.actions:
        actions = []
        for key, action_def in sorted(ir.actions.items()):
            action_dict = {
                "entity": action_def.entity,
                "name": action_def.name,
                "status_field": action_def.status_field,
                "from_values": list(action_def.from_values),
                "target_value": action_def.target_value,
            }
            if action_def.conditions:
                action_dict["conditions"] = [
                    _condition_to_yaml(c) for c in action_def.conditions
                ]
            if action_def.effects:
                action_dict["effects"] = [
                    _effect_to_yaml(e) for e in action_def.effects
                ]
            actions.append(action_dict)
        schema["actions"] = actions

    return _to_native(schema)


def convert_field_to_yaml(field_def: FieldDef) -> Dict[str, Any]:
    """Convert FieldDef to YAML field format"""
    field_dict = {"type": convert_type_to_yaml(field_def.type)}

    if field_def.primary:
        field_dict["primary"] = True
    field_dict["required"] = field_def.required
    field_dict["nullable"] = field_def.nullable
    if field_def.min_len is not None:
        field_dict["min_len"] = field_def.min_len
    if field_def.max_len is not None:
        field_dict["max_len"] = field_def.max_len
    if field_def.minimum is not None:
        field_dict["minimum"] = field_def.minimum
    if field_def.maximum is not None:
        field_dict["maximum"] = field_def.maximum
    if field_def.default is not None:
        field_dict["default"] = field_def.default
    if field_def.relation is not None:
        field_dict["relation"] = {
            "kind": field_def.relation.kind,
            "inverse": field_def.relation.inverse,
            "on_delete": field_def.relation.on_delete,
        }

    return field_dict


def convert_type_to_yaml(type_ref) -> str:
    """Convert TypeRef to YAML type string"""
    if isinstance(type_ref, str):
        return type_ref
    elif isinstance(type_ref, RefType):
        if type_ref.nullable:
            return f"{type_ref.entity}?"
        else:
            return type_ref.entity
    elif isinstance(type_ref, ListType):
        inner_type = convert_type_to_yaml(type_ref.of)
        return f"List[{inner_type}]"
    else:
        return str(type_ref)


def convert_scope_to_yaml(scope) -> str:
    """Convert Scope to YAML scope string"""
    if isinstance(scope, (ScopeAll, ScopeEntity)):
        return f"all({scope.entity})"
    else:
        return str(scope)


def _expr_to_yaml(expr) -> Any:
    if isinstance(expr, FieldRef):
        return ".".join(expr.path)
    elif isinstance(expr, Literal):
        return expr.value
    elif isinstance(expr, ArithExpr):
        return {"arith_expr": expr.src}
    elif isinstance(expr, Aggregate):
        d = {"aggregate": expr.func, "list_field": expr.list_field, "ref_entity": expr.ref_entity}
        if expr.value_field:
            d["value_field"] = expr.value_field
        return d
    raise ValueError(f"Unknown expr type: {type(expr)}")


def _condition_to_yaml(cond: Condition) -> Dict[str, Any]:
    if isinstance(cond, Comparison):
        return {
            "type": "comparison",
            "left": _expr_to_yaml(cond.left),
            "op": cond.op.value,
            "right": _expr_to_yaml(cond.right),
        }
    elif isinstance(cond, IsNull):
        return {"type": "is_null", "expr": _expr_to_yaml(cond.expr)}
    elif isinstance(cond, IsNotNull):
        return {"type": "is_not_null", "expr": _expr_to_yaml(cond.expr)}
    elif isinstance(cond, And):
        return {"type": "and", "conditions": [_condition_to_yaml(c) for c in cond.conditions]}
    elif isinstance(cond, AnyAll):
        return {
            "type": "any_all",
            "quantifier": cond.quantifier,
            "list_field": cond.list_field,
            "ref_entity": cond.ref_entity,
            "sub_condition": _condition_to_yaml(cond.sub_condition),
        }
    raise ValueError(f"Unknown condition type: {type(cond)}")


def _effect_to_yaml(effect: Effect) -> Dict[str, Any]:
    if isinstance(effect, SetField):
        return {
            "type": "set_field",
            "field_name": effect.field_name,
            "value": _expr_to_yaml(effect.value),
        }
    elif isinstance(effect, IncrementField):
        return {
            "type": "increment_field",
            "field_name": effect.field_name,
            "amount": effect.amount,
        }
    elif isinstance(effect, CrossEntityEffect):
        return {
            "type": "cross_entity",
            "ref_field": effect.ref_field,
            "ref_entity": effect.ref_entity,
            "effect": _effect_to_yaml(effect.effect),
        }
    elif isinstance(effect, ForEachEffect):
        return {
            "type": "for_each",
            "list_field": effect.list_field,
            "ref_entity": effect.ref_entity,
            "effect": _effect_to_yaml(effect.effect),
        }
    raise ValueError(f"Unknown effect type: {type(effect)}")
