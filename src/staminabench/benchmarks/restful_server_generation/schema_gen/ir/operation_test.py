"""Operation testing logic for correctness verification"""

from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from .model import AnalyticsEndpoint
from .test_model import _generate_field_value


@dataclass
class OperationInfo:
    """Parsed operation information"""

    op_type: str  # "sum", "avg", "count", "filtered_sum", etc.
    entity_name: str  # Target entity
    field_name: Optional[str]  # Target field (None for count)
    field_type: Optional[str]  # "int", "float", "string", etc.
    return_type: str  # Expected return type
    expression: str  # Original expr_src
    scope_type: str  # "all", "filtered", "conditional"
    filter_condition: Optional[str] = None  # For filtered ops: "active", "enabled"


DEFAULT_TOLERANCE = 1e-4


@dataclass
class OperationTestCase:
    """Test case for operation correctness"""

    name: str
    description: str
    setup_data: List[Dict[str, Any]]  # Input entities
    expected_result: Any  # Expected output
    tolerance: Optional[float] = None  # For floating point comparisons
    cleanup_required: bool = True  # Whether cleanup is needed
    expected_error: Optional[str] = None  # For error case testing


def parse_operation(endpoint: AnalyticsEndpoint) -> OperationInfo:
    """Parse analytics endpoint by analyzing expr_src

    This approach is robust to endpoint naming changes since it parses
    the actual operation expression rather than the path.
    """
    import re

    from .model import ScopeAll, ScopeEntity

    # Get entity name from scope
    entity_name = "unknown"
    if isinstance(endpoint.scope, (ScopeAll, ScopeEntity)):
        entity_name = endpoint.scope.entity

    # Parse the expression to determine operation type
    expr = endpoint.expr_src

    # Pattern 1: count($) - simple count
    if expr == "count($)":
        return OperationInfo(
            op_type="count",
            entity_name=entity_name,
            field_name=None,
            field_type=None,
            return_type=endpoint.returns,
            expression=expr,
            scope_type="all",
        )

    # Pattern 2: aggregation(map($, .field)) - sum, avg, min, max
    match = re.match(r"(sum|avg|min|max)\(map\(\$,\s*\.(\w+)\)\)", expr)
    if match:
        op_type = match.group(1)  # sum, avg, min, max
        field_name = match.group(2)  # field name

        # Get field type from IR if available
        field_type = None
        if entity_name != "unknown":
            # Will be resolved later if IR is passed
            field_type = None

        return OperationInfo(
            op_type=op_type,
            entity_name=entity_name,
            field_name=field_name,
            field_type=field_type,
            return_type=endpoint.returns,
            expression=expr,
            scope_type="all",
        )

    # Pattern 3: Future filtered operations
    # e.g., sum(map(filter($, .active), .score))
    filtered_match = re.match(
        r"(\w+)\(map\(filter\(\$,\s*\.(\w+)\),\s*\.(\w+)\)\)", expr
    )
    if filtered_match:
        op_type = filtered_match.group(1)
        filter_field = filtered_match.group(2)
        field_name = filtered_match.group(3)

        return OperationInfo(
            op_type=f"filtered_{op_type}",
            entity_name=entity_name,
            field_name=field_name,
            field_type=None,
            filter_condition=filter_field,
            return_type=endpoint.returns,
            expression=expr,
            scope_type="filtered",
        )

    # Fallback for unknown patterns
    return OperationInfo(
        op_type="unknown",
        entity_name=entity_name,
        field_name=None,
        field_type=None,
        return_type=endpoint.returns,
        expression=expr,
        scope_type="unknown",
    )


def _coerce_expected_results(test_cases: List[OperationTestCase], return_type: str) -> List[OperationTestCase]:
    """Coerce expected results to match the declared return type.

    When returns is 'int', expected values should be ints so the test
    doesn't fail agents that correctly truncate to integer.
    """
    if return_type != "int":
        return test_cases

    coerced = []
    for tc in test_cases:
        expected = tc.expected_result
        if isinstance(expected, float):
            expected = int(expected)
        coerced.append(OperationTestCase(
            name=tc.name,
            description=tc.description,
            setup_data=tc.setup_data,
            expected_result=expected,
            tolerance=tc.tolerance,
            cleanup_required=tc.cleanup_required,
            expected_error=tc.expected_error,
        ))
    return coerced


def generate_test_cases(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate test cases - extensible by adding new operation types"""

    if op_info.op_type == "count":
        cases = generate_count_tests(op_info, ir)

    elif op_info.op_type == "sum":
        cases = generate_sum_tests(op_info, ir)

    elif op_info.op_type == "avg":
        cases = generate_avg_tests(op_info, ir)

    elif op_info.op_type in ["max", "min"]:
        cases = generate_minmax_tests(op_info, ir)

    # Future filtered operations
    # elif op_info.op_type.startswith("filtered_"):
    #    base_type = op_info.op_type.replace("filtered_", "")
    #    cases = generate_filtered_tests(op_info, base_type, ir)

    # Future complex operations
    # elif op_info.op_type == "ratio":
    #    cases = generate_ratio_tests(op_info, ir)

    elif op_info.op_type == "concat":
        cases = generate_string_tests(op_info, ir)

    # Default fallback
    else:
        raise NotImplementedError(f"Unknown op type: {op_info.op_type}")

    # Coerce expected results to match the declared return type
    return _coerce_expected_results(cases, op_info.return_type)


# Random value generation helpers
def generate_random_value(field_name: str, entity_name: str, ir=None) -> float:
    """Generate a random value respecting field constraints"""
    if not ir or entity_name not in ir.entities:
        raise ValueError(f"Entity '{entity_name}' not found in IR")

    entity_def = ir.entities[entity_name]
    if field_name not in entity_def.fields:
        raise ValueError(f"Field '{field_name}' not found in entity '{entity_name}'")

    field_def = entity_def.fields[field_name]
    return _generate_field_value(field_name, field_def, for_code_generation=False)


def generate_random_values(
    field_name: str,
    entity_name: str,
    count: int,
    ir=None,
) -> List[float]:
    """Generate multiple random values respecting field constraints"""
    if not ir or entity_name not in ir.entities:
        raise ValueError(f"Entity '{entity_name}' not found in IR")

    entity_def = ir.entities[entity_name]
    if field_name not in entity_def.fields:
        raise ValueError(f"Field '{field_name}' not found in entity '{entity_name}'")

    field_def = entity_def.fields[field_name]
    values = []

    for _ in range(count):
        # Generate value using unified function
        val = _generate_field_value(field_name, field_def)

        values.append(val)

    return values


# Test data creation helpers
def create_test_entity(entity_name: str, ir=None) -> Dict[str, Any]:
    """Create a test entity with valid data for the given entity type"""
    if ir is None:
        # Fallback to hardcoded data if no IR available
        import uuid

        return {
            "id": f"test_{uuid.uuid4().hex[:8]}",
            "active": True,
            "score": 42,
            "age": 42,
            "name": "Test name",
        }

    # Use actual entity definition from IR
    if entity_name in ir.entities:
        entity_def = ir.entities[entity_name]
        from .test_model import generate_entity_test_data

        data = generate_entity_test_data(entity_def, enums=ir.enums if ir else None)
        # Ensure unique ID for each test entity
        import uuid

        if "id" in data:
            data["id"] = f"test_{uuid.uuid4().hex[:8]}"
        return data
    else:
        # Fallback if entity not found
        import uuid

        return {"id": f"test_{uuid.uuid4().hex[:8]}"}


def create_entity_with_field(
    entity_name: str, field_name: str, field_value: Any, ir=None
) -> Dict[str, Any]:
    """Create a test entity with a specific field value"""
    entity_data = create_test_entity(entity_name, ir)
    entity_data[field_name] = field_value
    errors = ir.entities[entity_name].validate(entity_data)
    if len(errors) > 0:
        raise RuntimeError(
            f"Failed to validate {entity_name} data:" + "\n".join(errors)
        )
    return entity_data


def create_entity_with_condition(
    entity_name: str, condition_field: str, condition_value: Any, ir=None
) -> Dict[str, Any]:
    """Create a test entity with a specific condition field value"""
    entity_data = create_test_entity(entity_name, ir)
    entity_data[condition_field] = condition_value
    errors = ir.entities[entity_name].validate(entity_data)
    if len(errors) > 0:
        raise RuntimeError(
            f"Failed to validate {entity_name} data:" + "\n".join(errors)
        )
    return entity_data


# Current test generators
def generate_count_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate test cases for count operations"""
    return [
        OperationTestCase("empty", "No entities", [], 0),
        OperationTestCase(
            "single", "One entity", [create_test_entity(op_info.entity_name, ir)], 1
        ),
        OperationTestCase(
            "multiple",
            "Multiple entities",
            [create_test_entity(op_info.entity_name, ir) for _ in range(5)],
            5,
        ),
    ]


def generate_sum_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate test cases for sum operations with random values"""
    field = op_info.field_name
    entity = op_info.entity_name

    # Check if field allows negative values
    allows_negative = True
    if ir and entity in ir.entities:
        entity_def = ir.entities[entity]
        if field in entity_def.fields:
            field_def = entity_def.fields[field]
            if field_def.minimum is not None and field_def.minimum >= 0:
                allows_negative = False

    # Generate random values for tests
    single_value = generate_random_value(field, entity, ir)
    positive_values = generate_random_values(field, entity, 3, ir)

    # Base test cases
    test_cases = [
        OperationTestCase("empty", "Sum with no data", [], 0),
        OperationTestCase(
            "single",
            "Sum single value",
            [create_entity_with_field(entity, field, single_value, ir)],
            single_value,
            tolerance=DEFAULT_TOLERANCE,
        ),
    ]

    varied_values = generate_random_values(field, entity, 3, ir)
    test_cases.append(
        OperationTestCase(
            "mixed",
            "Sum with varied values",
            [create_entity_with_field(entity, field, v, ir) for v in varied_values],
            sum(varied_values),
            tolerance=DEFAULT_TOLERANCE,
        )
    )

    try:
        test_cases.append(
            OperationTestCase(
                "zeros",
                "Sum with zeros",
                [create_entity_with_field(entity, field, 0, ir) for _ in range(3)],
                0,
                tolerance=DEFAULT_TOLERANCE,
            )
        )
    except RuntimeError:
        pass  # field doesn't allow 0

    return test_cases


def generate_avg_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate test cases for average operations with random values"""
    field = op_info.field_name
    entity = op_info.entity_name

    # Check if the field is integer or float type
    is_int_field = True
    if ir and entity in ir.entities:
        entity_def = ir.entities[entity]
        if field in entity_def.fields:
            field_type = entity_def.fields[field].type
            is_int_field = field_type == "int"

    # Generate random values for tests
    single_value = generate_random_value(field, entity, ir)
    integer_values = generate_random_values(field, entity, 3, ir)

    test_cases = [
        OperationTestCase("empty", "Average with no data", [], None),
        OperationTestCase(
            "single",
            "Average single value",
            [create_entity_with_field(entity, field, single_value, ir)],
            float(single_value),
            tolerance=DEFAULT_TOLERANCE,
        ),
        OperationTestCase(
            "multiple",
            "Multiple values average",
            [create_entity_with_field(entity, field, v, ir) for v in integer_values],
            sum(integer_values) / len(integer_values),
            tolerance=DEFAULT_TOLERANCE,
        ),
    ]

    return test_cases


def generate_minmax_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate test cases for min/max operations with random values"""
    field = op_info.field_name
    entity = op_info.entity_name
    is_max = op_info.op_type == "max"

    # Generate random values for tests
    single_value = generate_random_value(field, entity, ir)
    multiple_values = generate_random_values(field, entity, 5, ir)

    # Calculate expected result
    expected_val = max(multiple_values) if is_max else min(multiple_values)

    # String results (e.g. datetime) use exact match, numeric use tolerance
    tol = None if isinstance(single_value, str) else DEFAULT_TOLERANCE

    return [
        OperationTestCase("empty", f"{op_info.op_type.title()} with no data", [], None),
        OperationTestCase(
            "single",
            f"{op_info.op_type.title()} single value",
            [create_entity_with_field(entity, field, single_value, ir)],
            single_value,
            tolerance=tol,
        ),
        OperationTestCase(
            "multiple",
            f"{op_info.op_type.title()} multiple values",
            [create_entity_with_field(entity, field, v, ir) for v in multiple_values],
            expected_val,
            tolerance=tol,
        ),
    ]


# Future extension functions
def generate_filtered_tests(
    op_info: OperationInfo, base_type: str, ir=None
) -> List[OperationTestCase]:
    """Generate tests for filtered operations like filtered_sum with random values"""
    filter_field = op_info.filter_condition  # "active", "enabled", etc.
    field = op_info.field_name

    # Generate random values for matching entities
    value_for_match = (
        generate_random_value(field, op_info.entity_name, ir) if field else None
    )
    values_for_matches = (
        generate_random_values(field, op_info.entity_name, 3, ir)
        if field
        else [None] * 3
    )

    # Calculate expected results
    if base_type == "count":
        expected_some = 1
        expected_all = 3
    elif base_type == "sum":
        expected_some = value_for_match
        expected_all = sum(values_for_matches)
    elif base_type == "avg":
        expected_some = float(value_for_match) if value_for_match else None
        expected_all = (
            sum(values_for_matches) / len(values_for_matches)
            if values_for_matches
            else None
        )
    else:
        expected_some = value_for_match
        expected_all = values_for_matches[0] if values_for_matches else None

    test_cases = [
        OperationTestCase(
            "no_matching",
            "No entities match filter",
            [
                create_entity_with_condition(
                    op_info.entity_name, filter_field, False, ir
                )
            ],
            0 if base_type == "count" else None,
            tolerance=DEFAULT_TOLERANCE,
        ),
    ]

    # Add test with some matching entities
    if field:
        entity_matching = create_entity_with_condition(
            op_info.entity_name, filter_field, True, ir
        )
        entity_matching[field] = value_for_match
        entity_not_matching = create_entity_with_condition(
            op_info.entity_name, filter_field, False, ir
        )
        test_cases.append(
            OperationTestCase(
                "some_matching",
                "Some entities match filter",
                [entity_matching, entity_not_matching],
                expected_some,
                tolerance=DEFAULT_TOLERANCE,
            )
        )
    else:
        test_cases.append(
            OperationTestCase(
                "some_matching",
                "Some entities match filter",
                [
                    create_entity_with_condition(
                        op_info.entity_name, filter_field, True, ir
                    ),
                    create_entity_with_condition(
                        op_info.entity_name, filter_field, False, ir
                    ),
                ],
                expected_some,
                tolerance=DEFAULT_TOLERANCE,
            )
        )

    # Add test with all matching entities
    if field:
        entities_all_matching = []
        for val in values_for_matches:
            entity = create_entity_with_condition(
                op_info.entity_name, filter_field, True, ir
            )
            entity[field] = val
            entities_all_matching.append(entity)
        test_cases.append(
            OperationTestCase(
                "all_matching",
                "All entities match filter",
                entities_all_matching,
                expected_all,
                tolerance=DEFAULT_TOLERANCE,
            )
        )
    else:
        test_cases.append(
            OperationTestCase(
                "all_matching",
                "All entities match filter",
                [
                    create_entity_with_condition(
                        op_info.entity_name, filter_field, True, ir
                    )
                    for _ in range(3)
                ],
                expected_all,
                tolerance=DEFAULT_TOLERANCE,
            )
        )

    return test_cases


def generate_ratio_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate tests for ratio operations like active_count/total_count"""
    entity = op_info.entity_name

    return [
        OperationTestCase(
            "all_active",
            "All entities active",
            [
                create_entity_with_condition(entity, "active", True, ir)
                for _ in range(3)
            ],
            1.0,
            tolerance=DEFAULT_TOLERANCE,
        ),
        OperationTestCase(
            "half_active",
            "Half entities active",
            [
                create_entity_with_condition(entity, "active", True, ir),
                create_entity_with_condition(entity, "active", False, ir),
            ],
            0.5,
            tolerance=DEFAULT_TOLERANCE,
        ),
        OperationTestCase(
            "none_active",
            "No entities active",
            [
                create_entity_with_condition(entity, "active", False, ir)
                for _ in range(3)
            ],
            0.0,
            tolerance=DEFAULT_TOLERANCE,
        ),
    ]


def generate_string_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Generate tests for string operations like concat"""
    return [
        OperationTestCase("empty", "No strings", [], ""),
        OperationTestCase(
            "single",
            "Single string",
            [
                create_entity_with_field(
                    op_info.entity_name, op_info.field_name, "hello", ir
                )
            ],
            "hello",
        ),
        OperationTestCase(
            "multiple",
            "Multiple strings",
            [
                create_entity_with_field(op_info.entity_name, op_info.field_name, s, ir)
                for s in ["a", "b", "c"]
            ],
            "abc",
        ),
    ]


def generate_generic_tests(op_info: OperationInfo, ir=None) -> List[OperationTestCase]:
    """Fallback generator for unknown operation types"""
    return [
        OperationTestCase(
            "basic",
            "Basic operation test",
            [create_test_entity(op_info.entity_name, ir)],
            None,
        ),
    ]
