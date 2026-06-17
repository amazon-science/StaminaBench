"""Entity generation utilities"""

import numpy as np
from typing import Dict, List, Union, Optional
from .sampling import sample_field_name
from ..ir.model import EntityDef, FieldDef, RelationMeta, RefType, ListType, EnumType
from ..rng_utils import ensure_rng


# Enum field templates: (field_name_suffix, enum_name_suffix, values)
# The actual enum name will be "{Entity}{suffix}" to avoid collisions
ENUM_FIELD_TEMPLATES = [
    ("status", "Status", ["active", "inactive", "pending", "suspended"]),
    ("priority", "Priority", ["low", "medium", "high", "urgent"]),
    ("category", "Category", ["personal", "work", "entertainment", "education"]),
    ("tier", "Tier", ["free", "basic", "premium", "enterprise"]),
    ("phase", "Phase", ["planning", "in_progress", "review", "done"]),
    ("level", "Level", ["beginner", "intermediate", "advanced"]),
    ("mode", "Mode", ["draft", "published", "archived"]),
]


def generate_entity_fields(
    entity_name: str,
    existing_entities: List[str] = None,
    rng: Optional[Union[int, np.random.Generator]] = None
) -> Dict:
    """Generate fields for an entity

    Args:
        entity_name: Name of the entity
        existing_entities: List of existing entity names for relationships
        rng: Random number generator (numpy Generator) or seed (int)

    Returns:
        Dict of field definitions (raw dict format, not FieldDef)
    """
    rng = ensure_rng(rng)
    existing_entities = existing_entities or []
    fields = {"id": {"type": "string", "primary": True}}
    used_field_names = {"id"}

    # Generate 2-5 regular fields
    num_fields = rng.integers(2, 6)  # 6 is exclusive, so 2-5 inclusive
    field_types = ["string", "int", "float", "bool"]

    for _ in range(num_fields):
        field_type = str(rng.choice(field_types))
        field_name = sample_field_name(field_type, used_field_names, rng=rng)
        used_field_names.add(field_name)

        field_def = {"type": field_type}

        # Add constraints
        if field_type == "string":
            field_def["required"] = True
            field_def["max_len"] = int(rng.choice([50, 100, 200, 255]))
        elif field_type in ["int", "float"]:
            field_def["required"] = True
            if rng.choice([True, False]):
                field_def["minimum"] = 0
                field_def["maximum"] = int(rng.choice([100, 1000, 10000]))
        elif field_type == "bool":
            field_def["required"] = True

        fields[field_name] = field_def

    # Maybe add relationships to existing entities
    if existing_entities and rng.choice([True, False]):
        related_entity = str(rng.choice(existing_entities))
        rel_type = str(rng.choice(["one_to_one", "one_to_many"]))

        if rel_type == "one_to_one":
            field_name = related_entity.lower()
            if field_name not in used_field_names:
                fields[field_name] = {
                    "type": f"{related_entity}?",
                    "relation": {
                        "kind": "one_to_one",
                        "inverse": entity_name.lower(),
                        "on_delete": "set_null",
                    },
                }
        else:  # one_to_many
            field_name = f"{related_entity.lower()}s"
            if field_name not in used_field_names:
                fields[field_name] = {
                    "type": f"List[{related_entity}]",
                    "relation": {"kind": "one_to_many", "inverse": entity_name.lower()},
                }

    return fields


def maybe_add_enum_field(
    entity_name: str,
    used_field_names: set,
    rng: np.random.Generator,
    p_enum: float = 0.4,
) -> Optional[tuple]:
    """Maybe generate an enum field for an entity.

    Args:
        entity_name: The entity name (used to prefix enum type names)
        used_field_names: Set of already-used field names to avoid collisions
        rng: Random number generator
        p_enum: Probability of adding an enum field

    Returns:
        (field_name, enum_name, values, default) or None
    """
    if rng.random() >= p_enum:
        return None

    # Shuffle templates and pick first one that doesn't clash
    indices = rng.permutation(len(ENUM_FIELD_TEMPLATES))
    for idx in indices:
        field_name, enum_suffix, values = ENUM_FIELD_TEMPLATES[idx]
        if field_name not in used_field_names:
            enum_name = f"{entity_name}{enum_suffix}"
            # Pick a subset of values (at least 3)
            n_values = min(len(values), rng.integers(3, len(values) + 1))
            chosen = [str(v) for v in rng.choice(values, size=n_values, replace=False)]
            default = chosen[0]
            return (field_name, enum_name, chosen, default)

    return None


def create_entity_ir(
    name: str,
    existing_entities: List[str] = None,
    rng: Optional[Union[int, np.random.Generator]] = None,
    enums_out: Optional[Dict[str, EnumType]] = None,
) -> EntityDef:
    """Create an EntityDef from generated fields

    Args:
        name: Entity name
        existing_entities: List of existing entity names for relationships
        rng: Random number generator (numpy Generator) or seed (int)
        enums_out: If provided, newly created EnumType objects are added here
    """
    rng = ensure_rng(rng)
    fields_dict = generate_entity_fields(name, existing_entities, rng=rng)

    # Maybe add an enum field
    used_field_names = set(fields_dict.keys())
    enum_info = maybe_add_enum_field(name, used_field_names, rng)
    if enum_info is not None:
        field_name, enum_name, values, default = enum_info
        fields_dict[field_name] = {
            "type": enum_name,
            "required": True,
            "default": default,
        }
        if enums_out is not None:
            enums_out[enum_name] = EnumType(name=enum_name, values=values)

    fields = {}
    for field_name, field_data in fields_dict.items():
        # Convert type string to proper TypeRef
        type_str = field_data["type"]
        if type_str.endswith("?"):
            # Nullable reference
            entity_name = type_str[:-1]
            field_type = RefType(entity=entity_name, nullable=True)
        elif type_str.startswith("List[") and type_str.endswith("]"):
            # List type
            inner_type = type_str[5:-1]  # Remove "List[" and "]"
            field_type = ListType(of=RefType(entity=inner_type))
        else:
            # Simple type or enum type name
            field_type = type_str

        # Convert relation dict to RelationMeta if present
        relation = None
        if "relation" in field_data:
            rel_data = field_data["relation"]
            relation = RelationMeta(
                kind=rel_data["kind"],
                inverse=rel_data.get("inverse"),
                on_delete=rel_data.get("on_delete", "restrict"),
            )

        field_def = FieldDef(
            name=field_name,
            type=field_type,
            primary=field_data.get("primary", False),
            required=field_data.get("required", False),
            nullable=field_data.get("nullable", True),
            max_len=field_data.get("max_len"),
            minimum=field_data.get("minimum"),
            maximum=field_data.get("maximum"),
            default=field_data.get("default"),
            relation=relation,
        )
        fields[field_name] = field_def

    return EntityDef(name=name, fields=fields)
