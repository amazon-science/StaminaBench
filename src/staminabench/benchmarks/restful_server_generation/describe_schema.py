#!/usr/bin/env python3
import argparse
import sys
from typing import Dict, Any, Union
from pathlib import Path


def describe_field_type(field_def: Dict[str, Any]) -> str:
    """Convert field definition to natural language with constraints"""
    field_type = field_def.get("type", "unknown")
    constraints = []

    if field_type == "string":
        base_desc = "string"
        if field_def.get("max_len"):
            constraints.append(f"max length {field_def['max_len']} inclusive")
        if field_def.get("min_len"):
            constraints.append(f"min length {field_def['min_len']} inclusive")
    elif field_type == "int":
        base_desc = "integer"
        minimum = field_def.get("minimum")
        maximum = field_def.get("maximum")
        if minimum is not None and maximum is not None:
            constraints.append(f"between {minimum} and {maximum} inclusive")
        elif minimum is not None:
            constraints.append(f"minimum {minimum} inclusive")
        elif maximum is not None:
            constraints.append(f"maximum {maximum} inclusive")
    elif field_type == "float":
        base_desc = "float"
        minimum = field_def.get("minimum")
        maximum = field_def.get("maximum")
        if minimum is not None and maximum is not None:
            constraints.append(f"between {minimum} and {maximum} inclusive")
        elif minimum is not None:
            constraints.append(f"minimum {minimum} inclusive")
        elif maximum is not None:
            constraints.append(f"maximum {maximum} inclusive")
    elif field_type == "datetime":
        base_desc = "datetime in YYYY-MM-DD hh:mm:ss format"
        minimum = field_def.get("minimum")
        maximum = field_def.get("maximum")
        if minimum is not None and maximum is not None:
            constraints.append(f"between {minimum} and {maximum} inclusive")
        elif minimum is not None:
            constraints.append(f"after {minimum} inclusive")
        elif maximum is not None:
            constraints.append(f"before {maximum} inclusive")
    elif field_type == "bool":
        base_desc = "boolean"
    elif field_type.startswith("List[") and field_type.endswith("]"):
        entity_type = field_type[5:-1]  # Extract entity from List[Entity]
        base_desc = f"list of references to the {entity_type} entities"
    elif field_type.endswith("?"):
        entity_type = field_type[:-1]  # Remove the ?
        base_desc = f"single reference to {entity_type} entity, nullable"
    elif field_def.get("relation"):
        # Non-nullable single reference (no ? suffix)
        base_desc = f"single reference to {field_type} entity, non-nullable"
    else:
        # Likely an enum type name
        base_desc = f"{field_type} enum"

    # Combine base description with constraints
    if constraints:
        result = f"{base_desc} ({', '.join(constraints)})"
    else:
        result = base_desc

    # Add required/nullable modifiers
    modifiers = []
    required = field_def.get("required", True)
    nullable = field_def.get("nullable", False)

    if not required:
        modifiers.append("optional")
    else:
        modifiers.append("required")

    # Add nullable/non-nullable modifier for non-reference types (references already mention it in type)
    is_reference = field_type.endswith("?") or field_type.startswith("List[") or field_def.get("relation")
    if not is_reference:
        if nullable:
            modifiers.append("nullable")
        else:
            modifiers.append("non-nullable")

    if modifiers:
        result = f"{', '.join(modifiers)} {result}"

    # Add default value if present
    default = field_def.get("default")
    if default is not None:
        result += f', default "{default}"'

    return result


def describe_operation_scope(scope: str) -> str:
    """Convert operation scope to natural language"""
    if scope.startswith("all(") and scope.endswith(")"):
        entity = scope[4:-1]
        return f"goes over all possible {entity.lower()} entities in the data"
    elif scope.startswith("entity(") and scope.endswith(")"):
        entity = scope[7:-1]
        return f"operates on a specific {entity.lower()} entity"
    return scope


def describe_operation_expr(expr: str) -> str:
    """Convert operation expression to natural language."""
    if expr == "count($)":
        return "and counts them"
    elif expr.startswith("avg(map($, ."):
        field = expr.split(".")[1].split(")")[0]
        return f"and calculates their average {field}"
    elif expr.startswith("sum(map($, ."):
        field = expr.split(".")[1].split(")")[0]
        return f"and sums their {field}"
    elif expr.startswith("max(map($, ."):
        field = expr.split(".")[1].split(")")[0]
        return f"and finds the maximum {field}"
    elif expr.startswith("min(map($, ."):
        field = expr.split(".")[1].split(")")[0]
        return f"and finds the minimum {field}"
    return f"performs: {expr}"


def _describe_expr(expr) -> str:
    """Format a serialized expression for NL description."""
    if isinstance(expr, str) and expr.startswith("this."):
        return expr  # keep "this." prefix to distinguish field refs from literals
    elif isinstance(expr, dict) and "aggregate" in expr:
        func = expr["aggregate"]
        lf = expr.get("list_field", "")
        vf = expr.get("value_field", "")
        if func == "count":
            return f"count({lf})"
        return f"{func}({lf}.{vf})"
    elif isinstance(expr, str):
        return f'"{expr}"'
    return str(expr)


def _describe_condition(cond: dict, entity_lower: str) -> str:
    """Convert a serialized condition to natural language."""
    ctype = cond.get("type", "")
    if ctype == "comparison":
        left_str = _describe_expr(cond.get("left", ""))
        op = cond.get("op", "")
        right_str = _describe_expr(cond.get("right", ""))
        return f"{left_str} {op} {right_str}"
    elif ctype == "is_null":
        expr_str = _describe_expr(cond.get("expr", ""))
        return f"{expr_str} is null"
    elif ctype == "is_not_null":
        expr_str = _describe_expr(cond.get("expr", ""))
        return f"{expr_str} is not null"
    elif ctype == "and":
        parts = [_describe_condition(c, entity_lower) for c in cond.get("conditions", [])]
        return " AND ".join(parts)
    elif ctype == "any_all":
        quantifier = cond.get("quantifier", "any")
        list_field = cond.get("list_field", "")
        sub_desc = _describe_condition(cond.get("sub_condition", {}), entity_lower)
        return f"{quantifier} item in {list_field} satisfies: {sub_desc}"
    return str(cond)


def _describe_inner_effect(eff: dict) -> str:
    """Describe a simple effect (set_field or increment_field) inside a cross-entity/for-each."""
    eff_type = eff.get("type", "")
    if eff_type == "set_field":
        value = eff.get("value", "")
        if isinstance(value, dict) and "arith_expr" in value:
            return f"sets {eff['field_name']} to {value['arith_expr']}"
        return f"sets {eff['field_name']} to {value}"
    elif eff_type == "increment_field":
        amount = eff.get("amount", 0)
        if amount >= 0:
            return f"increments {eff['field_name']} by {amount}"
        return f"decrements {eff['field_name']} by {abs(amount)}"
    return str(eff)


def describe_schema(schema: Union[str, dict, "IR"], output: Union[str, Path, None] = None) -> str:
    """Generate natural language description from schema.

    Args:
        schema: Can be:
            - Path to YAML config file (str)
            - Dictionary with schema data (dict)
            - IR object (IR)
        output: Optional output file path

    Returns:
        str: The generated description as a string
    """
    from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR
    from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_export import ir_to_yaml_dict
    from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_load import load_schema_yaml

    # Convert schema to dictionary
    if isinstance(schema, str):
        # Load from file
        schema_data = load_schema_yaml(schema)
    elif isinstance(schema, IR):
        # Convert IR to dict
        schema_data = ir_to_yaml_dict(schema)
    elif isinstance(schema, dict):
        schema_data = schema
    else:
        raise TypeError(f"schema must be str, dict, or IR, got {type(schema)}")

    # Generate description
    description = generate_description(schema_data)

    # Write to file if output path is provided
    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            f.write(description)

    return description


def generate_description(schema_data: Dict[str, Any]) -> str:
    """Generate natural language description from schema"""
    description = []

    # Header
    description.append("# Specifications\n")

    num_entities = len(schema_data.get("entities", {}))
    num_analytics = len(schema_data.get("analytics", []))

    # Count relationships
    num_relationships = 0
    for entity_data in schema_data.get("entities", {}).values():
        for field_def in entity_data.get("fields", {}).values():
            if field_def.get("relation"):
                num_relationships += 1

    description.append(
        f"The system has {num_entities} entities, {num_relationships} connections (relationships) between entities, and {num_analytics} analytics endpoints.\n"
    )

    # Enum types section
    types = schema_data.get("types", {})
    enum_types = {k: v for k, v in types.items() if v.get("kind") == "enum"}
    if enum_types:
        description.append("# Enum Types\n")
        description.append("Enum values are case-sensitive and must match exactly as listed.\n")
        for enum_name, enum_data in enum_types.items():
            values_str = ", ".join(enum_data["values"])
            description.append(f"- **{enum_name}**: allowed values are {values_str}")
        description.append("")

    # Entities section
    description.append("# Entities\n")

    for entity_name, entity_data in schema_data.get("entities", {}).items():
        entity_lower = entity_name.lower()
        description.append(f"## {entity_name}")
        description.append(f"(/{entity_lower} endpoint)")
        description.append(f"{entity_name} entity has the following fields:")

        for field_name, field_def in entity_data.get("fields", {}).items():
            field_type_desc = describe_field_type(field_def)
            unique_desc = ", unique" if field_def.get("primary") else ""
            description.append(f"- {field_name} of type {field_type_desc}{unique_desc}")

        description.append(
            f"\nWe should be able to access a specific {entity_lower} via GET /{entity_lower}/{{id}} endpoint\n"
        )

    # Analytics section
    if schema_data.get("analytics"):
        description.append("# Analytics Endpoints\n")
        description.append('All analytics endpoints must return a JSON object with a single "result" key, e.g. `{"result": 42}` or `{"result": null}` when there is no data.')
        description.append('When there are no matching entities: count returns 0, sum returns 0, avg/min/max return null.\n')

        for endpoint in schema_data.get("analytics", []):
            path = endpoint.get("path", "")

            # Generate display name from path
            display_name = path.replace("/analytics/", "").replace("/", " ").replace("-", " ")

            description.append(f"## {display_name}")
            description.append(f"`GET {path}` endpoint")

            scope_desc = describe_operation_scope(endpoint.get("scope", ""))
            expr_desc = describe_operation_expr(endpoint.get("expr", ""))

            description.append(f"{scope_desc} {expr_desc}.\n")

    # Actions section
    if schema_data.get("actions"):
        description.append("# Actions\n")
        description.append("Actions are triggered via POST endpoints and transition an entity's enum field between values.\n")

        for action_data in schema_data.get("actions", []):
            entity = action_data.get("entity", "Unknown")
            name = action_data.get("name", "unknown")
            status_field = action_data.get("status_field", "status")
            from_values = action_data.get("from_values", [])
            target_value = action_data.get("target_value", "unknown")

            entity_lower = entity.lower()
            from_str = ", ".join(from_values)

            description.append(f"## {entity}.{name}")
            description.append(f"`POST /{entity_lower}/{{id}}/{name}` endpoint")
            description.append(f"Can be called when the {entity_lower}'s {status_field} is {from_str}.")

            # Describe conditions
            conditions = action_data.get("conditions", [])
            if conditions:
                description.append("Conditions that must be met:")
                for cond in conditions:
                    description.append(f"- {_describe_condition(cond, entity_lower)}")

            # Describe effects
            effects = action_data.get("effects", [])
            effect_parts = [f"sets {status_field} to {target_value}"]
            for eff in effects:
                eff_type = eff.get("type", "")
                if eff_type == "set_field":
                    value = eff['value']
                    # Handle arith_expr values (dict with "arith_expr" key)
                    if isinstance(value, dict) and "arith_expr" in value:
                        effect_parts.append(f"sets {eff['field_name']} to {value['arith_expr']}")
                    else:
                        effect_parts.append(f"sets {eff['field_name']} to {value}")
                elif eff_type == "increment_field":
                    amount = eff["amount"]
                    if amount >= 0:
                        effect_parts.append(f"increments {eff['field_name']} by {amount}")
                    else:
                        effect_parts.append(f"decrements {eff['field_name']} by {abs(amount)}")
                elif eff_type == "cross_entity":
                    inner = eff.get("effect", {})
                    ref_entity = eff.get("ref_entity", "")
                    ref_field = eff.get("ref_field", "")
                    inner_desc = _describe_inner_effect(inner)
                    effect_parts.append(f"on the referenced {ref_entity} (via {ref_field}), {inner_desc}")
                elif eff_type == "for_each":
                    inner = eff.get("effect", {})
                    ref_entity = eff.get("ref_entity", "")
                    list_field = eff.get("list_field", "")
                    inner_desc = _describe_inner_effect(inner)
                    effect_parts.append(f"for each {ref_entity} in {list_field}, {inner_desc}")

            description.append(f"On success, {', '.join(effect_parts)}.")

            entity_fields = schema_data.get("entities", {}).get(entity, {}).get("fields", {})
            has_bounded_numeric_effect = False
            for eff in effects:
                if eff.get("type") not in ("set_field", "increment_field"):
                    continue
                fld = entity_fields.get(eff.get("field_name"), {})
                if fld.get("type") in ("int", "float") and (
                    fld.get("minimum") is not None or fld.get("maximum") is not None
                ):
                    has_bounded_numeric_effect = True
                    break

            # Error responses
            description.append(f"Returns 400 if {status_field} is not one of: {from_str}.")
            if conditions:
                description.append("Returns 409 if any condition is not met.")
            if has_bounded_numeric_effect:
                description.append(
                    "Returns 409 if applying an effect would push a field outside its "
                    "allowed range (minimum/maximum); in that case the action makes no changes."
                )
            description.append("")

    # Validation requirements section
    description.append("# Validation Requirements\n")
    description.append("- Non-nullable fields must reject null values with 400 or 422 status code.")
    description.append("- Required fields must be present in POST requests; omitting them should return 400 or 422.")
    description.append("- Reference fields (single or list) must validate that referenced entity IDs exist. Return 400 or 422 for invalid references.")
    description.append("- List reference fields default to an empty list [] when not provided. They cannot be null.")
    description.append("- Enum fields must only accept the exact values listed (case-sensitive). Return 400 or 422 for invalid values.")
    description.append("- Numeric fields (integer/float) must respect minimum/maximum constraints. Return 400 or 422 for out-of-range values.")
    description.append("- String fields must respect min_length/max_length constraints. Return 400 or 422 for violations.\n")

    # Testing requirements section
    description.append("# Testing Requirements\n")
    description.append("## Reset Endpoint")
    description.append("The system must implement a `POST /reset` endpoint for testing purposes.")
    description.append("This endpoint should reset the database to an empty state, clearing all entities.")
    description.append("The automated test suite relies on this endpoint to ensure test isolation.")
    description.append("Expected response: `{\"status\": \"reset\"}` with status code 200 or 204.\n")

    return "\n".join(description)


def main():
    parser = argparse.ArgumentParser(
        description="Generate natural language description from YAML schema"
    )
    parser.add_argument("--input", required=True, help="Input YAML schema file")
    parser.add_argument("--output", help="Output markdown file (default: stdout)")

    args = parser.parse_args()

    # Generate description
    try:
        description = describe_schema(schema=args.input, output=args.output)

        if args.output:
            print(f"Description written to {args.output}")
        else:
            print(description)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
