from typing import Dict, Any, List
from .model import *
from .action_model import (
    ActionDef, Condition, Comparison, IsNull, IsNotNull, And, AnyAll,
    FieldRef, Literal, Aggregate, CompOp, ArithExpr,
    SetField, IncrementField, CrossEntityEffect, ForEachEffect,
)


def parse_type(type_str: str, enums: Dict[str, EnumType], entities) -> TypeRef:
    if type_str.endswith("?"):
        base_type = parse_type(type_str[:-1], enums, entities)
        if isinstance(base_type, str) and base_type in entities:
            return RefType(entity=base_type, nullable=True)
        elif isinstance(base_type, RefType):
            return RefType(entity=base_type.entity, nullable=True)
        return base_type

    if type_str.startswith("List[") and type_str.endswith("]"):
        inner_type = type_str[5:-1]
        return ListType(of=parse_type(inner_type, enums, entities))

    if type_str in ["bool", "int", "float", "string", "datetime"]:
        return type_str

    if type_str in enums:
        return type_str

    if type_str in entities:
        return RefType(entity=type_str)

    if "." in type_str:  # User.id
        entity_name = type_str.split(".")[0]
        return RefType(entity=entity_name)

    return type_str


def build_ir(yaml_data: Dict[str, Any]) -> IR:
    # Parse enums
    enums = {}
    for name, enum_data in yaml_data.get("types", {}).items():
        if enum_data.get("kind") == "enum":
            enums[name] = EnumType(name=name, values=enum_data["values"])

    # Parse entities
    # First pass: collect all entity names
    entity_names = set(yaml_data.get("entities", {}).keys())

    # Second pass: parse entities with all entity names available
    entities = {}
    for name, entity_data in yaml_data.get("entities", {}).items():
        fields = {}
        for field_name, field_data in entity_data["fields"].items():
            type_ref = parse_type(field_data["type"], enums, entity_names)

            relation = None
            if "relation" in field_data:
                rel_data = field_data["relation"]
                relation = RelationMeta(
                    kind=rel_data["kind"],
                    inverse=rel_data.get("inverse"),
                    on_delete=rel_data.get("on_delete", "restrict"),
                )

            fields[field_name] = FieldDef(
                name=field_name,
                type=type_ref,
                primary=field_data.get("primary", False),
                required=field_data.get("required", True),
                nullable=field_data.get("nullable", False),
                min_len=field_data.get("min_len"),
                max_len=field_data.get("max_len"),
                minimum=field_data.get("minimum"),
                maximum=field_data.get("maximum"),
                default=field_data.get("default"),
                relation=relation,
            )

        entities[name] = EntityDef(name=name, fields=fields)

    # Parse analytics endpoints
    analytics = []
    for endpoint_data in yaml_data.get("analytics", []):
        scope_data = endpoint_data["scope"]
        if scope_data.startswith("all(") and scope_data.endswith(")"):
            entity_name = scope_data[4:-1]
            scope = ScopeAll(entity=entity_name)
        elif scope_data.startswith("entity(") and scope_data.endswith(")"):
            entity_name = scope_data[7:-1]
            scope = ScopeEntity(entity=entity_name)
        else:
            raise ValueError(f"Invalid scope: {scope_data}")

        params = []
        for param_name, param_data in endpoint_data.get("params", {}).items():
            param_type = parse_type(param_data["type"], enums, entities)
            params.append(ParamDef(name=param_name, type=param_type))

        returns = parse_type(endpoint_data["returns"], enums, entities)

        analytics.append(
            AnalyticsEndpoint(
                path=endpoint_data["path"],
                method=endpoint_data["method"],
                scope=scope,
                params=params,
                returns=returns,
                expr_src=endpoint_data["expr"],
                path_params=endpoint_data.get("path_params", []),
            )
        )

    # Parse actions
    actions = {}
    for action_data in yaml_data.get("actions", []):
        conditions = tuple(
            _parse_condition(c) for c in action_data.get("conditions", [])
        )
        effects = tuple(
            _parse_effect(e) for e in action_data.get("effects", [])
        )
        action_def = ActionDef(
            entity=action_data["entity"],
            name=action_data["name"],
            status_field=action_data["status_field"],
            from_values=tuple(action_data["from_values"]),
            target_value=action_data["target_value"],
            conditions=conditions,
            effects=effects,
        )
        key = f"{action_def.entity}.{action_def.name}"
        actions[key] = action_def

    return IR(
        schema_version=yaml_data["schema"],
        name=yaml_data["name"],
        enums=enums,
        entities=entities,
        analytics=analytics,
        actions=actions,
    )


def _parse_expr(data) -> "Expr":
    """Parse an expression from YAML data."""
    if isinstance(data, dict):
        if "aggregate" in data:
            return Aggregate(
                func=data["aggregate"],
                list_field=data["list_field"],
                ref_entity=data["ref_entity"],
                value_field=data.get("value_field", ""),
            )
    if isinstance(data, str) and "." in data and data.startswith("this"):
        return FieldRef(path=data.split("."))
    # It's a literal value
    return Literal(value=data)


def _parse_condition(data: Dict[str, Any]) -> Condition:
    """Parse a condition from YAML data."""
    ctype = data["type"]
    if ctype == "comparison":
        return Comparison(
            left=_parse_expr(data["left"]),
            op=CompOp(data["op"]),
            right=_parse_expr(data["right"]),
        )
    elif ctype == "is_null":
        return IsNull(expr=_parse_expr(data["expr"]))
    elif ctype == "is_not_null":
        return IsNotNull(expr=_parse_expr(data["expr"]))
    elif ctype == "and":
        return And(conditions=tuple(_parse_condition(c) for c in data["conditions"]))
    elif ctype == "any_all":
        return AnyAll(
            quantifier=data["quantifier"],
            list_field=data["list_field"],
            ref_entity=data["ref_entity"],
            sub_condition=_parse_condition(data["sub_condition"]),
        )
    raise ValueError(f"Unknown condition type: {ctype}")


def _parse_effect(data: Dict[str, Any]):
    """Parse an effect from YAML data."""
    etype = data["type"]
    if etype == "set_field":
        value = _parse_expr(data["value"])
        # Handle arith_expr dict
        if isinstance(data["value"], dict) and "arith_expr" in data["value"]:
            value = ArithExpr(src=data["value"]["arith_expr"])
        return SetField(field_name=data["field_name"], value=value)
    elif etype == "increment_field":
        return IncrementField(field_name=data["field_name"], amount=data["amount"])
    elif etype == "cross_entity":
        return CrossEntityEffect(
            ref_field=data["ref_field"],
            ref_entity=data["ref_entity"],
            effect=_parse_effect(data["effect"]),
        )
    elif etype == "for_each":
        return ForEachEffect(
            list_field=data["list_field"],
            ref_entity=data["ref_entity"],
            effect=_parse_effect(data["effect"]),
        )
    raise ValueError(f"Unknown effect type: {etype}")
