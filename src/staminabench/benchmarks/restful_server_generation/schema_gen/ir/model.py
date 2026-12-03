from dataclasses import dataclass, field
from datetime import datetime as _dt
from typing import Dict, List, Optional, Union

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass(frozen=True)
class EnumType:
    name: str
    values: List[str]


@dataclass(frozen=True)
class RefType:
    entity: str
    nullable: bool = False


@dataclass(frozen=True)
class ListType:
    of: "TypeRef"


TypeRef = Union[str, RefType, ListType]


@dataclass(frozen=True)
class RelationMeta:
    kind: str
    inverse: Optional[str] = None
    on_delete: str = "restrict"


@dataclass(frozen=True)
class FieldDef:
    name: str
    type: TypeRef
    primary: bool = False
    required: bool = True
    nullable: bool = False
    min_len: Optional[int] = None
    max_len: Optional[int] = None
    minimum: Optional[object] = None  # int/float for numeric, str for datetime
    maximum: Optional[object] = None
    default: Optional[object] = None
    relation: Optional[RelationMeta] = None


def numeric_sampling_window(field_def: "FieldDef", lo_default, hi_default):
    """Return the `[lo, hi]` window to sample a value for this numeric field from.

    A declared bound always wins. A default that would invert the window moves onto the
    declared bound instead of being swapped.
    """
    lo = field_def.minimum if field_def.minimum is not None else lo_default
    hi = field_def.maximum if field_def.maximum is not None else hi_default
    if lo > hi:
        if field_def.minimum is None:
            lo = hi
        else:
            hi = lo
    return lo, hi


@dataclass(frozen=True)
class EntityDef:
    name: str
    fields: Dict[str, FieldDef]

    def validate(self, data: Dict[str, any]) -> List[str]:
        """Validate entity data against field constraints.

        Args:
            data: Dictionary of field values to validate

        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []

        # Check all fields
        for field_name, field_def in self.fields.items():
            # Check if field is in data
            if field_name not in data:
                # Field not provided
                if field_def.required:
                    errors.append(f"Field '{field_name}' is required but missing")
                # If not required, it's OK to be missing
                continue

            value = data[field_name]

            # Check nullable constraint for fields that ARE in data
            if value is None:
                if not field_def.nullable:
                    errors.append(f"Field '{field_name}' is None but not nullable")
                continue  # Skip further validation if value is None

            # Validate based on type
            field_type = field_def.type

            # String validation
            if field_type == "string" and isinstance(value, str):
                # Check min_len
                if field_def.min_len is not None and len(value) < field_def.min_len:
                    errors.append(
                        f"Field '{field_name}' length {len(value)} is less than "
                        f"minimum {field_def.min_len}"
                    )

                # Check max_len
                if field_def.max_len is not None and len(value) > field_def.max_len:
                    errors.append(
                        f"Field '{field_name}' length {len(value)} exceeds "
                        f"maximum {field_def.max_len}"
                    )

            # Integer validation
            elif field_type == "int":
                if not isinstance(value, int) or isinstance(value, bool):
                    errors.append(f"Field '{field_name}' expected int, got {type(value).__name__}")
                else:
                    # Check minimum
                    if field_def.minimum is not None and value < field_def.minimum:
                        errors.append(
                            f"Field '{field_name}' value {value} is less than "
                            f"minimum {field_def.minimum}"
                        )

                    # Check maximum
                    if field_def.maximum is not None and value > field_def.maximum:
                        errors.append(
                            f"Field '{field_name}' value {value} exceeds "
                            f"maximum {field_def.maximum}"
                        )

            # Float validation
            elif field_type == "float":
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    errors.append(f"Field '{field_name}' expected float, got {type(value).__name__}")
                else:
                    # Check minimum
                    if field_def.minimum is not None and value < field_def.minimum:
                        errors.append(
                            f"Field '{field_name}' value {value} is less than "
                            f"minimum {field_def.minimum}"
                        )

                    # Check maximum
                    if field_def.maximum is not None and value > field_def.maximum:
                        errors.append(
                            f"Field '{field_name}' value {value} exceeds "
                            f"maximum {field_def.maximum}"
                        )

            # Datetime validation
            elif field_type == "datetime":
                if not isinstance(value, str):
                    errors.append(f"Field '{field_name}' expected datetime string, got {type(value).__name__}")
                else:
                    try:
                        _dt.strptime(value, DATETIME_FORMAT)
                    except ValueError:
                        errors.append(
                            f"Field '{field_name}' has invalid datetime format: '{value}'. "
                            f"Expected YYYY-MM-DD hh:mm:ss"
                        )
                    else:
                        if field_def.minimum is not None and value < field_def.minimum:
                            errors.append(
                                f"Field '{field_name}' value '{value}' is before "
                                f"minimum '{field_def.minimum}'"
                            )
                        if field_def.maximum is not None and value > field_def.maximum:
                            errors.append(
                                f"Field '{field_name}' value '{value}' is after "
                                f"maximum '{field_def.maximum}'"
                            )

            # Boolean validation
            elif field_type == "bool":
                if not isinstance(value, bool):
                    errors.append(f"Field '{field_name}' expected bool, got {type(value).__name__}")

            # List validation
            elif isinstance(field_type, ListType):
                if not isinstance(value, list):
                    errors.append(f"Field '{field_name}' expected list, got {type(value).__name__}")

            # Reference validation
            elif isinstance(field_type, RefType):
                # References should be strings (IDs) or None if nullable
                if value is not None and not isinstance(value, str):
                    errors.append(
                        f"Field '{field_name}' is a reference and should be a string ID, "
                        f"got {type(value).__name__}"
                    )

        return errors


@dataclass(frozen=True)
class ParamDef:
    name: str
    type: TypeRef


@dataclass(frozen=True)
class ScopeAll:
    entity: str


@dataclass(frozen=True)
class ScopeEntity:
    entity: str


Scope = Union[ScopeAll, ScopeEntity]


@dataclass(frozen=True)
class AnalyticsEndpoint:
    """An analytics endpoint that combines HTTP routing and computation logic"""
    # HTTP endpoint info
    path: str
    method: str  # Always "GET" for analytics

    # Computation logic
    scope: Scope
    params: List[ParamDef]
    returns: TypeRef
    expr_src: str

    # Optional path parameters (for future parameterized endpoints)
    path_params: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class IR:
    schema_version: str
    name: str
    enums: Dict[str, EnumType]
    entities: Dict[str, EntityDef]
    analytics: List[AnalyticsEndpoint]
    actions: Dict[str, "ActionDef"] = field(default_factory=dict)  # key: "Entity.action_name"
