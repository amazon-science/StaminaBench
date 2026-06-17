from pathlib import Path
from ..ir.model import *
from ..ir.action_model import (
    ActionDef, condition_to_python_expr, effect_to_python_update,
    cross_entity_effect_check_python, cross_entity_effect_apply_python,
    CrossEntityEffect, ForEachEffect,
    effect_bounds_check_python, field_value_bounds_check_python,
    compose_same_field_value_expr, SetField, IncrementField, ArithExpr,
)


def load_template(template_name: str) -> str:
    template_path = Path(__file__).parent.parent / "templates" / template_name
    return template_path.read_text()


def _enum_member_name(value: str) -> str:
    """Turn an enum *value* into a valid Python identifier for the enum MEMBER name.

    The member name is cosmetic — only the string value is used at runtime (fields are
    typed `EnumName` and compared/serialized by value, never referenced as
    `EnumName.MEMBER`). But it must still be valid Python, so a value like '3d_print'
    (→ '3D_PRINT', an invalid identifier that can't start with a digit) or one with
    punctuation would otherwise produce a SyntaxError and the GT server fails to import.
    Replace any non-alphanumeric run with '_', uppercase, and prefix a leading digit.
    """
    import re
    name = re.sub(r"\W+", "_", value).upper().strip("_")
    if not name:
        name = "VALUE"
    if name[0].isdigit():
        name = f"_{name}"
    return name


_TYPE_MAP = {
    "string": "str",
    "int": "int",
    "integer": "int",
    "float": "float",
    "number": "float",
    "double": "float",
    "bool": "bool",
    "boolean": "bool",
    "datetime": "str",
}


def generate_models(ir: IR) -> str:
    template = load_template("models.py.template")

    # Generate enums
    enums_code = ""
    for enum in ir.enums.values():
        enums_code += f"class {enum.name}(str, Enum):\n"
        for value in enum.values:
            member = _enum_member_name(value)
            enums_code += f"    {member} = '{value}'\n"
        enums_code += "\n"

    # Generate models
    models_code = ""
    for entity in ir.entities.values():
        models_code += f"class {entity.name}(BaseModel):\n"
        for field in entity.fields.values():
            # Determine base type string
            if isinstance(field.type, str):
                if field.type in _TYPE_MAP:
                    base_type = _TYPE_MAP[field.type]
                elif field.type in ir.enums:
                    base_type = field.type
                else:
                    raise ValueError(
                        f"Unknown field type '{field.type}' for {entity.name}.{field.name}. "
                        f"Must be one of {set(_TYPE_MAP.keys())} or a known enum."
                    )
            elif isinstance(field.type, RefType):
                base_type = "str"
            elif isinstance(field.type, ListType):
                base_type = "List[str]"
            else:
                base_type = "str"

            # Check if field should be optional (nullable OR not required)
            is_optional = field.nullable or not field.required or (isinstance(field.type, RefType) and field.type.nullable)
            is_list = isinstance(field.type, ListType)

            # Wrap in Optional if needed
            if is_optional and not is_list:
                type_str = f"Optional[{base_type}]"
            else:
                type_str = base_type

            constraints = []
            # Only apply type-appropriate constraints
            if base_type == "str":
                if field.min_len is not None:
                    constraints.append(f"min_length={field.min_len}")
                if field.max_len is not None:
                    constraints.append(f"max_length={field.max_len}")
            if base_type in ("int", "float"):
                if field.minimum is not None:
                    val = int(field.minimum) if base_type == "int" else field.minimum
                    constraints.append(f"ge={val}")
                if field.maximum is not None:
                    val = int(field.maximum) if base_type == "int" else field.maximum
                    constraints.append(f"le={val}")

            # Determine the default expression. An explicit field.default wins for
            # every type (the test suite generates a default-value test for any
            # non-ref/non-list field with a default — see test_model._gen_default_value_test
            # — and asserts the server fills it). Fall back to None for optional fields
            # and [] for lists. repr() matches how the test renders the expected value.
            if field.default is not None:
                default_repr = repr(field.default)
            elif is_optional:
                default_repr = "None"
            elif is_list:
                default_repr = "[]"
            else:
                default_repr = None  # required field, no default

            # Generate field definition
            if constraints:
                if default_repr is not None:
                    models_code += f"    {field.name}: {type_str} = Field({', '.join(constraints)}, default={default_repr})\n"
                else:
                    models_code += f"    {field.name}: {type_str} = Field({', '.join(constraints)})\n"
            else:
                suffix = f" = {default_repr}" if default_repr is not None else ""
                models_code += f"    {field.name}: {type_str}{suffix}\n"
        models_code += "\n"

    return template.format(enums=enums_code, models=models_code)


def generate_repository(ir: IR) -> str:
    return load_template("repository.py.template")


def generate_app(ir: IR) -> str:
    template = load_template("main.py.template")

    # Generate repository initialization
    repo_init = ""
    for entity in ir.entities.values():
        repo_init += f"repos['{entity.name}'] = MemoryRepo[{entity.name}]()\n"

    # Generate reference metadata initialization
    ref_metadata_init = "\n# Initialize reference metadata\n"
    for entity in ir.entities.values():
        for field_name, field in entity.fields.items():
            if field.primary:
                continue

            # Handle single reference fields
            if isinstance(field.type, RefType):
                on_delete = field.relation.on_delete if field.relation else "restrict"
                nullable = field.nullable or not field.required or field.type.nullable
                ref_metadata_init += f"""reference_metadata.append(ReferenceMetadata(
    source_entity='{entity.name}',
    source_field='{field_name}',
    target_entity='{field.type.entity}',
    is_list=False,
    on_delete='{on_delete}',
    nullable={nullable}
))
"""

            # Handle list reference fields
            elif isinstance(field.type, ListType) and isinstance(field.type.of, RefType):
                on_delete = field.relation.on_delete if field.relation else "restrict"
                ref_metadata_init += f"""reference_metadata.append(ReferenceMetadata(
    source_entity='{entity.name}',
    source_field='{field_name}',
    target_entity='{field.type.of.entity}',
    is_list=True,
    on_delete='{on_delete}',
    nullable=False
))
"""

    # Generate CRUD endpoints
    crud_endpoints = ""
    for entity in ir.entities.values():
        entity_lower = entity.name.lower()

        # Generate reference and datetime validation code for CREATE and UPDATE
        ref_validation = ""
        for field_name, field in entity.fields.items():
            if field.primary:
                continue

            # Validate single reference fields
            if isinstance(field.type, RefType):
                ref_validation += f"""    # Validate {field_name} reference
    if item.{field_name} and not validate_reference('{field.type.entity}', item.{field_name}):
        raise HTTPException(status_code=422, detail="Invalid reference: {field_name}")
"""

            # Validate list reference fields
            elif isinstance(field.type, ListType) and isinstance(field.type.of, RefType):
                ref_validation += f"""    # Validate {field_name} list references
    if item.{field_name}:
        for ref_id in item.{field_name}:
            if not validate_reference('{field.type.of.entity}', ref_id):
                raise HTTPException(status_code=422, detail=f"Invalid reference in {field_name}: {{ref_id}}")
"""

            # Validate datetime fields
            elif field.type == "datetime":
                min_check = ""
                max_check = ""
                if field.minimum is not None:
                    min_check = f"""
        if item.{field_name} < "{field.minimum}":
            raise HTTPException(status_code=422, detail="{field_name} is before minimum {field.minimum}")"""
                if field.maximum is not None:
                    max_check = f"""
        if item.{field_name} > "{field.maximum}":
            raise HTTPException(status_code=422, detail="{field_name} is after maximum {field.maximum}")"""
                ref_validation += f"""    # Validate {field_name} datetime format
    if item.{field_name} is not None:
        try:
            _dt.strptime(item.{field_name}, "%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            raise HTTPException(status_code=422, detail="Invalid datetime format for {field_name}, expected YYYY-MM-DD hh:mm:ss"){min_check}{max_check}
"""

        crud_endpoints += f"""
@app.get("/{entity_lower}", response_model=List[{entity.name}])
def list_{entity_lower}s():
    return repos['{entity.name}'].list()

@app.post("/{entity_lower}", response_model={entity.name})
def create_{entity_lower}(item: {entity.name}):
{ref_validation}    return repos['{entity.name}'].create(item)

@app.get("/{entity_lower}/{{id}}", response_model={entity.name})
def get_{entity_lower}(id: str):
    item = repos['{entity.name}'].get(id)
    if not item:
        raise HTTPException(status_code=404, detail="Not found")
    return item

@app.patch("/{entity_lower}/{{id}}", response_model={entity.name})
def update_{entity_lower}(id: str, item: {entity.name}):
    existing = repos['{entity.name}'].get(id)
    if not existing:
        raise HTTPException(status_code=404, detail="Not found")
{ref_validation}    return repos['{entity.name}'].update(id, item)

@app.delete("/{entity_lower}/{{id}}")
def delete_{entity_lower}(id: str):
    try:
        handle_deletion_integrity('{entity.name}', id)
        repos['{entity.name}'].delete(id)
        return {{"message": "Deleted"}}
    except Exception as e:
        raise HTTPException(status_code=409, detail=str(e))
"""

    # Generate analytics endpoint handlers
    operation_endpoints = ""
    for endpoint in ir.analytics:
        # Generate function name from path: /analytics/tasks/score/sum -> analytics_tasks_score_sum
        func_name = endpoint.path.replace("/", "_").replace("-", "_").strip("_")

        if isinstance(endpoint.scope, ScopeAll):
            if endpoint.expr_src == "count($)":
                operation_endpoints += f"""
@app.{endpoint.method.lower()}("{endpoint.path}")
def {func_name}():
    return {{"result": len(repos['{endpoint.scope.entity}'].list())}}
"""
            elif "avg(map($," in endpoint.expr_src:
                # Extract field name from expression like "avg(map($, .score))"
                field = endpoint.expr_src.split(".")[1].split(")")[0]
                operation_endpoints += f"""
@app.{endpoint.method.lower()}("{endpoint.path}")
def {func_name}():
    items = repos['{endpoint.scope.entity}'].list()
    if not items:
        return {{"result": None}}
    values = [item.{field} for item in items if item.{field} is not None]
    return {{"result": sum(values) / len(values) if values else None}}
"""
            elif "sum(map($," in endpoint.expr_src:
                # Extract field name from expression like "sum(map($, .score))"
                field = endpoint.expr_src.split(".")[1].split(")")[0]
                coerce = "int" if endpoint.returns == "int" else "float"
                operation_endpoints += f"""
@app.{endpoint.method.lower()}("{endpoint.path}")
def {func_name}():
    items = repos['{endpoint.scope.entity}'].list()
    values = [item.{field} for item in items if item.{field} is not None]
    return {{"result": {coerce}(sum(values))}}
"""
            elif "max(map($," in endpoint.expr_src:
                # Extract field name from expression like "max(map($, .score))"
                field = endpoint.expr_src.split(".")[1].split(")")[0]
                if endpoint.returns == "datetime":
                    coerce_wrap = ("", "")
                elif endpoint.returns == "int":
                    coerce_wrap = ("int(", ")")
                else:
                    coerce_wrap = ("float(", ")")
                operation_endpoints += f"""
@app.{endpoint.method.lower()}("{endpoint.path}")
def {func_name}():
    items = repos['{endpoint.scope.entity}'].list()
    values = [item.{field} for item in items if item.{field} is not None]
    return {{"result": {coerce_wrap[0]}max(values){coerce_wrap[1]} if values else None}}
"""
            elif "min(map($," in endpoint.expr_src:
                # Extract field name from expression like "min(map($, .score))"
                field = endpoint.expr_src.split(".")[1].split(")")[0]
                if endpoint.returns == "datetime":
                    coerce_wrap = ("", "")
                elif endpoint.returns == "int":
                    coerce_wrap = ("int(", ")")
                else:
                    coerce_wrap = ("float(", ")")
                operation_endpoints += f"""
@app.{endpoint.method.lower()}("{endpoint.path}")
def {func_name}():
    items = repos['{endpoint.scope.entity}'].list()
    values = [item.{field} for item in items if item.{field} is not None]
    return {{"result": {coerce_wrap[0]}min(values){coerce_wrap[1]} if values else None}}
"""
        elif isinstance(endpoint.scope, ScopeEntity):
            raise ValueError(
                f"ScopeEntity analytics not supported in GT codegen: {endpoint.path}. "
                f"No change type currently generates ScopeEntity endpoints."
            )

    # Generate action endpoints
    action_endpoints = ""
    for key, action in ir.actions.items():
        entity_lower = action.entity.lower()
        func_name = f"{action.name}_{entity_lower}"
        from_values_str = repr(list(action.from_values))

        # Build condition checks
        condition_checks = ""
        for i, cond in enumerate(action.conditions):
            py_expr = condition_to_python_expr(cond, var="item")
            condition_checks += f"""    if not {py_expr}:
        raise HTTPException(status_code=409, detail="Condition not met")
"""

        # The action is atomic: ALL effects (same-entity AND cross-entity/for-each) are
        # validated against field bounds before ANY mutation. If any would push a field
        # out of range, the endpoint raises 409 and makes zero state changes. We achieve
        # this with a two-phase body: phase 1 loads referenced entities and runs every
        # bounds check; phase 2 applies the cross-entity updates and the main model_copy.
        entity_def = ir.entities[action.entity]
        update_entries = [f'"{action.status_field}": "{action.target_value}"']
        check_code = ""   # phase 1: loads + bounds checks, no mutation
        apply_code = ""    # phase 2: cross-entity updates, then model_copy follows

        # Group same-entity effects by target field so that multiple effects on one
        # field accumulate (no lost increment) and are bounds-checked once on the final
        # value. Order is preserved so the update reflects the effect sequence.
        same_field_effects = {}  # field_name -> list of SimpleEffect (in order)
        for idx, effect in enumerate(action.effects):
            if isinstance(effect, (CrossEntityEffect, ForEachEffect)):
                check_code += cross_entity_effect_check_python(
                    effect, ir.entities, idx, var="item"
                )
                apply_code += cross_entity_effect_apply_python(effect, idx, var="item")
            else:
                same_field_effects.setdefault(effect.field_name, []).append(effect)

        for field_name, effects in same_field_effects.items():
            field_def = entity_def.fields.get(field_name)
            value_expr = compose_same_field_value_expr(effects, field_name, var="item")
            if len(effects) == 1:
                # Common case: keep the existing single-effect codegen for clarity.
                check_code += effect_bounds_check_python(effects[0], field_def, var="item") if field_def is not None else ""
                update_entries.append(effect_to_python_update(effects[0], var="item"))
                continue
            # Multiple effects on one field: bind the composed value, check it once
            # (unless an ArithExpr is involved — those aren't bounds-guarded).
            val_var = f"_val_{field_name}"
            check_code += f"    {val_var} = {value_expr}\n"
            has_arith = any(isinstance(e, SetField) and isinstance(e.value, ArithExpr) for e in effects)
            if field_def is not None and not has_arith:
                check_code += field_value_bounds_check_python(val_var, field_def, field_name)
            update_entries.append(f'"{field_name}": {val_var}')
        update_dict_str = ", ".join(update_entries)

        action_endpoints += f"""
@app.post("/{entity_lower}/{{id}}/{action.name}")
def {func_name}(id: str):
    item = repos['{action.entity}'].get(id)
    if not item:
        raise HTTPException(status_code=404, detail="Not found")
    if item.{action.status_field} not in {from_values_str}:
        raise HTTPException(status_code=400, detail="Action not allowed in current state")
{condition_checks}{check_code}{apply_code}    updated = item.model_copy(update={{{update_dict_str}}})
    return repos['{action.entity}'].update(id, updated)
"""

    return template.format(
        project_name=ir.name,
        repo_init=repo_init,
        ref_metadata_init=ref_metadata_init,
        crud_endpoints=crud_endpoints,
        operation_endpoints=operation_endpoints + action_endpoints,
    )


def generate_tests(ir: IR, rng=None) -> str:
    """Generate pytest tests using TestSpecs

    Args:
        ir: The IR schema
        rng: Random number generator (numpy Generator) or seed (int)
    """
    from .test_generator import generate_pytest_tests

    return generate_pytest_tests(ir, rng=rng)


def generate_serve_script(ir: IR) -> str:
    template = load_template("serve.py.template")
    entities = list(ir.entities.keys())
    return template.format(project_name=ir.name, entities=str(entities))


def generate_example_script(ir: IR) -> str:
    template = load_template("serve_and_run_example_requests.py.template")

    example_requests = """    # Create a user
    user_data = {
        "id": "user1",
        "first_name": "Alice",
        "last_name": "Smith",
        "cats": []
    }
    response = requests.post(f"{base_url}/users", json=user_data)
    print(f"Created user: {response.json()}")
    
    # Create cats
    cat_data = {
        "id": "cat1",
        "name": "Whiskers",
        "breed": "siamese",
        "age": 3,
        "owner": "user1"
    }
    response = requests.post(f"{base_url}/cats", json=cat_data)
    print(f"Created cat: {response.json()}")
    
    # Count cats
    response = requests.get(f"{base_url}/analytics/cats/count")
    print(f"Cat count: {response.json()['result']}")

    # Average cat age for user
    response = requests.get(f"{base_url}/users/user1/cats/avg_age")
    print(f"Average cat age: {response.json()['result']}")"""

    return template.format(example_requests=example_requests)
