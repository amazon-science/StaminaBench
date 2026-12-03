"""Test specification models for code generation"""

import calendar
import logging
from datetime import datetime as _dt, timedelta
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Dict, Any, Optional, Union
import numpy as np
import string
from .model import (
    IR, EntityDef, AnalyticsEndpoint, FieldDef, RefType, ListType, ScopeAll, ScopeEntity,
    DATETIME_FORMAT, numeric_sampling_window,
)
from ..rng_utils import ensure_rng

logger = logging.getLogger(__name__)


def _generate_field_value(
    field_name: str,
    field_def: FieldDef,
    for_code_generation: bool = False,
    instance_idx: Optional[int] = None,
    rng: Optional[Union[int, np.random.Generator]] = None,
    enums: Optional[Dict] = None,
) -> Any:
    """Generate a test value for a field based on its type and constraints.

    Args:
        field_name: Name of the field (used for generating test strings)
        field_def: Field definition with type and constraints
        for_code_generation: If True, return Python code string representation
                            If False, return actual Python value
        instance_idx: Optional index for nullable field variation (every 3rd instance gets None)
        rng: Random number generator (numpy Generator) or seed (int)

    Returns:
        Test value respecting all field constraints
    """
    rng = ensure_rng(rng)

    # Handle nullable fields - make some null for variety
    if instance_idx is not None and field_def.nullable and instance_idx == 2:
        return "None" if for_code_generation else None

    # Handle primary key fields
    if field_def.primary:
        return "'test_id'" if for_code_generation else "test_id"

    # Handle list types
    if isinstance(field_def.type, ListType):
        return "[]" if for_code_generation else []

    # Handle boolean
    if field_def.type == "bool":
        return "True" if for_code_generation else True

    # Handle integers
    if field_def.type == "int":
        min_val, max_val = numeric_sampling_window(field_def, 0, 1000)
        value = int(rng.integers(int(min_val), int(max_val) + 1))  # Convert to Python int
        return str(value) if for_code_generation else value

    # Handle floats
    if field_def.type == "float":
        min_val, max_val = numeric_sampling_window(field_def, 0.0, 1000.0)
        value = float(round(rng.uniform(min_val, max_val), 2))  # Convert to Python float
        # Rounding can push the value past a bound (a minimum of 0.001 rounds to 0.0).
        value = min(max(value, min_val), max_val)
        return str(value) if for_code_generation else value

    # Handle datetime
    if field_def.type == "datetime":
        year = int(rng.integers(2020, 2026))
        month = int(rng.integers(1, 13))
        max_day = calendar.monthrange(year, month)[1]
        day = int(rng.integers(1, max_day + 1))
        hour = int(rng.integers(0, 24))
        minute = int(rng.integers(0, 60))
        second = int(rng.integers(0, 60))
        value = f"{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"
        # Clamp to range constraints if present
        if field_def.minimum is not None and value < field_def.minimum:
            value = field_def.minimum
        if field_def.maximum is not None and value > field_def.maximum:
            value = field_def.maximum
        return f"'{value}'" if for_code_generation else value

    # Handle reference types
    if isinstance(field_def.type, RefType):
        if field_def.nullable:
            return "None" if for_code_generation else None
        ref_id = f"ref_{field_def.type.entity.lower()}_1"
        return f"'{ref_id}'" if for_code_generation else ref_id

    # Handle strings with length constraints
    if field_def.type == "string":
        # Determine length bounds
        if field_def.min_len is not None and field_def.max_len is not None:
            min_len = field_def.min_len
            max_len = field_def.max_len
        elif field_def.min_len is not None and field_def.max_len is None:
            min_len = field_def.min_len
            max_len = min_len + 10
        elif field_def.min_len is None and field_def.max_len is not None:
            max_len = field_def.max_len
            min_len = max(0, max_len - 10)
        else:
            # No constraints specified
            min_len = 1
            max_len = 40

        # Generate random string within bounds
        random_len = rng.integers(min_len, max_len + 1)
        # Generate random string using numpy's choice
        random_string = "".join(rng.choice(list(string.ascii_lowercase), size=random_len))

        if for_code_generation:
            return f"'{random_string}'"
        else:
            return random_string

    # Handle enum types: pick a valid enum value
    if enums and isinstance(field_def.type, str) and field_def.type in enums:
        enum_values = enums[field_def.type].values
        value = enum_values[int(rng.integers(0, len(enum_values)))]
        return repr(value) if for_code_generation else value

    # Handle fields with a default value (e.g., enum fields)
    if field_def.default is not None:
        if for_code_generation:
            return repr(field_def.default)
        return field_def.default

    # Fallback for unknown types (including enums without defaults)
    fallback = f"test_{field_name}"
    return f"'{fallback}'" if for_code_generation else fallback


@dataclass
class TestSpec(ABC):
    """Abstract base class for test specifications"""

    name: str
    description: str

    @abstractmethod
    def generate_code(self) -> str:
        """Generate the test code"""
        pass


# Change test specifications
@dataclass
class TestEntityExists(TestSpec):
    entity: str

    def generate_code(self) -> str:
        entity_lower = self.entity.lower()
        return f'''@feedback_message("{self.entity} entity endpoint test failed")
def test_{entity_lower}_exists(self):
    """Test that {self.entity} entity exists"""
    # Reset database for clean state
    reset_response = self.client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

    # Test CRUD endpoints exist
    response = self.client.get(f"/{entity_lower}")
    assert response.status_code == 200, f"GET request returned {{response.status_code}}, expected 200"

    # Test create works
    data = generate_test_data("{self.entity}")
    response = self.client.post(f"/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"POST with test data failed, got code {{response.status_code}}, content: {{str(response.content)[:200]}}"

    return True
'''
    

@dataclass
class TestEntityDeleted(TestSpec):
    entity: str

    def generate_code(self) -> str:
        entity_lower = self.entity.lower()
        return f'''@feedback_message("{self.entity} entity deletion test failed")
def test_{entity_lower}_deleted(self):
    """Test that {self.entity} entity is deleted"""
    # Test endpoints return 404
    response = self.client.get(f"/{entity_lower}")
    assert response.status_code == 404, f"GET /{entity_lower} returned {{response.status_code}}, expected 404 (entity should be deleted)"

    data = generate_test_data("{self.entity}")
    response = self.client.post(f"/{entity_lower}", json=data)
    assert response.status_code == 404, f"POST /{entity_lower} returned {{response.status_code}}, expected 404 (entity should be deleted)"

    return True
'''


@dataclass
class TestFieldExists(TestSpec):
    entity: str
    field: str

    def generate_code(self) -> str:
        entity_lower = self.entity.lower()
        return f'''@feedback_message("Field existence test failed for {self.entity}.{self.field}")
def test_{entity_lower}_{self.field}_exists(self):
    """Test that {self.entity}.{self.field} field exists"""
    # Reset database for clean state
    reset_response = self.client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

    # Create entity with field
    data = generate_test_data("{self.entity}")
    response = self.client.post(f"/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity}, got code {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify field exists in response
    entity_id = data["id"]
    response = self.client.get(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code == 200, f"GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200"
    assert "{self.field}" in response.json(), f"Field '{self.field}' not found in response: {{str(response.json())[:200]}}"

    return True
'''


@dataclass
class TestFieldDeleted(TestSpec):
    entity: str
    field: str

    def generate_code(self) -> str:
        entity_lower = self.entity.lower()
        return f'''@feedback_message("Field deletion test failed for {self.entity}.{self.field}")
def test_{entity_lower}_{self.field}_deleted(self):
    """Test that {self.entity}.{self.field} field is deleted"""
    # Reset database for clean state
    reset_response = self.client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

    # Create entity
    data = generate_test_data("{self.entity}")
    response = self.client.post(f"/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity}, got code {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify field doesn't exist in response
    entity_id = data["id"]
    response = self.client.get(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code == 200, f"GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200"
    assert "{self.field}" not in response.json(), f"Field '{self.field}' should be deleted but was found in response: {{str(response.json())[:200]}}"

    return True
'''


@dataclass
class TestAnalyticsEndpointExists(TestSpec):
    endpoint: AnalyticsEndpoint

    def generate_code(self) -> str:
        # Generate test name from path: /analytics/tasks/score/sum -> analytics_tasks_score_sum
        test_name = self.endpoint.path.replace("/", "_").replace("-", "_").strip("_")
        return f'''@feedback_message("Analytics endpoint {self.endpoint.path} test failed")
def test_{test_name}_exists(self):
    """Test that analytics endpoint {self.endpoint.path} exists and works"""
    # Test endpoint exists and returns valid response
    response = self.client.get(f"{self.endpoint.path}")
    assert response.status_code == 200, f"GET {self.endpoint.path} returned {{response.status_code}}, expected 200"

    # Analytics endpoints return {{"result": value}}
    body = response.json()
    assert isinstance(body, dict) and "result" in body, f"Analytics endpoint {self.endpoint.path} should return {{{{'result': value}}}}, got {{body}}"
    result = body["result"]

    # For endpoints returning numbers, verify type (if result is not None)
    if result is not None and result != '':
        returns = "{self.endpoint.returns}"
        if returns == "int":
            assert isinstance(result, int), f"Analytics endpoint {self.endpoint.path} should return int, got {{type(result).__name__}}: {{result}}"
        elif returns == "float":
            assert isinstance(result, (int, float)), f"Analytics endpoint {self.endpoint.path} should return float, got {{type(result).__name__}}: {{result}}"

    return True
'''


@dataclass
class TestAnalyticsEndpointDeleted(TestSpec):
    endpoint_path: str

    def generate_code(self) -> str:
        # Generate test name from path: /analytics/tasks/score/sum -> analytics_tasks_score_sum
        test_name = self.endpoint_path.replace("/", "_").replace("-", "_").strip("_")
        return f'''@feedback_message("Analytics endpoint {self.endpoint_path} deletion test failed")
def test_{test_name}_deleted(self):
    """Test that analytics endpoint {self.endpoint_path} is deleted"""
    # Test endpoint returns 404
    response = self.client.get(f"{self.endpoint_path}")
    assert response.status_code == 404, f"GET {self.endpoint_path} returned {{response.status_code}}, expected 404 (endpoint should be deleted)"

    return True
'''


# Original test specifications
@dataclass
class CRUDTestSpec(TestSpec):
    """Test specification for CRUD operations on an entity"""

    entity: EntityDef
    test_data: Dict[str, Any]

    def _update_step(self) -> str:
        """Return the UPDATE step's mutation of `name`, fitted to the field's own constraints."""
        field_def = self.entity.fields.get("name")
        if field_def is None or field_def.type != "string":
            return ""
        return f'    update_data["name"] = {_safe_string("Updated Name", field_def)!r}\n'

    def generate_code(self) -> str:
        entity_name = self.entity.name
        entity_lower = entity_name.lower()

        return f'''@feedback_message("CRUD test for {entity_name} failed")
def test_{entity_lower}_crud(client):
    """Test CRUD operations for {entity_name}"""
    # Test CREATE
    data = {self.test_data}
    response = client.post("/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"CREATE failed: POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Test READ
    entity_id = data["id"]
    response = client.get(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code == 200, f"READ failed: GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200"

    # Test UPDATE
    update_data = data.copy()
{self._update_step()}    response = client.patch(f"/{entity_lower}/{{entity_id}}", json=update_data)
    assert response.status_code in [200, 204], f"UPDATE failed: PATCH /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200 or 204"

    # Test DELETE
    response = client.delete(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code in [200, 204], f"DELETE failed: DELETE /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200 or 204"

    # Verify deletion
    response = client.get(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code == 404, f"After DELETE, GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 404"
'''

    def generate_standalone_code(self) -> str:
        """Generate standalone test code with /reset call for test isolation"""
        entity_name = self.entity.name
        entity_lower = entity_name.lower()

        return f'''@feedback_message("CRUD test for {entity_name} failed")
def test_{entity_lower}_crud(client):
    """Test CRUD operations for {entity_name}"""
    # Reset database for clean state
    # Note: Server must implement POST /reset endpoint
    reset_response = client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

    # Test CREATE
    data = {self.test_data}
    response = client.post("/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"CREATE failed: POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Test READ
    entity_id = data["id"]
    response = client.get(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code == 200, f"READ failed: GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200"

    # Test UPDATE
    update_data = data.copy()
{self._update_step()}    response = client.patch(f"/{entity_lower}/{{entity_id}}", json=update_data)
    assert response.status_code in [200, 204], f"UPDATE failed: PATCH /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200 or 204"

    # Test DELETE
    response = client.delete(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code in [200, 204], f"DELETE failed: DELETE /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200 or 204"

    # Verify deletion
    response = client.get(f"/{entity_lower}/{{entity_id}}")
    assert response.status_code == 404, f"After DELETE, GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 404"
'''


@dataclass
class AnalyticsEndpointTestSpec(TestSpec):
    """Enhanced test specification for analytics endpoint correctness"""

    endpoint: AnalyticsEndpoint
    operation_info: 'OperationInfo'
    test_cases: List['OperationTestCase']

    @classmethod
    def create(cls, endpoint: AnalyticsEndpoint, ir=None) -> 'AnalyticsEndpointTestSpec':
        """Factory method using operation testing logic"""
        from .operation_test import parse_operation, generate_test_cases

        op_info = parse_operation(endpoint)
        test_cases = generate_test_cases(op_info, ir)

        # Generate test name from path: /analytics/tasks/score/sum -> analytics_tasks_score_sum
        test_name = endpoint.path.replace("/", "_").replace("-", "_").strip("_")

        return cls(
            name=f"test_{test_name}_correctness",
            description=f"Test {endpoint.path} calculation correctness",
            endpoint=endpoint,
            operation_info=op_info,
            test_cases=test_cases
        )
    
    def generate_code(self) -> str:
        """Generate test code with multiple test cases for correctness verification"""
        # Generate test name from path: /analytics/tasks/score/sum -> analytics_tasks_score_sum
        test_name_base = self.endpoint.path.replace("/", "_").replace("-", "_").strip("_")
        test_functions = []
        
        for test_case in self.test_cases:
            # Generate setup code for test data
            setup_code = ""
            cleanup_code = ""
            entity_ids = []
            
            for i, entity_data in enumerate(test_case.setup_data):
                entity_id = entity_data.get('id', f'test_{i}')
                entity_ids.append(entity_id)
                setup_code += f"""    # Setup entity {i + 1}
    entity_data_{i} = {entity_data}
    response = client.post("/{self.operation_info.entity_name.lower()}", json=entity_data_{i})
    assert response.status_code in [200, 201], f"Failed to create {self.operation_info.entity_name} entity {i + 1}, got code {{response.status_code}}, content: {{str(response.content)[:200]}}"
"""
            
            # Generate cleanup code to remove created entities
            if entity_ids:
                cleanup_code = f"""    
    # Cleanup created entities
    for entity_id in {entity_ids}:
        client.delete("/{self.operation_info.entity_name.lower()}/{{entity_id}}")"""
            
            # Generate verification code with proper tolerance handling
            tolerance_check = ""
            if test_case.tolerance is not None:
                tolerance_check = f"abs(result - expected) < {test_case.tolerance}"
            else:
                tolerance_check = "result == expected"

            verify_code = f"""    # Verify result
    expected = {test_case.expected_result!r}
    # Empty responses (None or "") are valid for operations on empty collections
    if result is None or result == "":
        # For empty responses, accept if expected is None, 0, or ""
        assert expected is None or expected == 0 or expected == "", f"Analytics endpoint returned empty result but expected {{expected}}"
    elif expected is None:
        assert result is None or result == 0 or result == "", f"Analytics endpoint returned {{result}} but expected None/0/empty"
    else:
        assert {tolerance_check}, f"Analytics calculation incorrect: got {{result}}, expected {{expected}}\""""

            test_func = f'''@feedback_message("Analytics endpoint {self.endpoint.path} test failed: {test_case.description}")
def test_{test_name_base}_{test_case.name}(client, clean_database):
    """Test {test_name_base}: {test_case.description}"""
{setup_code}

    # Call analytics endpoint
    response = client.get("{self.endpoint.path}")
    assert response.status_code == 200, f"GET {self.endpoint.path} returned {{response.status_code}}, expected 200"

    # Analytics endpoints return {{"result": value}}
    body = response.json()
    assert isinstance(body, dict) and "result" in body, f"Analytics endpoint {self.endpoint.path} should return {{{{'result': value}}}}, got {{body}}"
    result = body["result"]

{verify_code}{cleanup_code}
'''
            test_functions.append(test_func)

        return '\n\n'.join(test_functions)

    def generate_standalone_code(self) -> str:
        """Generate standalone test code without pytest fixtures"""
        # Generate test name from path: /analytics/tasks/score/sum -> analytics_tasks_score_sum
        test_name_base = self.endpoint.path.replace("/", "_").replace("-", "_").strip("_")
        test_functions = []

        for test_case in self.test_cases:
            # Generate setup code for test data
            setup_code = ""
            cleanup_code = ""
            entity_ids = []

            for i, entity_data in enumerate(test_case.setup_data):
                entity_id = entity_data.get('id', f'test_{i}')
                entity_ids.append(entity_id)
                setup_code += f"""    # Setup entity {i + 1}
    entity_data_{i} = {entity_data}
    response = client.post("/{self.operation_info.entity_name.lower()}", json=entity_data_{i})
    assert response.status_code in [200, 201], f"Failed to create {self.operation_info.entity_name} entity {i + 1}, got code {{response.status_code}}, content: {{str(response.content)[:200]}}"
"""

            # Generate verification code with proper tolerance handling
            tolerance_check = ""
            if test_case.tolerance is not None:
                tolerance_check = f"abs(result - expected) < {test_case.tolerance}"
            else:
                tolerance_check = "result == expected"

            verify_code = f"""    # Verify result
    expected = {test_case.expected_result!r}
    # Empty responses (None or "") are valid for operations on empty collections
    if result is None or result == "":
        # For empty responses, accept if expected is None, 0, or ""
        assert expected is None or expected == 0 or expected == "", f"Analytics endpoint returned empty result but expected {{expected}}"
    elif expected is None:
        assert result is None or result == 0 or result == "", f"Analytics endpoint returned {{result}} but expected None/0/empty"
    else:
        assert {tolerance_check}, f"Analytics calculation incorrect: got {{result}}, expected {{expected}}\""""

            test_func = f'''@feedback_message("Analytics endpoint {self.endpoint.path} test failed: {test_case.description}")
def test_{test_name_base}_{test_case.name}(client):
    """Test {test_name_base}: {test_case.description}"""
    # Reset database for clean state
    # Note: Server must implement POST /reset endpoint
    reset_response = client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

{setup_code}

    # Call analytics endpoint
    response = client.get("{self.endpoint.path}")
    assert response.status_code == 200, f"GET {self.endpoint.path} returned {{response.status_code}}, expected 200"

    # Analytics endpoints return {{"result": value}}
    body = response.json()
    assert isinstance(body, dict) and "result" in body, f"Analytics endpoint {self.endpoint.path} should return {{{{'result': value}}}}, got {{body}}"
    result = body["result"]

{verify_code}
'''
            test_functions.append(test_func)

        return '\n\n'.join(test_functions)


@dataclass
class BulkTestSpec(TestSpec):
    """Test specification for bulk operations"""

    entity: EntityDef
    test_data_template: Dict[str, Any]
    count: int = 10

    def generate_code(self) -> str:
        entity_name = self.entity.name
        entity_lower = entity_name.lower()

        return f'''@feedback_message("Bulk operations test for {entity_name} failed")
def test_{entity_lower}_bulk_operations(client):
    """Test bulk operations for {entity_name}"""
    created_ids = []

    # Create multiple entities
    for i in range({self.count}):
        data = {self.test_data_template}
        data["id"] = f"bulk_{{i}}_{{random_id()}}"
        response = client.post("/{entity_lower}", json=data)
        assert response.status_code in [200, 201], f"Bulk CREATE failed for entity {{i}}, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"
        created_ids.append(data["id"])

    # Verify all exist
    for entity_id in created_ids:
        response = client.get(f"/{entity_lower}/{{entity_id}}")
        assert response.status_code == 200, f"Bulk READ failed, GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200"

    # Clean up
    for entity_id in created_ids:
        response = client.delete(f"/{entity_lower}/{{entity_id}}")
        assert response.status_code in [200, 204], f"Bulk DELETE failed, DELETE /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200 or 204"
'''

    def generate_standalone_code(self) -> str:
        """Generate standalone test code with /reset call for test isolation"""
        entity_name = self.entity.name
        entity_lower = entity_name.lower()

        return f'''@feedback_message("Bulk operations test for {entity_name} failed")
def test_{entity_lower}_bulk_operations(client):
    """Test bulk operations for {entity_name}"""
    # Reset database for clean state
    # Note: Server must implement POST /reset endpoint
    reset_response = client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

    created_ids = []

    # Create multiple entities
    for i in range({self.count}):
        data = {self.test_data_template}
        data["id"] = f"bulk_{{i}}_{{random_id()}}"
        response = client.post("/{entity_lower}", json=data)
        assert response.status_code in [200, 201], f"Bulk CREATE failed for entity {{i}}, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"
        created_ids.append(data["id"])

    # Verify all exist
    for entity_id in created_ids:
        response = client.get(f"/{entity_lower}/{{entity_id}}")
        assert response.status_code == 200, f"Bulk READ failed, GET /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200"

    # Clean up
    for entity_id in created_ids:
        response = client.delete(f"/{entity_lower}/{{entity_id}}")
        assert response.status_code in [200, 204], f"Bulk DELETE failed, DELETE /{entity_lower}/{{entity_id}} returned {{response.status_code}}, expected 200 or 204"
'''


@dataclass
class RelationshipTestSpec(TestSpec):
    """Test specification for relationship consistency"""

    primary_entity: EntityDef
    related_entity: EntityDef
    relationship_field: str

    def generate_code(self) -> str:
        primary_lower = self.primary_entity.name.lower()
        related_lower = self.related_entity.name.lower()

        return f'''@feedback_message("Relationship test between {self.primary_entity.name} and {self.related_entity.name} failed")
def test_{primary_lower}_{related_lower}_relationship(client):
    """Test relationship between {self.primary_entity.name} and {self.related_entity.name}"""
    # Create related entity first
    related_data = generate_test_data("{self.related_entity.name}")
    response = client.post("/{related_lower}", json=related_data)
    assert response.status_code in [200, 201], f"Failed to create {self.related_entity.name}, POST /{related_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Create primary entity with relationship
    primary_data = generate_test_data("{self.primary_entity.name}")
    primary_data["{self.relationship_field}"] = related_data["id"]
    response = client.post("/{primary_lower}", json=primary_data)
    assert response.status_code in [200, 201], f"Failed to create {self.primary_entity.name} with relationship, POST /{primary_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Verify relationship
    response = client.get(f"/{primary_lower}/{{primary_data['id']}}")
    assert response.status_code == 200, f"Failed to read {self.primary_entity.name}, GET /{primary_lower}/{{primary_data['id']}} returned {{response.status_code}}, expected 200"
    result = response.json()
    assert result["{self.relationship_field}"] == related_data["id"], f"Relationship field '{self.relationship_field}' has value {{result.get('{self.relationship_field}')}}, expected {{related_data['id']}}"
'''

    def generate_standalone_code(self) -> str:
        """Generate standalone test code with /reset call for test isolation"""
        primary_lower = self.primary_entity.name.lower()
        related_lower = self.related_entity.name.lower()

        return f'''@feedback_message("Relationship test between {self.primary_entity.name} and {self.related_entity.name} failed")
def test_{primary_lower}_{related_lower}_relationship(client):
    """Test relationship between {self.primary_entity.name} and {self.related_entity.name}"""
    # Reset database for clean state
    # Note: Server must implement POST /reset endpoint
    reset_response = client.post("/reset", json={{}})
    if reset_response.status_code not in [200, 204]:
        # If reset not supported, skip this check
        pass

    # Create related entity first
    related_data = generate_test_data("{self.related_entity.name}")
    response = client.post("/{related_lower}", json=related_data)
    assert response.status_code in [200, 201], f"Failed to create {self.related_entity.name}, POST /{related_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Create primary entity with relationship
    primary_data = generate_test_data("{self.primary_entity.name}")
    primary_data["{self.relationship_field}"] = related_data["id"]
    response = client.post("/{primary_lower}", json=primary_data)
    assert response.status_code in [200, 201], f"Failed to create {self.primary_entity.name} with relationship, POST /{primary_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Verify relationship
    response = client.get(f"/{primary_lower}/{{primary_data['id']}}")
    assert response.status_code == 200, f"Failed to read {self.primary_entity.name}, GET /{primary_lower}/{{primary_data['id']}} returned {{response.status_code}}, expected 200"
    result = response.json()
    assert result["{self.relationship_field}"] == related_data["id"], f"Relationship field '{self.relationship_field}' has value {{result.get('{self.relationship_field}')}}, expected {{related_data['id']}}"
'''


def _valid_float_at_bound(field_def: FieldDef, bound: float, epsilon: float) -> float:
    """Return a float just inside `bound`, clamped to stay inside the field's other bound."""
    value = float(bound) + epsilon
    if field_def.minimum is not None and value < float(field_def.minimum):
        return float(bound)
    if field_def.maximum is not None and value > float(field_def.maximum):
        return float(bound)
    return value


@dataclass
class ValidationTestSpec(TestSpec):
    """Test specification for field validation - generates all validation tests for an entity"""

    entity: EntityDef
    enums: Dict[str, Any]  # EnumType dict for enum validation

    def generate_code(self) -> str:
        """Generate pytest validation tests"""
        test_functions = []

        for field_name, field_def in self.entity.fields.items():
            if field_def.primary:
                continue  # Skip id field

            # Numeric min/max validation
            if field_def.type in ['int', 'float']:
                if field_def.minimum is not None:
                    test_functions.append(self._gen_below_min_test(field_name, field_def, standalone=False))
                if field_def.maximum is not None:
                    test_functions.append(self._gen_above_max_test(field_name, field_def, standalone=False))

            # Datetime validation
            if field_def.type == 'datetime':
                test_functions.append(self._gen_invalid_datetime_format_test(field_name, field_def, standalone=False))
                if field_def.minimum is not None:
                    test_functions.append(self._gen_datetime_below_min_test(field_name, field_def, standalone=False))
                if field_def.maximum is not None:
                    test_functions.append(self._gen_datetime_above_max_test(field_name, field_def, standalone=False))

            # String length validation
            if field_def.type == 'string' and field_def.max_len:
                test_functions.append(self._gen_too_long_test(field_name, field_def, standalone=False))
            if field_def.type == 'string' and field_def.min_len and field_def.min_len > 0:
                test_functions.append(self._gen_too_short_test(field_name, field_def, standalone=False))

            # Enum validation (if field type is an enum)
            if isinstance(field_def.type, str) and field_def.type in self.enums:
                test_functions.append(self._gen_invalid_enum_test(field_name, field_def, standalone=False))

            # Required field validation (skip reference, list, and fields with defaults)
            is_reference = isinstance(field_def.type, RefType)
            is_list = isinstance(field_def.type, ListType)
            has_default = field_def.default is not None
            if field_def.required and not field_def.nullable and not is_reference and not is_list and not has_default:
                test_functions.append(self._gen_missing_required_test(field_name, field_def, standalone=False))

            # Default value test
            if has_default and not is_reference and not is_list:
                test_functions.append(self._gen_default_value_test(field_name, field_def, standalone=False))

            # Nullable field tests
            if field_def.nullable and not is_reference and not is_list:
                test_functions.append(self._gen_nullable_accepts_null_test(field_name, field_def, standalone=False))
            if field_def.required and not field_def.nullable and not is_reference and not is_list:
                test_functions.append(self._gen_non_nullable_rejects_null_test(field_name, field_def, standalone=False))

            # Wrong type validation
            if field_def.type in ['int', 'float', 'bool', 'string', 'datetime']:
                test_functions.append(self._gen_wrong_type_test(field_name, field_def, standalone=False))

        return '\n\n'.join(test_functions)

    def generate_standalone_code(self) -> str:
        """Generate standalone validation tests"""
        test_functions = []

        for field_name, field_def in self.entity.fields.items():
            if field_def.primary:
                continue  # Skip id field

            # Numeric min/max validation
            if field_def.type in ['int', 'float']:
                if field_def.minimum is not None:
                    test_functions.append(self._gen_below_min_test(field_name, field_def, standalone=True))
                if field_def.maximum is not None:
                    test_functions.append(self._gen_above_max_test(field_name, field_def, standalone=True))

            # Datetime validation
            if field_def.type == 'datetime':
                test_functions.append(self._gen_invalid_datetime_format_test(field_name, field_def, standalone=True))
                if field_def.minimum is not None:
                    test_functions.append(self._gen_datetime_below_min_test(field_name, field_def, standalone=True))
                if field_def.maximum is not None:
                    test_functions.append(self._gen_datetime_above_max_test(field_name, field_def, standalone=True))

            # String length validation
            if field_def.type == 'string' and field_def.max_len:
                test_functions.append(self._gen_too_long_test(field_name, field_def, standalone=True))
            if field_def.type == 'string' and field_def.min_len and field_def.min_len > 0:
                test_functions.append(self._gen_too_short_test(field_name, field_def, standalone=True))

            # Enum validation
            if isinstance(field_def.type, str) and field_def.type in self.enums:
                test_functions.append(self._gen_invalid_enum_test(field_name, field_def, standalone=True))

            # Required field validation (skip reference, list, and fields with defaults)
            is_reference = isinstance(field_def.type, RefType)
            is_list = isinstance(field_def.type, ListType)
            has_default = field_def.default is not None
            if field_def.required and not field_def.nullable and not is_reference and not is_list and not has_default:
                test_functions.append(self._gen_missing_required_test(field_name, field_def, standalone=True))

            # Default value test
            if has_default and not is_reference and not is_list:
                test_functions.append(self._gen_default_value_test(field_name, field_def, standalone=True))

            # Nullable field tests
            if field_def.nullable and not is_reference and not is_list:
                test_functions.append(self._gen_nullable_accepts_null_test(field_name, field_def, standalone=True))
            if field_def.required and not field_def.nullable and not is_reference and not is_list:
                test_functions.append(self._gen_non_nullable_rejects_null_test(field_name, field_def, standalone=True))

            # Wrong type validation
            if field_def.type in ['int', 'float', 'bool', 'string', 'datetime']:
                test_functions.append(self._gen_wrong_type_test(field_name, field_def, standalone=True))

        return '\n\n'.join(test_functions)

    def _gen_below_min_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for value below minimum"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid data with minimum value
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'

        if field_def.type == 'int':
            valid_data[field_name] = int(field_def.minimum)
        else:
            valid_data[field_name] = _valid_float_at_bound(field_def, field_def.minimum, 1e-4)

        # Invalid data below minimum
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        if field_def.type == 'int':
            invalid_data[field_name] = int(field_def.minimum) - 1
        else:  # float
            invalid_data[field_name] = float(field_def.minimum) - 0.1

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (minimum: {field_def.minimum})")
def test_{entity_lower}_{field_name}_below_min(client):
    """Test {field_name} below minimum is rejected"""
{reset_code}    # Valid data at minimum
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid data at minimum rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data below minimum
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Invalid data below minimum accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_above_max_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for value above maximum"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid data at maximum
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'

        if field_def.type == 'int':
            valid_data[field_name] = int(field_def.maximum)
        else:
            valid_data[field_name] = _valid_float_at_bound(field_def, field_def.maximum, -1e-4)

        # Invalid data above maximum
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        if field_def.type == 'int':
            invalid_data[field_name] = int(field_def.maximum) + 1
        else:  # float
            invalid_data[field_name] = float(field_def.maximum) + 0.1

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (maximum: {field_def.maximum})")
def test_{entity_lower}_{field_name}_above_max(client):
    """Test {field_name} above maximum is rejected"""
{reset_code}    # Valid data at maximum
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid data at maximum rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data above maximum
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Invalid data above maximum accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_invalid_datetime_format_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for invalid datetime format"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid_dt'
        invalid_data[field_name] = 'not-a-datetime'

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (datetime format)")
def test_{entity_lower}_{field_name}_invalid_datetime(client):
    """Test {field_name} with invalid datetime format is rejected"""
{reset_code}    # Invalid datetime format
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Invalid datetime format accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_datetime_below_min_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for datetime below minimum"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid data at minimum
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'
        valid_data[field_name] = field_def.minimum

        # Invalid data: 1 second before minimum
        dt_min = _dt.strptime(field_def.minimum, "%Y-%m-%d %H:%M:%S")
        below_min = (dt_min - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        invalid_data[field_name] = below_min

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (minimum: {field_def.minimum})")
def test_{entity_lower}_{field_name}_before_min(client):
    """Test {field_name} before minimum datetime is rejected"""
{reset_code}    # Valid data at minimum
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid data at minimum rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data before minimum
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Datetime before minimum accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_datetime_above_max_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for datetime above maximum"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid data at maximum
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'
        valid_data[field_name] = field_def.maximum

        # Invalid data: 1 second after maximum
        dt_max = _dt.strptime(field_def.maximum, "%Y-%m-%d %H:%M:%S")
        above_max = (dt_max + timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        invalid_data[field_name] = above_max

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (maximum: {field_def.maximum})")
def test_{entity_lower}_{field_name}_after_max(client):
    """Test {field_name} after maximum datetime is rejected"""
{reset_code}    # Valid data at maximum
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid data at maximum rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data after maximum
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Datetime after maximum accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_too_long_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for string exceeding max_length"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid data at max length
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'
        valid_data[field_name] = 'A' * field_def.max_len

        # Invalid data exceeding max length
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        invalid_data[field_name] = 'A' * (field_def.max_len + 1)

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (max_length: {field_def.max_len})")
def test_{entity_lower}_{field_name}_too_long(client):
    """Test {field_name} exceeding max_length is rejected"""
{reset_code}    # Valid data at max length
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid data at max length rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data exceeding max length
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Invalid data exceeding max length accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_too_short_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for string below min_length"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid data at min length
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'
        valid_data[field_name] = 'A' * field_def.min_len

        # Invalid data below min length
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        invalid_data[field_name] = 'A' * (field_def.min_len - 1) if field_def.min_len > 0 else ''

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (min_length: {field_def.min_len})")
def test_{entity_lower}_{field_name}_too_short(client):
    """Test {field_name} below min_length is rejected"""
{reset_code}    # Valid data at min length
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid data at min length rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data below min length
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Invalid data below min length accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_invalid_enum_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for invalid enum value"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)
        enum_type = self.enums[field_def.type]

        # Valid data with first enum value
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'
        valid_data[field_name] = enum_type.values[0]

        # Invalid data with non-enum value
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        invalid_data[field_name] = 'invalid_enum_value'

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (enum validation)")
def test_{entity_lower}_{field_name}_invalid_enum(client):
    """Test {field_name} with invalid enum value is rejected"""
{reset_code}    # Valid data with valid enum value
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid enum value rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data with invalid enum value
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Invalid enum value accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_missing_required_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for missing required field"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Valid complete data
        valid_data = base_data.copy()
        valid_data['id'] = 'test_valid'

        # Invalid data missing required field
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        del invalid_data[field_name]

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (required field)")
def test_{entity_lower}_{field_name}_required(client):
    """Test {field_name} is required"""
{reset_code}    # Valid complete data
    valid_data = {valid_data}
    response = client.post("/{entity_lower}", json=valid_data)
    assert response.status_code in [200, 201], f"Valid complete data rejected, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Invalid data missing required field
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Data missing required field accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_nullable_accepts_null_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test that setting a nullable field to null is accepted"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        data_with_null = base_data.copy()
        data_with_null['id'] = 'test_null'
        data_with_null[field_name] = None

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Nullable test for field {self.entity.name}.{field_name} failed (should accept null)")
def test_{entity_lower}_{field_name}_accepts_null(client):
    """Test {field_name} accepts null value (field is nullable)"""
{reset_code}    # Create entity with null value for nullable field
    data = {data_with_null}
    response = client.post("/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Nullable field {field_name} should accept null, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Verify null was stored
    response = client.get(f"/{entity_lower}/{{data['id']}}")
    assert response.status_code == 200
    result = response.json()
    assert result.get("{field_name}") is None, f"Expected null for {field_name}, got {{result.get('{field_name}')}}"
'''

    def _gen_non_nullable_rejects_null_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test that setting a non-nullable required field to null is rejected"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        data_with_null = base_data.copy()
        data_with_null['id'] = 'test_null_reject'
        data_with_null[field_name] = None

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Non-nullable test for field {self.entity.name}.{field_name} failed (should reject null)")
def test_{entity_lower}_{field_name}_rejects_null(client):
    """Test {field_name} rejects null value (field is required and non-nullable)"""
{reset_code}    # Try to create entity with null for non-nullable field
    data = {data_with_null}
    response = client.post("/{entity_lower}", json=data)
    assert response.status_code in [400, 422], f"Non-nullable field {field_name} should reject null, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_wrong_type_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test for wrong field type"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Determine wrong type value based on expected type
        if field_def.type == 'int':
            wrong_value = 'not_an_integer'
        elif field_def.type == 'float':
            wrong_value = 'not_a_float'
        elif field_def.type == 'bool':
            wrong_value = 'not_a_boolean'
        elif field_def.type == 'string':
            wrong_value = 12345  # number instead of string
        elif field_def.type == 'datetime':
            wrong_value = 12345  # number instead of datetime string
        else:
            wrong_value = 'wrong_type'

        # Invalid data with wrong type
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid'
        invalid_data[field_name] = wrong_value

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Validation test for field {self.entity.name}.{field_name} failed (type: {field_def.type})")
def test_{entity_lower}_{field_name}_wrong_type(client):
    """Test {field_name} with wrong type is rejected"""
{reset_code}    # Invalid data with wrong type
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    assert response.status_code in [400, 422], f"Data with wrong type accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400 or 422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_default_value_test(self, field_name: str, field_def: FieldDef, standalone: bool) -> str:
        """Generate test that verifies default value is applied when field is omitted"""
        entity_lower = self.entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.enums)

        # Data with the field omitted
        data_without = base_data.copy()
        data_without['id'] = 'test_default'
        del data_without[field_name]

        default_value = field_def.default

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Default value test for field {self.entity.name}.{field_name} failed (expected default: {default_value})")
def test_{entity_lower}_{field_name}_default_value(client):
    """Test {field_name} uses default value when omitted"""
{reset_code}    # Create entity without {field_name} - should use default
    data = {data_without}
    response = client.post("/{entity_lower}", json=data)
    assert response.status_code in [200, 201], f"POST /{entity_lower} without {field_name} returned {{response.status_code}}, expected 200 or 201 (field has default value). Content: {{str(response.content)[:200]}}"

    # Read back and verify default was applied
    response = client.get(f"/{entity_lower}/{{data['id']}}")
    assert response.status_code == 200, f"GET /{entity_lower}/{{data['id']}} returned {{response.status_code}}, expected 200"
    result = response.json()
    assert str(result.get("{field_name}")) == str({repr(default_value)}), f"Expected default value {repr(default_value)} for {field_name}, got {{result.get('{field_name}')}}"
'''


@dataclass
class ReferenceIntegrityTestSpec(TestSpec):
    """Test specification for reference integrity - validates references and deletion behavior"""

    entity: EntityDef
    ir: IR  # Need full IR to look up referenced entities

    def generate_code(self) -> str:
        """Generate pytest reference integrity tests"""
        test_functions = []

        for field_name, field_def in self.entity.fields.items():
            if field_def.primary:
                continue  # Skip id field

            # Handle single reference fields
            if isinstance(field_def.type, RefType):
                ref_entity_name = field_def.type.entity
                if ref_entity_name in self.ir.entities:
                    ref_entity = self.ir.entities[ref_entity_name]

                    # Test invalid reference
                    test_functions.append(self._gen_invalid_ref_test(field_name, field_def, ref_entity, standalone=False))

                    # Test deletion behavior
                    test_functions.append(self._gen_deletion_behavior_test(field_name, field_def, ref_entity, standalone=False))

            # Handle list of references
            elif isinstance(field_def.type, ListType) and isinstance(field_def.type.of, RefType):
                ref_entity_name = field_def.type.of.entity
                if ref_entity_name in self.ir.entities:
                    ref_entity = self.ir.entities[ref_entity_name]

                    # Test invalid reference in list
                    test_functions.append(self._gen_invalid_ref_list_test(field_name, field_def, ref_entity, standalone=False))

                    # Test deletion behavior for list
                    test_functions.append(self._gen_deletion_list_behavior_test(field_name, field_def, ref_entity, standalone=False))

        return '\n\n'.join(test_functions)

    def generate_standalone_code(self) -> str:
        """Generate standalone reference integrity tests"""
        test_functions = []

        for field_name, field_def in self.entity.fields.items():
            if field_def.primary:
                continue  # Skip id field

            # Handle single reference fields
            if isinstance(field_def.type, RefType):
                ref_entity_name = field_def.type.entity
                if ref_entity_name in self.ir.entities:
                    ref_entity = self.ir.entities[ref_entity_name]

                    # Test invalid reference
                    test_functions.append(self._gen_invalid_ref_test(field_name, field_def, ref_entity, standalone=True))

                    # Test deletion behavior
                    test_functions.append(self._gen_deletion_behavior_test(field_name, field_def, ref_entity, standalone=True))

            # Handle list of references
            elif isinstance(field_def.type, ListType) and isinstance(field_def.type.of, RefType):
                ref_entity_name = field_def.type.of.entity
                if ref_entity_name in self.ir.entities:
                    ref_entity = self.ir.entities[ref_entity_name]

                    # Test invalid reference in list
                    test_functions.append(self._gen_invalid_ref_list_test(field_name, field_def, ref_entity, standalone=True))

                    # Test deletion behavior for list
                    test_functions.append(self._gen_deletion_list_behavior_test(field_name, field_def, ref_entity, standalone=True))

        return '\n\n'.join(test_functions)

    def _gen_invalid_ref_test(self, field_name: str, field_def: FieldDef, ref_entity: EntityDef, standalone: bool) -> str:
        """Generate test for invalid reference ID"""
        entity_lower = self.entity.name.lower()
        ref_entity_lower = ref_entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.ir.enums)

        # Try to create entity with non-existent reference
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid_ref'
        invalid_data[field_name] = 'nonexistent_id_12345'

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Reference validation test failed for {self.entity.name}.{field_name} (references {ref_entity.name})")
def test_{entity_lower}_{field_name}_invalid_ref(client):
    """Test {field_name} with invalid reference ID is rejected"""
{reset_code}    # Try to create entity with non-existent reference
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    # Should reject invalid reference with 400, 404, or 422
    assert response.status_code in [400, 404, 422], f"Entity with invalid reference accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400/404/422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_deletion_behavior_test(self, field_name: str, field_def: FieldDef, ref_entity: EntityDef, standalone: bool) -> str:
        """Generate test for deletion behavior based on nullable/required/on_delete"""
        entity_lower = self.entity.name.lower()
        ref_entity_lower = ref_entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.ir.enums)
        ref_data = generate_entity_test_data(ref_entity, enums=self.ir.enums)

        # Determine expected behavior
        on_delete = field_def.relation.on_delete if field_def.relation else 'restrict'
        nullable = field_def.nullable
        required = field_def.required

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        # Prioritize explicit on_delete policy over nullable/required inference
        # Case 1: on_delete is set_null (or nullable/optional reference)
        if on_delete == 'set_null' or nullable or not required:
            return f'''@feedback_message("Deletion behavior test failed for {self.entity.name}.{field_name} (expected: set to null)")
def test_{entity_lower}_{field_name}_deletion_sets_null(client):
    """Test deleting referenced entity sets {field_name} to null"""
{reset_code}    # Create referenced entity
    ref_data = {ref_data}
    ref_data['id'] = 'ref_to_delete'
    response = client.post("/{ref_entity_lower}", json=ref_data)
    assert response.status_code in [200, 201], f"Failed to create {ref_entity.name}, POST /{ref_entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Create entity with reference
    entity_data = {base_data}
    entity_data['id'] = 'entity_with_ref'
    entity_data['{field_name}'] = 'ref_to_delete'
    response = client.post("/{entity_lower}", json=entity_data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity.name} with reference, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Delete referenced entity
    response = client.delete("/{ref_entity_lower}/ref_to_delete")
    assert response.status_code in [200, 204], f"Failed to delete {ref_entity.name}, DELETE /{ref_entity_lower}/ref_to_delete returned {{response.status_code}}, expected 200 or 204"

    # Check that reference was set to null
    response = client.get("/{entity_lower}/entity_with_ref")
    assert response.status_code == 200, f"Failed to read {self.entity.name}, GET /{entity_lower}/entity_with_ref returned {{response.status_code}}, expected 200"
    result = response.json()
    assert result['{field_name}'] is None, f"Reference field '{field_name}' should be null after deletion, got: {{result.get('{field_name}')}}"
'''

        # Case 2: Required non-nullable reference
        elif on_delete == 'cascade':
            # Cascade delete - both entities should be deleted
            return f'''@feedback_message("Deletion behavior test failed for {self.entity.name}.{field_name} (expected: cascade delete)")
def test_{entity_lower}_{field_name}_deletion_cascades(client):
    """Test deleting referenced entity cascades to delete {self.entity.name}"""
{reset_code}    # Create referenced entity
    ref_data = {ref_data}
    ref_data['id'] = 'ref_to_delete'
    response = client.post("/{ref_entity_lower}", json=ref_data)
    assert response.status_code in [200, 201], f"Failed to create {ref_entity.name}, POST /{ref_entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Create entity with reference
    entity_data = {base_data}
    entity_data['id'] = 'entity_with_ref'
    entity_data['{field_name}'] = 'ref_to_delete'
    response = client.post("/{entity_lower}", json=entity_data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity.name} with reference, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Delete referenced entity (should cascade)
    response = client.delete("/{ref_entity_lower}/ref_to_delete")
    assert response.status_code in [200, 204], f"Failed to delete {ref_entity.name}, DELETE /{ref_entity_lower}/ref_to_delete returned {{response.status_code}}, expected 200 or 204"

    # Check that referencing entity was also deleted
    response = client.get("/{entity_lower}/entity_with_ref")
    assert response.status_code == 404, f"Cascade delete failed: {self.entity.name} still exists, GET /{entity_lower}/entity_with_ref returned {{response.status_code}}, expected 404"
'''
        else:
            # Restrict - deletion should be blocked
            return f'''@feedback_message("Deletion behavior test failed for {self.entity.name}.{field_name} (expected: restrict deletion)")
def test_{entity_lower}_{field_name}_deletion_restricted(client):
    """Test deleting referenced entity is restricted when {field_name} references it"""
{reset_code}    # Create referenced entity
    ref_data = {ref_data}
    ref_data['id'] = 'ref_to_delete'
    response = client.post("/{ref_entity_lower}", json=ref_data)
    assert response.status_code in [200, 201], f"Failed to create {ref_entity.name}, POST /{ref_entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Create entity with reference
    entity_data = {base_data}
    entity_data['id'] = 'entity_with_ref'
    entity_data['{field_name}'] = 'ref_to_delete'
    response = client.post("/{entity_lower}", json=entity_data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity.name} with reference, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Try to delete referenced entity (should be blocked)
    response = client.delete("/{ref_entity_lower}/ref_to_delete")
    # Should fail with 400 or 409 (conflict)
    assert response.status_code in [400, 409, 422], f"Deletion should be restricted but was allowed, DELETE /{ref_entity_lower}/ref_to_delete returned {{response.status_code}}, expected 400/409/422"

    # Verify referenced entity still exists
    response = client.get("/{ref_entity_lower}/ref_to_delete")
    assert response.status_code == 200, f"Referenced entity was deleted despite restriction, GET /{ref_entity_lower}/ref_to_delete returned {{response.status_code}}, expected 200"
'''

    def _gen_invalid_ref_list_test(self, field_name: str, field_def: FieldDef, ref_entity: EntityDef, standalone: bool) -> str:
        """Generate test for invalid reference in list"""
        entity_lower = self.entity.name.lower()
        ref_entity_lower = ref_entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.ir.enums)

        # Try to create entity with list containing non-existent reference
        invalid_data = base_data.copy()
        invalid_data['id'] = 'test_invalid_list_ref'
        invalid_data[field_name] = ['nonexistent_id_12345']

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Reference validation test failed for {self.entity.name}.{field_name} list (references {ref_entity.name})")
def test_{entity_lower}_{field_name}_invalid_list_ref(client):
    """Test {field_name} list with invalid reference ID is rejected"""
{reset_code}    # Try to create entity with list containing non-existent reference
    invalid_data = {invalid_data}
    response = client.post("/{entity_lower}", json=invalid_data)
    # Should reject invalid reference with 400, 404, or 422
    assert response.status_code in [400, 404, 422], f"Entity with invalid reference in list accepted, POST /{entity_lower} returned {{response.status_code}}, expected 400/404/422. Content: {{str(response.content)[:200]}}"
'''

    def _gen_deletion_list_behavior_test(self, field_name: str, field_def: FieldDef, ref_entity: EntityDef, standalone: bool) -> str:
        """Generate test for deletion behavior with list references"""
        entity_lower = self.entity.name.lower()
        ref_entity_lower = ref_entity.name.lower()
        base_data = generate_entity_test_data(self.entity, enums=self.ir.enums)
        ref_data = generate_entity_test_data(ref_entity, enums=self.ir.enums)

        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        # For lists, deleted items should be removed from the list
        return f'''@feedback_message("Deletion behavior test failed for {self.entity.name}.{field_name} list (expected: remove from list)")
def test_{entity_lower}_{field_name}_deletion_updates_list(client):
    """Test deleting referenced entity removes it from {field_name} list"""
{reset_code}    # Create two referenced entities
    ref_data_1 = {ref_data}
    ref_data_1['id'] = 'ref_keep'
    response = client.post("/{ref_entity_lower}", json=ref_data_1)
    assert response.status_code in [200, 201], f"Failed to create first {ref_entity.name}, POST /{ref_entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    ref_data_2 = {ref_data}
    ref_data_2['id'] = 'ref_delete'
    response = client.post("/{ref_entity_lower}", json=ref_data_2)
    assert response.status_code in [200, 201], f"Failed to create second {ref_entity.name}, POST /{ref_entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Create entity with list of both references
    entity_data = {base_data}
    entity_data['id'] = 'entity_with_list'
    entity_data['{field_name}'] = ['ref_keep', 'ref_delete']
    response = client.post("/{entity_lower}", json=entity_data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity.name} with reference list, POST /{entity_lower} returned {{response.status_code}}, expected 200 or 201. Content: {{str(response.content)[:200]}}"

    # Delete one referenced entity
    response = client.delete("/{ref_entity_lower}/ref_delete")
    assert response.status_code in [200, 204], f"Failed to delete {ref_entity.name}, DELETE /{ref_entity_lower}/ref_delete returned {{response.status_code}}, expected 200 or 204"

    # Check that list was updated to remove deleted reference
    response = client.get("/{entity_lower}/entity_with_list")
    assert response.status_code == 200, f"Failed to read {self.entity.name}, GET /{entity_lower}/entity_with_list returned {{response.status_code}}, expected 200"
    result = response.json()
    assert 'ref_delete' not in result['{field_name}'], f"Deleted reference 'ref_delete' still in list '{field_name}': {{result.get('{field_name}')}}"
    assert 'ref_keep' in result['{field_name}'], f"Expected reference 'ref_keep' not in list '{field_name}': {{result.get('{field_name}')}}"
'''


@dataclass
class ActionHappyPathTestSpec(TestSpec):
    """Test that an action succeeds when called from a valid state with conditions met."""
    entity_name: str
    entity_lower: str
    action_name: str
    status_field: str
    from_value: str
    target_value: str
    setup_data: Dict[str, Any]
    effect_assertions: List[str] = None  # list of assertion code strings
    prereq_steps: List[tuple] = None  # list of (endpoint, data) for prerequisite POSTs

    def __post_init__(self):
        if self.effect_assertions is None:
            self.effect_assertions = []
        if self.prereq_steps is None:
            self.prereq_steps = []

    def generate_code(self) -> str:
        return self._gen(standalone=False)

    def generate_standalone_code(self) -> str:
        return self._gen(standalone=True)

    def _gen(self, standalone: bool) -> str:
        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        # Build prerequisite creation code
        prereq_code = ""
        for endpoint, data in self.prereq_steps:
            prereq_code += f"""    response = client.post("{endpoint}", json={data})
    assert response.status_code in [200, 201], f"Failed to create prerequisite at {endpoint}, got {{response.status_code}}"
"""

        # Build effect verification code
        effect_checks = ""
        for assertion in self.effect_assertions:
            effect_checks += f"\n    {assertion}"

        return f'''@feedback_message("Action {self.action_name} happy path test failed for {self.entity_name} (from {self.from_value})")
def test_{self.entity_lower}_{self.action_name}_from_{self.from_value}(client):
    """Test {self.action_name} action on {self.entity_name} from {self.from_value}"""
{reset_code}{prereq_code}    # Create entity in the right state
    data = {self.setup_data}
    data["{self.status_field}"] = "{self.from_value}"
    response = client.post("/{self.entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity_name}, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    entity_id = data["id"]

    # Call action
    response = client.post(f"/{self.entity_lower}/{{entity_id}}/{self.action_name}")
    assert response.status_code == 200, f"Action {self.action_name} failed, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify status changed
    response = client.get(f"/{self.entity_lower}/{{entity_id}}")
    assert response.status_code == 200
    result = response.json()
    assert result["{self.status_field}"] == "{self.target_value}", f"Expected {self.status_field}='{self.target_value}', got '{{result.get('{self.status_field}')}}'"
{effect_checks}
    return True
'''


@dataclass
class ActionWrongStatusTestSpec(TestSpec):
    """Test that an action fails with 400 when called from wrong status."""
    entity_name: str
    entity_lower: str
    action_name: str
    status_field: str
    wrong_value: str
    setup_data: Dict[str, Any]

    def generate_code(self) -> str:
        return self._gen(standalone=False)

    def generate_standalone_code(self) -> str:
        return self._gen(standalone=True)

    def _gen(self, standalone: bool) -> str:
        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Action {self.action_name} wrong status test failed for {self.entity_name} (status={self.wrong_value})")
def test_{self.entity_lower}_{self.action_name}_wrong_status_{self.wrong_value}(client):
    """Test {self.action_name} action rejected when {self.entity_name} status is {self.wrong_value}"""
{reset_code}    # Create entity in wrong state
    data = {self.setup_data}
    data["{self.status_field}"] = "{self.wrong_value}"
    response = client.post("/{self.entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity_name}, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    entity_id = data["id"]

    # Call action — should fail (400 or 409 both acceptable for wrong-state rejection)
    response = client.post(f"/{self.entity_lower}/{{entity_id}}/{self.action_name}")
    assert response.status_code in [400, 409], f"Expected 400 or 409 for wrong status, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify status unchanged
    response = client.get(f"/{self.entity_lower}/{{entity_id}}")
    assert response.status_code == 200
    result = response.json()
    assert result["{self.status_field}"] == "{self.wrong_value}", f"Status should be unchanged at '{self.wrong_value}', got '{{result.get('{self.status_field}')}}'"

    return True
'''


@dataclass
class ActionGuardFailureTestSpec(TestSpec):
    """Test that an action fails with 409 when a condition is not met."""
    entity_name: str
    entity_lower: str
    action_name: str
    status_field: str
    from_value: str
    condition_desc: str
    setup_data: Dict[str, Any]  # data that violates the condition
    prereq_steps: List[tuple] = None  # list of (endpoint, data) for prerequisite POSTs

    def __post_init__(self):
        if self.prereq_steps is None:
            self.prereq_steps = []

    def generate_code(self) -> str:
        return self._gen(standalone=False)

    def generate_standalone_code(self) -> str:
        return self._gen(standalone=True)

    def _gen(self, standalone: bool) -> str:
        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        # Build prerequisite creation code
        prereq_code = ""
        for endpoint, data in self.prereq_steps:
            prereq_code += f"""    response = client.post("{endpoint}", json={data})
    assert response.status_code in [200, 201], f"Failed to create prerequisite at {endpoint}, got {{response.status_code}}"
"""

        return f'''@feedback_message("Action {self.action_name} guard failure test failed for {self.entity_name} ({self.condition_desc})")
def test_{self.entity_lower}_{self.action_name}_guard_failure(client):
    """Test {self.action_name} action rejected when condition not met on {self.entity_name}"""
{reset_code}{prereq_code}    # Create entity in valid state but with condition-violating data
    data = {self.setup_data}
    data["{self.status_field}"] = "{self.from_value}"
    response = client.post("/{self.entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity_name}, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    entity_id = data["id"]

    # Call action — should fail due to condition (400 or 409 both acceptable)
    response = client.post(f"/{self.entity_lower}/{{entity_id}}/{self.action_name}")
    assert response.status_code in [400, 409], f"Expected 400 or 409 for guard failure, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify status unchanged
    response = client.get(f"/{self.entity_lower}/{{entity_id}}")
    assert response.status_code == 200
    result = response.json()
    assert result["{self.status_field}"] == "{self.from_value}", f"Status should be unchanged at '{self.from_value}', got '{{result.get('{self.status_field}')}}'"

    return True
'''


@dataclass
class ActionNotFoundTestSpec(TestSpec):
    """Test that an action returns 404 for non-existent entity."""
    entity_name: str
    entity_lower: str
    action_name: str

    def generate_code(self) -> str:
        return self._gen(standalone=False)

    def generate_standalone_code(self) -> str:
        return self._gen(standalone=True)

    def _gen(self, standalone: bool) -> str:
        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Action {self.action_name} 404 test failed for {self.entity_name}")
def test_{self.entity_lower}_{self.action_name}_not_found(client):
    """Test {self.action_name} action returns 404 for non-existent {self.entity_name}"""
{reset_code}    # Call action on non-existent entity — should return 404
    response = client.post("/{self.entity_lower}/nonexistent_id/{self.action_name}")
    assert response.status_code == 404, f"Expected 404 for action on non-existent entity, got {{response.status_code}}, content: {{str(response.content)[:200]}}"
'''


@dataclass
class ActionEffectConstraintTestSpec(TestSpec):
    """Test that an action fails (no state change) when an effect would push a
    numeric field outside its allowed range."""
    entity_name: str
    entity_lower: str
    action_name: str
    status_field: str
    from_value: str
    effect_field: str
    boundary_value: Any
    setup_data: Dict[str, Any]

    def generate_code(self) -> str:
        return self._gen(standalone=False)

    def generate_standalone_code(self) -> str:
        return self._gen(standalone=True)

    def _gen(self, standalone: bool) -> str:
        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        return f'''@feedback_message("Action {self.action_name} effect-constraint test failed for {self.entity_name} ({self.effect_field})")
def test_{self.entity_lower}_{self.action_name}_effect_constraint_{self.effect_field}(client):
    """Test {self.action_name} fails when its effect would push {self.effect_field} out of range"""
{reset_code}    # Create entity at the boundary so the effect would exceed the field's limit
    data = {self.setup_data}
    data["{self.status_field}"] = "{self.from_value}"
    response = client.post("/{self.entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity_name}, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    entity_id = data["id"]

    # Call action — effect would violate the constraint, so it must fail (400 or 409)
    response = client.post(f"/{self.entity_lower}/{{entity_id}}/{self.action_name}")
    assert response.status_code in [400, 409], f"Expected 400 or 409 when effect violates constraint, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify no state change: status and the effect field are unchanged
    response = client.get(f"/{self.entity_lower}/{{entity_id}}")
    assert response.status_code == 200
    result = response.json()
    assert result["{self.status_field}"] == "{self.from_value}", f"Status should be unchanged at '{self.from_value}', got '{{result.get('{self.status_field}')}}'"
    assert result["{self.effect_field}"] == {self.boundary_value!r}, f"Field {self.effect_field} should be unchanged at {self.boundary_value!r}, got {{result.get('{self.effect_field}')}}"

    return True
'''


@dataclass
class ActionEffectOverflowTestSpec(TestSpec):
    """Test that an action returns 409 with no state change when a numeric effect overflows.

    When the field is on a referenced entity (`field_on_acting_entity=False`), only the status
    is checked."""
    entity_name: str
    entity_lower: str
    action_name: str
    status_field: str
    from_value: str
    overflow_field: str
    setup_data: Dict[str, Any]
    prereq_steps: List[tuple] = None  # list of (endpoint, data) for prerequisite POSTs
    field_on_acting_entity: bool = True

    def __post_init__(self):
        if self.prereq_steps is None:
            self.prereq_steps = []

    def generate_code(self) -> str:
        return self._gen(standalone=False)

    def generate_standalone_code(self) -> str:
        return self._gen(standalone=True)

    def _gen(self, standalone: bool) -> str:
        reset_code = '''    # Reset database for clean state
    reset_response = client.post("/reset", json={})
    if reset_response.status_code not in [200, 204]:
        pass

''' if standalone else ''

        prereq_code = ""
        for endpoint, data in self.prereq_steps:
            prereq_code += f"""    response = client.post("{endpoint}", json={data})
    assert response.status_code in [200, 201], f"Failed to create prerequisite at {endpoint}, got {{response.status_code}}"
"""

        if self.field_on_acting_entity:
            before_code = f'''    # Record the pre-action value of the overflowing field
    before = client.get(f"/{self.entity_lower}/{{entity_id}}").json()
    before_value = before["{self.overflow_field}"]
'''
            unchanged_assert = (
                f'\n    assert result["{self.overflow_field}"] == before_value, '
                f'f"Field {self.overflow_field} should be unchanged at {{before_value}}, '
                f'got {{result.get(\'{self.overflow_field}\')}}"'
            )
        else:
            before_code = ""
            unchanged_assert = ""

        return f'''@feedback_message("Action {self.action_name} effect-overflow test failed for {self.entity_name} (from {self.from_value}, {self.overflow_field})")
def test_{self.entity_lower}_{self.action_name}_from_{self.from_value}(client):
    """Test {self.action_name} 409s when its effect on {self.overflow_field} would exceed bounds"""
{reset_code}{prereq_code}    # Create entity in the right state; conditions are satisfied but an effect overflows
    data = {self.setup_data}
    data["{self.status_field}"] = "{self.from_value}"
    response = client.post("/{self.entity_lower}", json=data)
    assert response.status_code in [200, 201], f"Failed to create {self.entity_name}, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    entity_id = data["id"]

{before_code}    # Call action — the effect would push {self.overflow_field} out of range, so it must fail
    response = client.post(f"/{self.entity_lower}/{{entity_id}}/{self.action_name}")
    assert response.status_code in [400, 409], f"Expected 400 or 409 when effect overflows, got {{response.status_code}}, content: {{str(response.content)[:200]}}"

    # Verify no state change: status and the overflowing field are unchanged
    response = client.get(f"/{self.entity_lower}/{{entity_id}}")
    assert response.status_code == 200
    result = response.json()
    assert result["{self.status_field}"] == "{self.from_value}", f"Status should be unchanged at '{self.from_value}', got '{{result.get('{self.status_field}')}}'"{unchanged_assert}

    return True
'''


def generate_test_specs(ir: IR) -> List[TestSpec]:
    """Generate test specifications from IR"""
    specs = []

    # Generate CRUD tests for each entity
    for entity in ir.entities.values():
        test_data = generate_entity_test_data(entity, enums=ir.enums)
        specs.append(
            CRUDTestSpec(
                name=f"{entity.name.lower()}_crud",
                description=f"CRUD operations for {entity.name}",
                entity=entity,
                test_data=test_data,
            )
        )

        # Generate bulk test
        specs.append(
            BulkTestSpec(
                name=f"{entity.name.lower()}_bulk",
                description=f"Bulk operations for {entity.name}",
                entity=entity,
                test_data_template=test_data,
            )
        )

        # Generate validation tests
        specs.append(
            ValidationTestSpec(
                name=f"{entity.name.lower()}_validation",
                description=f"Field validation for {entity.name}",
                entity=entity,
                enums=ir.enums,
            )
        )

        # Generate reference integrity tests
        specs.append(
            ReferenceIntegrityTestSpec(
                name=f"{entity.name.lower()}_reference_integrity",
                description=f"Reference integrity for {entity.name}",
                entity=entity,
                ir=ir,
            )
        )

    # Generate enhanced analytics endpoint tests
    for endpoint in ir.analytics:
        # Use enhanced endpoint test spec with correctness verification
        specs.append(AnalyticsEndpointTestSpec.create(endpoint, ir))

    # Generate relationship tests
    for entity in ir.entities.values():
        for field_name, field in entity.fields.items():
            if field.relation and isinstance(field.type, RefType):
                related_entity = ir.entities.get(field.type.entity)
                if related_entity:
                    specs.append(
                        RelationshipTestSpec(
                            name=f"{entity.name.lower()}_{related_entity.name.lower()}_relationship",
                            description=f"Relationship between {entity.name} and {related_entity.name}",
                            primary_entity=entity,
                            related_entity=related_entity,
                            relationship_field=field_name,
                        )
                    )

    # Generate action tests
    from .action_model import (
        ActionDef, Comparison, IsNull, IsNotNull, And, AnyAll, Aggregate,
        FieldRef, Literal, CompOp, condition_to_nl,
        SetField, IncrementField, CrossEntityEffect, ForEachEffect,
    )

    for key, action in ir.actions.items():
        entity = ir.entities[action.entity]
        entity_lower = action.entity.lower()
        base_data = generate_entity_test_data(entity, enums=ir.enums)

        # Compute count limits from conditions (e.g. count(list) <= 3 → {list: 3})
        # so ForEachEffect prereqs don't exceed them.
        count_limits = _extract_count_limits(action.conditions)

        # Build effect prereqs FIRST so we know how many items they add per list field.
        # Count conditions must account for these to avoid exceeding the limit.
        effect_prereqs_raw, effect_prereq_data_map, ce_ref_id_map = _build_effect_prereq_steps(
            action.effects, entity, ir, count_limits=count_limits,
        )
        effect_prereqs = [(ep, d) for ep, d, _, _ in effect_prereqs_raw]

        # Count effect prereqs per list field
        effect_counts_by_field = {}
        for _, _, list_field, _ in effect_prereqs_raw:
            effect_counts_by_field[list_field] = effect_counts_by_field.get(list_field, 0) + 1

        # Build prereq steps for aggregate/anyall conditions (satisfying)
        satisfy_prereqs_raw = _build_prereq_steps(
            action.conditions, entity, ir, satisfying=True,
            reserved_counts=effect_counts_by_field,
            count_limits=count_limits,
        )
        # Each item is (endpoint, data, list_field, ref_id)
        satisfy_prereqs = [(ep, d) for ep, d, _, _ in satisfy_prereqs_raw]

        # Cross-satisfy: prereqs created for one condition (e.g. sum) or for effects
        # may not satisfy other conditions (e.g. all) on the same list field. Apply
        # AnyAll(all) sub-conditions to ALL prereqs that land in the same list.
        if action.conditions:
            _cross_satisfy_prereqs(
                satisfy_prereqs_raw + effect_prereqs_raw, action.conditions, ir
            )
            # Update effect data_map since cross-satisfaction may have changed values
            # that affect effect assertions (e.g. IncrementField initial values)
            for _, data, _, ref_id in effect_prereqs_raw:
                if ref_id in effect_prereq_data_map:
                    effect_prereq_data_map[ref_id] = dict(data)

        # Happy path: one per from_value
        for from_val in action.from_values:
            # Build setup data that satisfies all conditions
            happy_data = _make_condition_satisfying_data(base_data, action.conditions, entity, ir)
            # Wire prereq ref IDs into the entity's list fields (create new lists to avoid mutation)
            for _, _, list_field, ref_id in satisfy_prereqs_raw:
                current = happy_data.get(list_field, [])
                if not isinstance(current, list):
                    current = []
                happy_data[list_field] = list(current) + [ref_id]
            # Wire cross-entity effect prereq IDs into the entity's ref/list fields
            for _, _, field_name, ref_id in effect_prereqs_raw:
                field_def = entity.fields.get(field_name)
                if field_def and isinstance(field_def.type, ListType):
                    current = happy_data.get(field_name, [])
                    if not isinstance(current, list):
                        current = []
                    happy_data[field_name] = list(current) + [ref_id]
                elif field_def and isinstance(field_def.type, RefType):
                    happy_data[field_name] = ref_id

            # Fix aggregate sums: cross-satisfy or extra prereqs may have
            # broken sum conditions. Redistribute values if needed.
            if action.conditions:
                _fix_sum_prereq_values(
                    satisfy_prereqs_raw + effect_prereqs_raw, action.conditions, ir
                )
                # Update effect data map since sum fix may have changed values
                for _, data, _, ref_id in effect_prereqs_raw:
                    if ref_id in effect_prereq_data_map:
                        effect_prereq_data_map[ref_id] = dict(data)

            # Give IncrementField targets headroom so the runtime constraint guard
            # (action fails if an effect would exceed a bound) doesn't trip on the
            # happy path.
            _give_increment_headroom(action, happy_data, entity, ir)
            # Same for cross-entity / for-each increment targets on the prereq entities.
            # Pass BOTH effect and condition prereqs: a for-each increment can target
            # items supplied by a count-condition prereq (same list field), which would
            # otherwise be seeded near the bound and trip the effect-bounds 409.
            _give_cross_entity_increment_headroom(
                action, effect_prereqs_raw + satisfy_prereqs_raw, ir
            )
            # Re-sync the data map so cross-entity assertions read the seeded values.
            for _, data, _, ref_id in effect_prereqs_raw:
                if ref_id in effect_prereq_data_map:
                    effect_prereq_data_map[ref_id] = dict(data)
            # This check must come after every pass that touches the seed or the prereqs.
            _verify_happy_path_satisfies_guards(
                action, happy_data, satisfy_prereqs_raw + effect_prereqs_raw, ir
            )

            # A seed whose composed effects leave a field's bounds gets a 409 test instead.
            overflow_field = _effects_overflow_field(action, happy_data, entity)
            field_on_acting_entity = True
            if overflow_field is None:
                # Cross-entity effects on one field compose. Each can be in range while the sum
                # overflows.
                ce_overflow = _cross_entity_effects_overflow(
                    action, effect_prereq_data_map, ce_ref_id_map, ir,
                    count_limits=count_limits,
                )
                if ce_overflow is not None:
                    ce_entity, ce_field = ce_overflow
                    overflow_field = ce_field
                    field_on_acting_entity = ce_field in entity.fields

            if overflow_field is not None:
                specs.append(ActionEffectOverflowTestSpec(
                    name=f"{entity_lower}_{action.name}_from_{from_val}",
                    description=f"Action {action.name} 409s (effect on {overflow_field} out of bounds) from {from_val}",
                    entity_name=action.entity,
                    entity_lower=entity_lower,
                    action_name=action.name,
                    status_field=action.status_field,
                    from_value=from_val,
                    overflow_field=overflow_field,
                    setup_data=happy_data,
                    prereq_steps=satisfy_prereqs + effect_prereqs,
                    field_on_acting_entity=field_on_acting_entity,
                ))
                continue

            # Build effect assertions from happy_data (not base_data)
            # because condition satisfaction may change numeric field values
            effect_assertions = _build_effect_assertions(action, happy_data, entity)
            # Add cross-entity effect assertions
            ce_assertions = _build_cross_entity_effect_assertions(
                action, effect_prereq_data_map, ce_ref_id_map,
                count_limits=count_limits,
            )
            effect_assertions.extend(ce_assertions)

            all_prereqs = satisfy_prereqs + effect_prereqs
            specs.append(ActionHappyPathTestSpec(
                name=f"{entity_lower}_{action.name}_from_{from_val}",
                description=f"Action {action.name} happy path from {from_val}",
                entity_name=action.entity,
                entity_lower=entity_lower,
                action_name=action.name,
                status_field=action.status_field,
                from_value=from_val,
                target_value=action.target_value,
                setup_data=happy_data,
                effect_assertions=effect_assertions,
                prereq_steps=all_prereqs,
            ))

        # Not found: 404 for non-existent entity
        specs.append(ActionNotFoundTestSpec(
            name=f"{entity_lower}_{action.name}_not_found",
            description=f"Action {action.name} returns 404 for non-existent entity",
            entity_name=action.entity,
            entity_lower=entity_lower,
            action_name=action.name,
        ))

        # Wrong status: one per enum value NOT in from_values
        enum_name = entity.fields[action.status_field].type
        if enum_name in ir.enums:
            all_values = ir.enums[enum_name].values
            for wrong_val in all_values:
                if wrong_val not in action.from_values and wrong_val != action.target_value:
                    specs.append(ActionWrongStatusTestSpec(
                        name=f"{entity_lower}_{action.name}_wrong_{wrong_val}",
                        description=f"Action {action.name} rejected from {wrong_val}",
                        entity_name=action.entity,
                        entity_lower=entity_lower,
                        action_name=action.name,
                        status_field=action.status_field,
                        wrong_value=wrong_val,
                        setup_data=base_data,
                    ))

        # Guard failure: one test if there are conditions
        if action.conditions:
            violating_data = _make_condition_violating_data(
                base_data, action.conditions[0], entity, ir
            )
            if violating_data is None:
                # Guard condition can't be violated within field constraints
                # (e.g. field min equals guard boundary). Skip this test.
                continue

            # Build prereqs for violation (e.g., empty list for count, or violating refs)
            violate_prereqs_raw = _build_prereq_steps(
                (action.conditions[0],), entity, ir, satisfying=False
            )

            # all(list, sub) is VACUOUSLY TRUE over an empty list, so it's only violated
            # by a member that fails `sub`. If no violating member could be built (sub
            # un-violatable within field bounds), the list stays empty, the guard passes,
            # and the GT returns 200 — but this test asserts 409. Skip emitting it.
            cond0 = action.conditions[0]
            if isinstance(cond0, AnyAll) and cond0.quantifier == "all":
                made_violating_member = any(
                    list_field == cond0.list_field
                    for _, _, list_field, _ in violate_prereqs_raw
                )
                if not made_violating_member:
                    logger.warning(
                        f"Skipping guard-failure test for {entity_lower}.{action.name}: "
                        f"all({cond0.list_field}, ...) cannot be violated — no list member "
                        f"that fails the sub-condition could be built within field bounds."
                    )
                    continue

            violate_prereqs = [(ep, d) for ep, d, _, _ in violate_prereqs_raw]
            # Wire prereq ref IDs into violating data (create new lists)
            for _, _, list_field, ref_id in violate_prereqs_raw:
                current = violating_data.get(list_field, [])
                if not isinstance(current, list):
                    current = []
                violating_data[list_field] = list(current) + [ref_id]

            cond_desc = condition_to_nl(action.conditions[0], action.entity)
            specs.append(ActionGuardFailureTestSpec(
                name=f"{entity_lower}_{action.name}_guard_failure",
                description=f"Action {action.name} guard failure",
                entity_name=action.entity,
                entity_lower=entity_lower,
                action_name=action.name,
                status_field=action.status_field,
                from_value=action.from_values[0],
                condition_desc=cond_desc,
                setup_data=violating_data,
                prereq_steps=violate_prereqs,
            ))

        # Effect constraint violation: for a conditionless action with an IncrementField
        # on a bounded numeric field, create the entity at the boundary so the increment
        # would exceed it, then assert the action fails (409) and the field is unchanged.
        if not action.conditions:
            cond_fields = _fields_used_in_conditions(action.conditions)
            for effect in action.effects:
                if not isinstance(effect, IncrementField):
                    continue
                # A zero-amount increment never moves the value, so it can't push the
                # field out of bounds — the action would return 200, not 409. Skip it.
                if effect.amount == 0:
                    continue
                fdef = entity.fields.get(effect.field_name)
                if fdef is None or fdef.type not in ("int", "float"):
                    continue
                if effect.amount > 0 and fdef.maximum is None:
                    continue
                if effect.amount < 0 and fdef.minimum is None:
                    continue
                if effect.field_name in cond_fields:
                    continue
                boundary = fdef.maximum if effect.amount >= 0 else fdef.minimum
                boundary = int(boundary) if fdef.type == "int" else float(boundary)
                violate_data = dict(base_data)
                violate_data[effect.field_name] = boundary
                specs.append(ActionEffectConstraintTestSpec(
                    name=f"{entity_lower}_{action.name}_effect_constraint_{effect.field_name}",
                    description=f"Action {action.name} fails when effect on {effect.field_name} exceeds bounds",
                    entity_name=action.entity,
                    entity_lower=entity_lower,
                    action_name=action.name,
                    status_field=action.status_field,
                    from_value=action.from_values[0],
                    effect_field=effect.field_name,
                    boundary_value=boundary,
                    setup_data=violate_data,
                ))
                break  # one boundary test per action is enough

    return specs


def _float_assert(var_expr: str, field_name: str, expected, entity_label: str = "") -> str:
    """Generate an assertion string, using approximate comparison for floats."""
    prefix = f"{entity_label}." if entity_label else ""
    if isinstance(expected, float):
        return (
            f'assert abs({var_expr}["{field_name}"] - {expected!r}) < 1e-9, '
            f'f"Expected {prefix}{field_name} approx {expected!r}, '
            f'got {{{var_expr}.get(\'{field_name}\')}}"'
        )
    return (
        f'assert {var_expr}["{field_name}"] == {expected!r}, '
        f'f"Expected {prefix}{field_name}={expected!r}, '
        f'got {{{var_expr}.get(\'{field_name}\')}}"'
    )


def _fields_used_in_conditions(conditions: tuple) -> set:
    """Collect names of this-entity fields referenced anywhere in the conditions.

    Used to avoid changing a field's happy-path value if a condition depends on it.
    """
    from .action_model import Comparison, IsNull, IsNotNull, And, AnyAll, FieldRef

    names = set()

    def _from_expr(expr):
        if isinstance(expr, FieldRef) and len(expr.path) == 2:
            names.add(expr.path[1])

    def _walk(cond):
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, Comparison):
            _from_expr(cond.left)
            _from_expr(cond.right)
        elif isinstance(cond, (IsNull, IsNotNull)):
            _from_expr(cond.expr)
        # AnyAll sub-conditions reference the list entity, not this entity — skip

    for c in conditions:
        _walk(c)
    return names


def _increment_headroom_value(field_def, amount):
    """Safe seed value for a bounded numeric field so `value + amount` stays in bounds.

    Returns None when no adjustment is needed (field is not a bounded int/float).
    Used by both same-entity and cross-entity/for-each headroom seeding so the
    runtime effect-bounds guard (409) never trips on the happy path.
    """
    if field_def is None or field_def.type not in ("int", "float"):
        return None
    if field_def.minimum is None and field_def.maximum is None:
        return None
    # Only a declared bound the increment moves toward can overflow.
    if amount >= 0 and field_def.maximum is None:
        return None
    if amount < 0 and field_def.minimum is None:
        return None
    lo = field_def.minimum if field_def.minimum is not None else 0
    hi = field_def.maximum if field_def.maximum is not None else lo + 1000
    # The seed sits on the safe side. A float margin stops `seed + amount` rounding past the bound.
    margin = 0.01 if field_def.type == "float" else 0
    if amount >= 0:
        target = hi - amount - (margin if field_def.maximum is not None else 0)
    else:
        target = lo - amount + (margin if field_def.minimum is not None else 0)
    # Keep within bounds (clamp), then match the field type.
    target = max(lo, min(hi, target))
    return int(target) if field_def.type == "int" else round(float(target), 2)


def _condition_numeric_floor(field_name: str, conditions: tuple):
    """Tightest lower bound a field's own comparison guards require, or None.

    A `>` guard contributes val + 1 for int and val + 0.01 for float, the step
    `_satisfy_condition` takes.
    """
    from .action_model import Comparison, And, FieldRef, Literal, CompOp

    floor = None

    def _consider(val):
        nonlocal floor
        if isinstance(val, (int, float)) and (floor is None or val > floor):
            floor = val

    def _walk(cond):
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, Comparison):
            if (isinstance(cond.left, FieldRef) and cond.left.path[-1] == field_name
                    and isinstance(cond.right, Literal)):
                v = cond.right.value
                if cond.op == CompOp.GTE:
                    _consider(v)
                elif cond.op == CompOp.GT and isinstance(v, (int, float)):
                    _consider(v + 1 if isinstance(v, int) else v + 0.01)

    for c in conditions:
        _walk(c)
    return floor


def _condition_numeric_ceiling(field_name: str, conditions: tuple):
    """Tightest upper bound a field's own comparison guards allow, or None.

    Mirror of `_condition_numeric_floor` for `<`/`<=` guards.
    """
    from .action_model import Comparison, And, FieldRef, Literal, CompOp

    ceiling = None

    def _consider(val):
        nonlocal ceiling
        if isinstance(val, (int, float)) and (ceiling is None or val < ceiling):
            ceiling = val

    def _walk(cond):
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, Comparison):
            if (isinstance(cond.left, FieldRef) and cond.left.path[-1] == field_name
                    and isinstance(cond.right, Literal)):
                v = cond.right.value
                if cond.op == CompOp.LTE:
                    _consider(v)
                elif cond.op == CompOp.LT and isinstance(v, (int, float)):
                    _consider(v - 1 if isinstance(v, int) else v - 0.01)

    for c in conditions:
        _walk(c)
    return ceiling


def _condition_pinned_value(field_name: str, conditions: tuple):
    """Return the value an `==` guard pins a field to, or None if no such guard exists.

    Headroom passes must not re-seat a pinned field.
    """
    from .action_model import Comparison, And, FieldRef, Literal, CompOp

    for cond in conditions:
        stack = [cond]
        while stack:
            c = stack.pop()
            if isinstance(c, And):
                stack.extend(c.conditions)
            elif (isinstance(c, Comparison) and c.op == CompOp.EQ
                    and isinstance(c.left, FieldRef) and c.left.path[-1] == field_name
                    and isinstance(c.right, Literal)):
                return c.right.value
    return None


def _list_subcondition_pinned(conditions, list_field: str, field_name: str):
    """Return the value an `==` sub-guard pins `field_name` to over `list_field`, or None."""
    from .action_model import Comparison, And, AnyAll, FieldRef, Literal, CompOp

    for cond in conditions:
        stack = [cond]
        while stack:
            c = stack.pop()
            if isinstance(c, And):
                stack.extend(c.conditions)
            elif isinstance(c, AnyAll) and c.list_field == list_field:
                sub = c.sub_condition
                if (isinstance(sub, Comparison) and sub.op == CompOp.EQ
                        and isinstance(sub.left, FieldRef)
                        and sub.left.path[-1] == field_name
                        and isinstance(sub.right, Literal)):
                    return sub.right.value
    return None


def _give_increment_headroom(action, happy_data: Dict[str, Any], entity, ir) -> None:
    """Set IncrementField target fields to a safe mid-range value on the happy path.

    Same-entity numeric effects now fail the action (409) if they would push a field
    past its bounds. A positive increment on a field whose random initial value sits
    near the maximum would trip that guard and break the happy path, so seed a value
    that leaves room in the direction of the increment.

    A field that is BOTH an increment target AND constrained by the action's own
    guards (e.g. revision_count >= 1 AND >= 2, then incremented by 1) can't simply be
    skipped: the random/condition-satisfied seed may already sit at the bound, so the
    increment 409s its own happy path. Seed it to the condition floor when that leaves
    headroom; only skip when the floor itself collides with the bound (genuinely
    unsatisfiable — surfaced elsewhere as a schema inconsistency).

    Multiple IncrementField effects on the SAME field are summed: the GT composes them
    into one net delta and bounds-checks the result once, so the seed must leave room for
    the NET amount (e.g. score += 5 AND score += 5 on a [0,10] field needs the net +10).
    """
    from .action_model import IncrementField

    # Accumulate the net increment per field first; the GT bounds-checks the composed
    # delta once, so per-effect headroom (last-write-wins) would under-provision.
    net_amount = {}  # field_name -> summed amount
    for effect in action.effects:
        if isinstance(effect, IncrementField):
            net_amount[effect.field_name] = net_amount.get(effect.field_name, 0) + effect.amount

    cond_fields = _fields_used_in_conditions(action.conditions)
    for fname, amount in net_amount.items():
        field_def = entity.fields.get(fname)
        value = _increment_headroom_value(field_def, amount)
        if value is None:
            continue
        if fname not in cond_fields:
            # Pure increment target: seed the headroom value directly.
            happy_data[fname] = value
            continue
        # Field is ALSO a guard target, so _satisfy_condition has already set a value the
        # guards accept — but that value can sit at the bound the increment pushes toward,
        # 409ing the happy path. Re-seat to the headroom value while keeping it inside the
        # guard window [floor, ceiling]. The headroom value already sits on the safe side
        # (near max for +amount, near min for -amount); we only clip it back to the guard
        # bound on the OPPOSITE side and bail if the increment can't fit in the window.
        if _condition_pinned_value(fname, action.conditions) is not None:
            # An `== N` guard leaves no headroom. conditions_satisfiable checks the increment fits.
            continue
        floor = _condition_numeric_floor(fname, action.conditions)      # >= / >  (lower)
        ceiling = _condition_numeric_ceiling(fname, action.conditions)  # <= / <  (upper)
        if amount >= 0:
            # Risk is the max; the lower guard floor is the binding constraint.
            if floor is not None and value < floor:
                if field_def.maximum is not None and floor + amount > field_def.maximum:
                    continue  # guard floor + increment exceeds max — genuinely unsatisfiable
                value = floor
            if ceiling is not None and value > ceiling:
                continue  # can't satisfy the upper guard and still increment up
        else:
            # Risk is the min; the upper guard ceiling is the binding constraint.
            if ceiling is not None and value > ceiling:
                if field_def.minimum is not None and ceiling + amount < field_def.minimum:
                    continue  # guard ceiling + (negative) increment underflows min
                value = ceiling
            if floor is not None and value < floor:
                continue  # can't satisfy the lower guard and still decrement
        value = int(value) if field_def.type == "int" else round(float(value), 2)
        happy_data[fname] = value


def _list_fields_in_conditions(conditions: tuple) -> set:
    """Collect (list_field, referenced_field) pairs that an aggregate/anyall guard reads."""
    from .action_model import Comparison, And, AnyAll, Aggregate, FieldRef

    pairs = set()

    def _walk(cond):
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, Comparison):
            if isinstance(cond.left, Aggregate) and cond.left.value_field:
                pairs.add((cond.left.list_field, cond.left.value_field))
        elif isinstance(cond, AnyAll):
            sub = cond.sub_condition
            if isinstance(sub, Comparison) and isinstance(sub.left, FieldRef):
                pairs.add((cond.list_field, sub.left.path[-1]))

    for c in conditions:
        _walk(c)
    return pairs


def _list_subcondition_floor(conditions, list_field: str, field_name: str):
    """Tightest lower bound an aggregate/anyall guard requires of `field_name` for
    members of `list_field`, or None. Mirrors `_condition_numeric_floor` but for the
    sub-field a list guard reads (e.g. all(shifts, hours >= 20) → floor 20 for hours).
    Only GTE/GT contribute; used to decide whether a re-seated for-each increment target
    still satisfies the guard.
    """
    from .action_model import Comparison, And, AnyAll, FieldRef, Literal, CompOp

    floor = None

    def _consider(val):
        nonlocal floor
        if isinstance(val, (int, float)) and (floor is None or val > floor):
            floor = val

    def _walk(cond):
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, AnyAll) and cond.list_field == list_field:
            sub = cond.sub_condition
            if (isinstance(sub, Comparison) and isinstance(sub.left, FieldRef)
                    and sub.left.path[-1] == field_name and isinstance(sub.right, Literal)):
                if sub.op == CompOp.GTE:
                    _consider(sub.right.value)
                elif sub.op == CompOp.GT and isinstance(sub.right.value, (int, float)):
                    _consider(sub.right.value + 1 if isinstance(sub.right.value, int)
                              else sub.right.value)

    for c in conditions:
        _walk(c)
    return floor


def _list_subcondition_ceiling(conditions, list_field: str, field_name: str):
    """Tightest upper bound an aggregate/anyall guard allows for `field_name` over
    `list_field`, or None. Mirror of `_list_subcondition_floor` for `<=`/`<` sub-guards
    (e.g. all(shifts, hours <= 5) → ceiling 5). Used so a re-seated for-each increment
    target (especially a positive one whose headroom seat sits near the field max, or a
    negative one) still satisfies an upper-bound list guard.
    """
    from .action_model import Comparison, And, AnyAll, FieldRef, Literal, CompOp

    ceiling = None

    def _consider(val):
        nonlocal ceiling
        if isinstance(val, (int, float)) and (ceiling is None or val < ceiling):
            ceiling = val

    def _walk(cond):
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, AnyAll) and cond.list_field == list_field:
            sub = cond.sub_condition
            if (isinstance(sub, Comparison) and isinstance(sub.left, FieldRef)
                    and sub.left.path[-1] == field_name and isinstance(sub.right, Literal)):
                if sub.op == CompOp.LTE:
                    _consider(sub.right.value)
                elif sub.op == CompOp.LT and isinstance(sub.right.value, (int, float)):
                    _consider(sub.right.value - 1 if isinstance(sub.right.value, int)
                              else sub.right.value)

    for c in conditions:
        _walk(c)
    return ceiling


def _aggregate_guard_reads(conditions, list_field: str, field_name: str):
    """Return the aggregate guard that reads `field_name` over `list_field`, or None."""
    from .action_model import Comparison, And, Aggregate

    found = None

    def _walk(cond):
        nonlocal found
        if isinstance(cond, And):
            for sub in cond.conditions:
                _walk(sub)
        elif isinstance(cond, Comparison) and isinstance(cond.left, Aggregate):
            agg = cond.left
            if agg.list_field == list_field and agg.value_field == field_name:
                found = cond

    for c in conditions:
        _walk(c)
    return found


def _increment_safe_window(field_def, amount):
    """Return the values a field may hold with both the value and `value + amount` in bounds.

    Returns `(lo, hi)`, with either side None when the field declares no such bound.
    """
    lo, hi = field_def.minimum, field_def.maximum
    if amount >= 0:
        if hi is not None:
            hi = hi - amount
    else:
        if lo is not None:
            lo = lo - amount
    return lo, hi


def _clamp_to(value, lo, hi, field_def):
    """Return `value` pulled inside `[lo, hi]` and coerced back to the field's declared type."""
    if lo is not None:
        value = max(value, lo)
    if hi is not None:
        value = min(value, hi)
    return int(value) if field_def.type == "int" else round(float(value), 2)


def _fit_aggregate_guarded_increments(aggregate_guarded, prereqs_raw, ir, action) -> None:
    """Re-seat aggregate-guarded members so they satisfy their guard and absorb their increment.

    Raises RuntimeError when no seating satisfies both.
    """
    if not aggregate_guarded:
        return

    from .action_model import CompOp, Literal

    data_by_ref = {ref_id: data for _, data, _, ref_id in prereqs_raw}
    by_list = {}
    for (ref_id, field_name), (amount, ref_entity_name, list_field) in aggregate_guarded.items():
        by_list.setdefault((list_field, field_name, ref_entity_name), []).append((ref_id, amount))

    for (list_field, field_name, ref_entity_name), members in by_list.items():
        ref_entity = ir.entities.get(ref_entity_name)
        if ref_entity is None:
            continue
        field_def = ref_entity.fields.get(field_name)
        if field_def is None or field_def.type not in ("int", "float"):
            continue
        if not all(isinstance(data_by_ref[r].get(field_name), (int, float)) for r, _ in members):
            continue

        cond = _aggregate_guard_reads(action.conditions, list_field, field_name)
        if cond is None or not isinstance(cond.right, Literal):
            continue
        threshold = cond.right.value

        # Members of one list can carry different accumulated amounts.
        windows = {r: _increment_safe_window(field_def, amt) for r, amt in members}

        for ref_id, amount in members:
            lo, hi = windows[ref_id]
            if lo is not None and hi is not None and lo > hi:
                raise RuntimeError(
                    f"For-each increment of {amount} on {ref_entity_name}.{field_name} cannot be "
                    f"seated at all: the field's bounds (min={field_def.minimum}, "
                    f"max={field_def.maximum}) leave no value that is itself in range and still "
                    f"in range after the increment. Safe window would be ({lo}, {hi}), which is "
                    f"empty, so the GT would answer 409 to its own happy path."
                )

        def _sum_over_list():
            """Return the sum the GT will compute, over all prereqs in the list, guarded or not."""
            return sum(
                data.get(field_name, 0) or 0
                for _ep, data, of, _rid in prereqs_raw
                if of == list_field
            )

        def _holds():
            total = _sum_over_list()
            return {
                CompOp.GT: total > threshold,
                CompOp.GTE: total >= threshold,
                CompOp.EQ: total == threshold,
                CompOp.LT: total < threshold,
                CompOp.LTE: total <= threshold,
                CompOp.NEQ: total != threshold,
            }.get(cond.op, False)

        for ref_id, _amount in members:
            lo, hi = windows[ref_id]
            data = data_by_ref[ref_id]
            data[field_name] = _clamp_to(data[field_name], lo, hi, field_def)

        if _holds():
            continue

        # The clamp broke the guard. The window ends that favour the operator are the best seats.
        if cond.op in (CompOp.GT, CompOp.GTE, CompOp.NEQ):
            end = 1  # toward each window's upper bound
        elif cond.op in (CompOp.LT, CompOp.LTE):
            end = -1
        else:
            end = 0  # EQ has no monotone extreme to aim for

        if end:
            for ref_id, _amount in members:
                lo, hi = windows[ref_id]
                bound = hi if end > 0 else lo
                if bound is not None:
                    data_by_ref[ref_id][field_name] = _clamp_to(bound, lo, hi, field_def)
            if _holds():
                continue

        seated = {r: data_by_ref[r][field_name] for r, _ in members}
        raise RuntimeError(
            f"For-each increment on {ref_entity_name}.{field_name} cannot be seated so that "
            f"the members both satisfy the guard "
            f"sum({list_field}.{field_name}) {cond.op.value} {threshold} and stay inside the "
            f"field's bounds (min={field_def.minimum}, max={field_def.maximum}) after the "
            f"increment. Safe windows: {windows}. Best seats found: {seated}."
        )


class _GuardSeed:
    """A seeded entity exposed as attributes, which is how the GT's guard expression reads it.

    Missing fields read as None, like an unset optional field on a pydantic model.
    """

    def __init__(self, data: Dict[str, Any]):
        self.__dict__.update(data)

    def __getattr__(self, name):
        return None


class _GuardRepo:
    """The MemoryRepo subset the guard expression uses, a `get(id)` returning None if absent."""

    def __init__(self, seeds: Dict[str, _GuardSeed]):
        self._seeds = seeds

    def get(self, ref_id):
        return self._seeds.get(ref_id)


def _verify_happy_path_satisfies_guards(action, happy_data, prereqs_raw, ir) -> None:
    """Check that a happy-path seed actually satisfies every guard of the action it tests.

    Raises RuntimeError on a violated guard. Guards the seed alone cannot decide are skipped.
    """
    from .action_model import condition_to_python_expr

    if not action.conditions:
        return

    # Prereq ref ids are unique within a test. One shared table answers every entity's lookups.
    shared = {data.get("id", ref_id): _GuardSeed(data) for _, data, _, ref_id in prereqs_raw}
    repos = {name: _GuardRepo(shared) for name in ir.entities}
    item = _GuardSeed(happy_data)

    for cond in action.conditions:
        expr = condition_to_python_expr(cond, var="item")
        try:
            holds = eval(expr, {"repos": repos, "item": item, "len": len, "sum": sum,
                                "any": any, "all": all})
        except (TypeError, ValueError, AttributeError):
            # The seed alone cannot decide this guard.
            continue
        if not holds:
            raise RuntimeError(
                f"Happy-path seed for action '{action.name}' on {action.entity} does not "
                f"satisfy its own guard `{expr}`. The ground truth would answer 409 and the "
                f"generated suite would fail against it. Seed: {happy_data}. "
                f"Prereqs: {[data for _, data, _, _ in prereqs_raw]}"
            )


def _give_cross_entity_increment_headroom(action, prereqs_raw, ir) -> None:
    """Seed cross-entity / for-each IncrementField target fields with headroom.

    The GT action validates cross-entity and for-each numeric effects against the
    referenced field's bounds and fails (409, no mutation) if an effect would push a
    field out of range. The prereq entities are seeded with random in-bounds values,
    so a value near the bound plus a positive increment would trip that guard on the
    happy path. Mirror `_give_increment_headroom` for the referenced entities: re-seed
    the target field on each prereq's POST data to leave room for the (accumulated)
    increment. Mutates the `data` dicts in `prereqs_raw` in place.

    `prereqs_raw` must include BOTH effect prereqs AND condition prereqs: a for-each
    effect increments every item in its list field, and those items can be supplied by
    a count-condition prereq builder rather than the effect builder (e.g. a guard
    count(shifts) >= 5 with a for-each increment over the same `shifts` list). Seeding
    only effect prereqs would leave the condition-created items near the bound.

    A target field that an aggregate guard reads goes to `_fit_aggregate_guarded_increments`.
    One that an `==` list sub-guard pins is skipped.
    """
    from .action_model import IncrementField, CrossEntityEffect, ForEachEffect

    protected = _list_fields_in_conditions(action.conditions)

    # Increments are summed per (ref_id, field) to leave room for chained effects on one prereq.
    # The floor and ceiling keep the re-seat inside a list guard's window.
    totals = {}  # (ref_id, field_name) -> [accumulated_amount, ref_entity_name, floor, ceiling]
    # (ref_id, field_name) -> [accumulated_amount, ref_entity_name, owner_field] for the pairs
    # an aggregate guard owns. `_fit_aggregate_guarded_increments` re-seats them later.
    aggregate_guarded = {}
    for effect in action.effects:
        if not isinstance(effect, (CrossEntityEffect, ForEachEffect)):
            continue
        inner = effect.effect
        if not isinstance(inner, IncrementField):
            continue
        agg_owned = False
        if isinstance(effect, CrossEntityEffect):
            owner_field = effect.ref_field
            floor = ceiling = None
        else:
            owner_field = effect.list_field
            # A list guard may read this same field over the same list (e.g.
            # all(shifts, hours >= 20) with a for-each increment on hours). Don't skip:
            # _satisfy_condition seeds members at the guard bound, so the increment 409s.
            # The re-seat stays inside the guard window [floor, ceiling].
            if (effect.list_field, inner.field_name) in protected:
                if _list_subcondition_pinned(action.conditions, effect.list_field,
                                             inner.field_name) is not None:
                    # An `== N` pin admits only one seed.
                    continue
                if _aggregate_guard_reads(action.conditions, effect.list_field,
                                          inner.field_name) is not None:
                    # An aggregate guard has no per-member window. The members are re-seated
                    # as a group by `_fit_aggregate_guarded_increments`.
                    agg_owned = True
                floor = _list_subcondition_floor(action.conditions, effect.list_field,
                                                 inner.field_name)
                ceiling = _list_subcondition_ceiling(action.conditions, effect.list_field,
                                                     inner.field_name)
            else:
                floor = ceiling = None
        endpoint = f"/{effect.ref_entity.lower()}"
        target = aggregate_guarded if agg_owned else totals
        for _ep, _data, of, ref_id in prereqs_raw:
            if _ep == endpoint and of == owner_field:
                key = (ref_id, inner.field_name)
                if key in target:
                    target[key][0] += inner.amount
                else:
                    target[key] = ([inner.amount, effect.ref_entity, owner_field] if agg_owned
                                   else [inner.amount, effect.ref_entity, floor, ceiling])

    data_by_ref = {ref_id: data for _, data, _, ref_id in prereqs_raw}
    for (ref_id, field_name), (amount, ref_entity_name, floor, ceiling) in totals.items():
        ref_entity = ir.entities.get(ref_entity_name)
        if ref_entity is None:
            continue
        field_def = ref_entity.fields.get(field_name)
        value = _increment_headroom_value(field_def, amount)
        if value is None:
            continue
        # Keep the headroom seat inside the guard window [floor, ceiling]; bail (leave the
        # condition-satisfied value) if the increment can't fit in the window — that's a
        # genuinely unsatisfiable action, surfaced by the happy path rather than masked.
        if amount >= 0:
            if floor is not None and value < floor:
                if field_def.maximum is not None and floor + amount > field_def.maximum:
                    continue
                value = floor
            if ceiling is not None and value > ceiling:
                continue
        else:
            if ceiling is not None and value > ceiling:
                if field_def.minimum is not None and ceiling + amount < field_def.minimum:
                    continue
                value = ceiling
            if floor is not None and value < floor:
                continue
        value = int(value) if field_def.type == "int" else round(float(value), 2)
        data_by_ref[ref_id][field_name] = value

    # This runs last. Its sum reads the final seats of the members re-seated above.
    _fit_aggregate_guarded_increments(aggregate_guarded, prereqs_raw, ir, action)


def _composed_expected_by_field(action, base_data: Dict[str, Any], entity) -> Dict[str, Any]:
    """Compute the expected value per same-entity effect field after all effects apply."""
    from .action_model import (
        SetField, IncrementField, Literal, ArithExpr,
        CrossEntityEffect, ForEachEffect,
    )

    expected_by_field = {}  # field_name -> expected value (in effect order)
    for effect in action.effects:
        if isinstance(effect, (CrossEntityEffect, ForEachEffect)):
            # Cross-entity effect assertions are handled separately
            # via _build_cross_entity_effect_assertions
            continue
        if isinstance(effect, SetField):
            if isinstance(effect.value, Literal):
                expected_by_field[effect.field_name] = effect.value.value
            elif isinstance(effect.value, ArithExpr):
                value = effect.value.eval(base_data)
                fdef = entity.fields.get(effect.field_name)
                if fdef is not None and isinstance(fdef.type, str) and fdef.type == "int":
                    value = int(value)  # the GT truncates int targets the same way
                expected_by_field[effect.field_name] = value
        elif isinstance(effect, IncrementField):
            # Chain from the running expected value if a prior effect set this field,
            # otherwise from the entity's initial value.
            current = expected_by_field.get(
                effect.field_name, base_data.get(effect.field_name, 0) or 0
            )
            expected_by_field[effect.field_name] = current + effect.amount

    return expected_by_field


def _effects_overflow_field(action, base_data: Dict[str, Any], entity):
    """Return the first same-entity effect field whose composed result leaves its bounds, or None."""
    expected = _composed_expected_by_field(action, base_data, entity)
    for field_name, value in expected.items():
        if _value_out_of_bounds(value, entity.fields.get(field_name)):
            return field_name
    return None


def _build_effect_assertions(action, base_data: Dict[str, Any], entity) -> List[str]:
    """Build assertion code strings for verifying action effects."""
    expected_by_field = _composed_expected_by_field(action, base_data, entity)
    assertions = [
        _float_assert("result", field_name, expected)
        for field_name, expected in expected_by_field.items()
    ]
    return assertions


def _build_cross_entity_effect_assertions(
    action, prereq_data_map: Dict[str, Dict[str, Any]],
    ce_ref_id_map: Dict[int, str],
    count_limits: dict = None,
) -> List[str]:
    """Build assertion code for verifying cross-entity effects.

    prereq_data_map maps ref_id -> initial data dict for each prereq entity.
    ce_ref_id_map maps effect index -> ref_id (from _build_effect_prereq_steps).
    count_limits: dict of list_field -> max items, used to match the actual
        number of ForEachEffect prereqs created (may be less than 2).
    """
    from .action_model import (
        CrossEntityEffect, ForEachEffect, SetField, IncrementField, Literal,
        ArithExpr, FieldRef,
    )

    if count_limits is None:
        count_limits = {}

    assertions = []

    # Effects on one (ref_id, field_name) compose in order, as the server applies them.
    # Each key holds one Python expression string for the test to evaluate.
    ce_accumulated = {}  # (ref_id, field_name) -> {meta, 'expr': str}
    for i, effect in enumerate(action.effects):
        if not isinstance(effect, CrossEntityEffect):
            continue
        ref_id = ce_ref_id_map.get(i)
        if ref_id is None:
            continue
        inner = effect.effect
        key = (ref_id, inner.field_name)
        meta = {
            'ref_lower': effect.ref_entity.lower(),
            'ref_field': effect.ref_field,
            'ref_entity': effect.ref_entity,
        }

        if isinstance(inner, IncrementField):
            if key in ce_accumulated:
                base = ce_accumulated[key]['expr']  # the prior effect's result
            else:
                ref_data = prereq_data_map.get(ref_id, {})
                initial = ref_data.get(inner.field_name, 0) or 0
                base = repr(initial)
            ce_accumulated[key] = {**meta, 'expr': f'({base} + {inner.amount!r})'}
        elif isinstance(inner, SetField) and isinstance(inner.value, Literal):
            ce_accumulated[key] = {**meta, 'expr': repr(inner.value.value)}
        elif isinstance(inner, SetField) and isinstance(inner.value, FieldRef):
            # The test resolves this against the acting entity's data.
            ce_accumulated[key] = {**meta, 'expr': f'data["{inner.value.path[-1]}"]'}
        elif isinstance(inner, SetField) and isinstance(inner.value, ArithExpr):
            raise RuntimeError(
                f"ArithExpr cross-entity effect not implemented in test assertions: "
                f"{effect.ref_entity}.{inner.field_name} = {inner.value.src}"
            )

    # A set_fieldref's type is unknown here. The test picks float or exact comparison at runtime.
    for (ref_id, field_name), info in ce_accumulated.items():
        ref_lower = info['ref_lower']
        ref_field = info['ref_field']
        ref_entity = info['ref_entity']
        assertions.append(
            f'# Verify cross-entity effect on {ref_entity}\n'
            f'    _ce_resp = client.get(f"/{ref_lower}/{{data[\'{ref_field}\']}}") \n'
            f'    assert _ce_resp.status_code == 200\n'
            f'    _ce_data = _ce_resp.json()\n'
            f'    _expected = {info["expr"]}\n'
            f'    if isinstance(_expected, float):\n'
            f'        assert abs(_ce_data["{field_name}"] - _expected) < 1e-9, '
            f'f"Expected {ref_entity}.{field_name} approx {{_expected}}, '
            f'got {{_ce_data.get(\'{field_name}\')}}"'
            f'\n    else:\n'
            f'        assert _ce_data["{field_name}"] == _expected, '
            f'f"Expected {ref_entity}.{field_name}={{_expected}}, '
            f'got {{_ce_data.get(\'{field_name}\')}}"'
        )

    for (list_field, ref_entity, field_name), value_by_id in _for_each_expected_values(
        action, prereq_data_map, count_limits
    ).items():
        ref_lower = ref_entity.lower()
        for fe_id, expected in value_by_id.items():
            assertions.append(
                f'# Verify for-each effect on {ref_entity} {fe_id}\n'
                f'    _fe_resp = client.get("/{ref_lower}/{fe_id}") \n'
                f'    assert _fe_resp.status_code == 200\n'
                f'    _fe_data = _fe_resp.json()\n'
                f'    {_float_assert("_fe_data", field_name, expected, ref_entity)}'
            )
    return assertions


def _for_each_prereq_ids(effects: tuple, count_limits: dict) -> Dict[int, List[str]]:
    """Map each ForEachEffect's index to the prereq entity ids it will iterate over.

    Effects over the same list field share one set of ids. `_build_effect_prereq_steps`
    creates exactly these entities.
    """
    from .action_model import ForEachEffect

    ids_by_field: Dict[str, List[str]] = {}
    ids_by_index: Dict[int, List[str]] = {}
    counter = 0
    for i, effect in enumerate(effects):
        if not isinstance(effect, ForEachEffect):
            continue
        if effect.list_field not in ids_by_field:
            n_fe = 2
            if effect.list_field in count_limits:
                n_fe = min(n_fe, max(1, count_limits[effect.list_field]))
            ids_by_field[effect.list_field] = [f"_fe_{counter + j}" for j in range(n_fe)]
            counter += n_fe
        ids_by_index[i] = ids_by_field[effect.list_field]
    return ids_by_index


def _for_each_expected_values(
    action, prereq_data_map: Dict[str, Dict[str, Any]], count_limits: dict
) -> Dict[tuple, Dict[str, Any]]:
    """Fold each for-each target's effect chain into an expected value per prereq entity.

    Returns {(list_field, ref_entity, field_name): {prereq_id: value}}. A target whose chain
    contains a non-literal set is omitted.
    """
    from .action_model import ForEachEffect, SetField, IncrementField, Literal

    ids_by_index = _for_each_prereq_ids(action.effects, count_limits)

    groups: Dict[tuple, Dict[str, Any]] = {}
    for i, effect in enumerate(action.effects):
        if not isinstance(effect, ForEachEffect):
            continue
        key = (effect.list_field, effect.ref_entity, effect.effect.field_name)
        entry = groups.setdefault(key, {'ids': ids_by_index[i], 'inner': []})
        entry['inner'].append(effect.effect)

    expected: Dict[tuple, Dict[str, Any]] = {}
    for key, entry in groups.items():
        field_name = key[2]
        foldable = True
        value_by_id = {
            fe_id: prereq_data_map.get(fe_id, {}).get(field_name, 0) or 0
            for fe_id in entry['ids']
        }
        for inner in entry['inner']:
            if isinstance(inner, SetField) and isinstance(inner.value, Literal):
                value_by_id = {fe_id: inner.value.value for fe_id in entry['ids']}
            elif isinstance(inner, IncrementField):
                value_by_id = {
                    fe_id: value + inner.amount for fe_id, value in value_by_id.items()
                }
            else:
                foldable = False
                break
        if foldable:
            expected[key] = value_by_id
    return expected


def _cross_entity_expected_values(action, prereq_data_map, ce_ref_id_map) -> Dict[tuple, Any]:
    """Fold each cross-entity target's effect chain into a concrete expected value.

    Returns {(ref_id, field_name): value}. A chain with a FieldRef or ArithExpr set is omitted.
    """
    from .action_model import CrossEntityEffect, SetField, IncrementField, Literal

    expected: Dict[tuple, Any] = {}
    unfoldable = set()
    for i, effect in enumerate(action.effects):
        if not isinstance(effect, CrossEntityEffect):
            continue
        ref_id = ce_ref_id_map.get(i)
        if ref_id is None:
            continue
        inner = effect.effect
        key = (ref_id, inner.field_name)
        if isinstance(inner, IncrementField):
            if key in expected:
                expected[key] = expected[key] + inner.amount
            else:
                initial = prereq_data_map.get(ref_id, {}).get(inner.field_name, 0) or 0
                expected[key] = initial + inner.amount
        elif isinstance(inner, SetField) and isinstance(inner.value, Literal):
            expected[key] = inner.value.value
            unfoldable.discard(key)
        else:
            unfoldable.add(key)
            expected.pop(key, None)

    return {k: v for k, v in expected.items() if k not in unfoldable}


def _value_out_of_bounds(value, field_def) -> bool:
    """Return whether a computed effect value falls outside a numeric field's declared bounds."""
    if field_def is None:
        return False
    if not (isinstance(field_def.type, str) and field_def.type in ("int", "float")):
        return False
    if not isinstance(value, (int, float)):
        return False
    if field_def.minimum is not None and value < field_def.minimum:
        return True
    return field_def.maximum is not None and value > field_def.maximum


def _cross_entity_effects_overflow(
    action, prereq_data_map, ce_ref_id_map, ir, count_limits: dict = None
):
    """Return the first (ref_entity, field) whose composed result leaves its bounds, or None."""
    from .action_model import CrossEntityEffect

    ref_entity_by_id = {}
    for i, effect in enumerate(action.effects):
        if isinstance(effect, CrossEntityEffect):
            ref_id = ce_ref_id_map.get(i)
            if ref_id is not None:
                ref_entity_by_id[ref_id] = effect.ref_entity

    for (ref_id, field_name), value in _cross_entity_expected_values(
        action, prereq_data_map, ce_ref_id_map
    ).items():
        ref_entity = ir.entities.get(ref_entity_by_id[ref_id])
        if ref_entity is None:
            continue
        if _value_out_of_bounds(value, ref_entity.fields.get(field_name)):
            return (ref_entity.name, field_name)

    for (_list_field, ref_entity_name, field_name), value_by_id in (
        _for_each_expected_values(action, prereq_data_map, count_limits or {}).items()
    ):
        ref_entity = ir.entities.get(ref_entity_name)
        if ref_entity is None:
            continue
        field_def = ref_entity.fields.get(field_name)
        if any(_value_out_of_bounds(v, field_def) for v in value_by_id.values()):
            return (ref_entity_name, field_name)
    return None


def _make_condition_satisfying_data(
    base_data: Dict[str, Any],
    conditions: tuple,
    entity: EntityDef,
    ir: IR,
) -> Dict[str, Any]:
    """Produce entity data that satisfies all conditions.

    `!=` guards are seated last, inside the window the other guards leave.
    """
    from .action_model import Comparison, FieldRef, Literal, CompOp, And

    def _is_neq_on_field(cond) -> bool:
        return (isinstance(cond, Comparison) and cond.op == CompOp.NEQ
                and isinstance(cond.left, FieldRef) and isinstance(cond.right, Literal))

    # A `!=` nested in an `And` needs the same reordering as a top-level one.
    def _flatten(conds):
        flat = []
        for c in conds:
            if isinstance(c, And):
                flat.extend(_flatten(c.conditions))
            else:
                flat.append(c)
        return flat

    data = dict(base_data)
    flat = _flatten(list(conditions))
    ordered = [c for c in flat if not _is_neq_on_field(c)]
    neq_conditions = [c for c in flat if _is_neq_on_field(c)]
    for cond in ordered:
        _satisfy_condition(data, cond, entity, ir)
    for cond in neq_conditions:
        _satisfy_condition(data, cond, entity, ir,
                           sibling_bounds=_sibling_field_bounds(conditions, entity))
    return data


def _sibling_field_bounds(conditions: tuple, entity: EntityDef) -> Dict[str, tuple]:
    """Return the window each field's own comparison guards leave open, as {field_name: (lo, hi)}.

    Strict bounds are narrowed by one step to keep the window inclusive. A field with no
    comparison guard is absent.
    """
    from .action_model import Comparison, FieldRef, Literal, CompOp, And

    def _flatten(conds):
        flat = []
        for c in conds:
            if isinstance(c, And):
                flat.extend(_flatten(c.conditions))
            else:
                flat.append(c)
        return flat

    bounds: Dict[str, tuple] = {}
    for cond in _flatten(list(conditions)):
        if not (isinstance(cond, Comparison) and isinstance(cond.left, FieldRef)
                and isinstance(cond.right, Literal)):
            continue
        val = cond.right.value
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            continue
        field_name = cond.left.path[-1]
        field_def = entity.fields.get(field_name)
        step = 1 if (field_def is not None and field_def.type == "int") else 0.01
        lo, hi = bounds.get(field_name, (None, None))
        match cond.op:
            case CompOp.GT:
                cand = val + step
            case CompOp.GTE:
                cand = val
            case CompOp.LT | CompOp.LTE:
                cand = None
            case _:
                continue
        if cand is not None:
            lo = cand if lo is None else max(lo, cand)
        match cond.op:
            case CompOp.LT:
                cand = val - step
            case CompOp.LTE:
                cand = val
            case _:
                cand = None
        if cand is not None:
            hi = cand if hi is None else min(hi, cand)
        bounds[field_name] = (lo, hi)
    return bounds


def _datetime_shift(value: str, seconds: int) -> str:
    """Shift a 'YYYY-MM-DD hh:mm:ss' datetime string by `seconds`.

    Used to build values just before/after a datetime comparison threshold when
    constructing condition-satisfying or condition-violating test data. The value
    is assumed to be a valid datetime string (comparison thresholds on datetime
    fields are generated in that format).
    """
    dt = _dt.strptime(value, DATETIME_FORMAT)
    return (dt + timedelta(seconds=seconds)).strftime(DATETIME_FORMAT)


def _extract_count_limits(conditions: tuple) -> dict:
    """Extract upper-bound count limits from conditions.

    Returns dict of list_field -> max allowed count. For LTE/LT/EQ conditions
    on count aggregates, this tells how many items the list can contain.
    """
    from .action_model import Comparison, Aggregate, And, Literal, CompOp

    limits = {}

    def _collect(conds):
        for c in conds:
            if isinstance(c, And):
                _collect(c.conditions)
            elif (isinstance(c, Comparison) and isinstance(c.left, Aggregate)
                  and c.left.func == "count" and isinstance(c.right, Literal)):
                val = c.right.value
                if c.op == CompOp.LTE:
                    limit = val
                elif c.op == CompOp.LT:
                    limit = val - 1
                elif c.op == CompOp.EQ:
                    limit = val
                else:
                    continue
                # Take the tightest limit if multiple conditions on same field
                field = c.left.list_field
                if field not in limits or limit < limits[field]:
                    limits[field] = limit

    _collect(conditions)
    return limits


def _build_effect_prereq_steps(
    effects: tuple, entity: EntityDef, ir: IR,
    count_limits: dict = None,
) -> tuple:
    """Build prerequisite POST steps needed for cross-entity effects.

    Multiple CrossEntityEffects sharing the same (ref_field, ref_entity) are
    deduplicated to a single prereq entity, since they all operate on the same
    referenced entity at runtime.

    Args:
        count_limits: dict of list_field -> max items allowed (from count conditions).
            ForEachEffect will create min(2, limit) items to avoid exceeding it.

    Returns:
        (steps, data_map, ce_ref_id_map) where:
        - steps is list of (endpoint, data, field_name, ref_id)
        - data_map is dict of ref_id -> initial data dict
        - ce_ref_id_map maps effect index -> ref_id for cross-entity effects
    """
    from .action_model import CrossEntityEffect, ForEachEffect

    if count_limits is None:
        count_limits = {}

    steps = []
    data_map = {}  # ref_id -> initial data dict
    ce_ref_id_map = {}  # effect_index -> ref_id (for cross-entity effects)
    ce_counter = 0
    # Deduplicate CE prereqs by (ref_field, ref_entity)
    ce_seen = {}  # (ref_field, ref_entity) -> ref_id
    fe_ids_by_index = _for_each_prereq_ids(effects, count_limits)

    for i, effect in enumerate(effects):
        if isinstance(effect, CrossEntityEffect):
            ce_key = (effect.ref_field, effect.ref_entity)
            if ce_key in ce_seen:
                # Reuse existing prereq entity
                ce_ref_id_map[i] = ce_seen[ce_key]
                continue
            ref_entity_def = ir.entities.get(effect.ref_entity)
            if not ref_entity_def:
                raise RuntimeError(
                    f"CrossEntityEffect references unknown entity: {effect.ref_entity}"
                )
            ref_lower = effect.ref_entity.lower()
            ref_id = f"_ce_{ce_counter}"
            ce_counter += 1
            ref_data = generate_entity_test_data(ref_entity_def, enums=ir.enums)
            ref_data["id"] = ref_id
            data_map[ref_id] = dict(ref_data)
            steps.append((f"/{ref_lower}", ref_data, effect.ref_field, ref_id))
            ce_seen[ce_key] = ref_id
            ce_ref_id_map[i] = ref_id

        elif isinstance(effect, ForEachEffect):
            ref_entity_def = ir.entities.get(effect.ref_entity)
            if not ref_entity_def:
                raise RuntimeError(
                    f"ForEachEffect references unknown entity: {effect.ref_entity}"
                )
            ref_lower = effect.ref_entity.lower()
            # A second for-each over the same list reuses the members the first one created.
            for ref_id in fe_ids_by_index[i]:
                if ref_id in data_map:
                    continue
                ref_data = generate_entity_test_data(ref_entity_def, enums=ir.enums)
                ref_data["id"] = ref_id
                data_map[ref_id] = dict(ref_data)
                steps.append((f"/{ref_lower}", ref_data, effect.list_field, ref_id))

    return steps, data_map, ce_ref_id_map


def _build_prereq_steps(conditions: tuple, entity: EntityDef, ir: IR, satisfying: bool,
                        reserved_counts: dict = None,
                        count_limits: dict = None) -> List[tuple]:
    """Build prerequisite POST steps needed for aggregate/anyall conditions.

    Args:
        conditions: action conditions
        entity: the entity that owns the action
        ir: full IR
        satisfying: True to build steps that satisfy conditions, False to violate
        reserved_counts: dict of list_field -> count of items already reserved
            (e.g. from effect prereqs). Count conditions will subtract these.
        count_limits: dict of list_field -> max allowed count (from count conditions).
            AnyAll and sum prereqs will respect these limits.
    """
    from .action_model import Comparison, Aggregate, AnyAll, FieldRef, Literal, CompOp

    steps = []
    ref_counter = [0]  # mutable counter for unique IDs
    # Track items added per list field across all conditions so that
    # later conditions don't exceed count limits set by earlier ones.
    running_counts = {}

    for cond in conditions:
        _collect_prereq_steps(cond, entity, ir, satisfying, steps, ref_counter,
                              reserved_counts=reserved_counts or {},
                              count_limits=count_limits or {},
                              running_counts=running_counts)

    return steps


def _condition_holds(data: Dict, cond, entity: EntityDef, ir: IR) -> bool:
    """Best-effort check whether `data` already satisfies a simple sub-condition.

    Covers the Comparison(FieldRef op Literal) shape that any/all sub-conditions use; for
    anything else returns False so the caller coerces a prereq (safe: an unnecessary
    coercion still satisfies, it just isn't minimal). Numbers and canonical datetime
    strings are both totally ordered, so the operators apply uniformly.
    """
    from .action_model import Comparison, FieldRef, Literal, CompOp

    if not (isinstance(cond, Comparison) and isinstance(cond.left, FieldRef)
            and isinstance(cond.right, Literal)):
        return False
    cur = data.get(cond.left.path[-1])
    val = cond.right.value
    if cur is None:
        return False
    if not _comparable(cur, val):
        return False
    match cond.op:
        case CompOp.EQ: return cur == val
        case CompOp.NEQ: return cur != val
        case CompOp.GT: return cur > val
        case CompOp.GTE: return cur >= val
        case CompOp.LT: return cur < val
        case CompOp.LTE: return cur <= val
    return False


def _cross_satisfy_prereqs(steps, conditions, ir):
    """Ensure prereq entities satisfy AnyAll sub-conditions on their list_field.

    When multiple conditions reference the same list field (e.g. a count condition and
    an any/all condition), prereqs created for one condition may not satisfy the other —
    and a count upper bound (count(list) <= N) can leave the any/all builder no capacity
    to add its own qualifying item, so it relies on this post-pass.

    - all(list, sub): EVERY item on list_field must satisfy sub → apply to all prereqs.
    - any(list, sub): AT LEAST ONE item must satisfy sub → if none already does, coerce
      one existing prereq (otherwise an any guard sharing a count-capped list with no
      qualifying item leaves the GT correctly 409ing its own happy path).
    """
    from .action_model import AnyAll, And

    all_by_field: dict[str, list] = {}
    any_by_field: dict[str, list] = {}

    def _collect(conds):
        for c in conds:
            if isinstance(c, And):
                _collect(c.conditions)
            elif isinstance(c, AnyAll):
                target = all_by_field if c.quantifier == "all" else any_by_field
                target.setdefault(c.list_field, []).append(c)

    _collect(conditions)

    if not all_by_field and not any_by_field:
        return

    # all(): apply every sub-condition to every prereq on the matching list field.
    for _endpoint, data, list_field, _ref_id in steps:
        for aa in all_by_field.get(list_field, ()):
            ref_entity = ir.entities.get(aa.ref_entity)
            if ref_entity:
                _satisfy_condition(data, aa.sub_condition, ref_entity, ir)

    # any(): ensure at least one prereq on the list satisfies the sub-condition. Coerce
    # the first prereq on that field if none already qualifies (after all() coercion).
    for list_field, conds in any_by_field.items():
        field_steps = [s for s in steps if s[2] == list_field]
        if not field_steps:
            continue  # the any builder created its own qualifying item elsewhere
        for aa in conds:
            ref_entity = ir.entities.get(aa.ref_entity)
            if ref_entity is None:
                continue
            if not any(_condition_holds(data, aa.sub_condition, ref_entity, ir)
                       for _e, data, _lf, _r in field_steps):
                _satisfy_condition(field_steps[0][1], aa.sub_condition, ref_entity, ir)


def _fix_sum_prereq_values(all_prereqs_raw, conditions, ir):
    """Redistribute prereq values so aggregate sum conditions hold.

    After cross-satisfaction and effect prereq generation, the sum of a field
    across all prereqs in a list may violate the original aggregate condition
    (e.g. extra prereqs added by effects, or cross-satisfy changed values).
    This recalculates the actual sums and redistributes if needed.
    """
    from .action_model import Comparison, Aggregate, And, CompOp, Literal

    by_list_field = {}
    for endpoint, data, list_field, ref_id in all_prereqs_raw:
        by_list_field.setdefault(list_field, []).append(data)

    def _find_sum_conditions(conds):
        result = []
        for c in conds:
            if isinstance(c, And):
                result.extend(_find_sum_conditions(c.conditions))
            elif (isinstance(c, Comparison) and isinstance(c.left, Aggregate)
                  and c.left.func == "sum"):
                result.append(c)
        return result

    for cond in _find_sum_conditions(conditions):
        agg = cond.left
        if not isinstance(cond.right, Literal):
            continue
        threshold = cond.right.value
        prereq_datas = by_list_field.get(agg.list_field, [])
        if not prereq_datas:
            continue

        ref_entity_def = ir.entities.get(agg.ref_entity)
        if not ref_entity_def or agg.value_field not in ref_entity_def.fields:
            continue
        field_def = ref_entity_def.fields[agg.value_field]

        current_sum = sum(d.get(agg.value_field, 0) for d in prereq_datas)
        condition_holds = {
            CompOp.GT: current_sum > threshold,
            CompOp.GTE: current_sum >= threshold,
            CompOp.EQ: current_sum == threshold,
            CompOp.LT: current_sum < threshold,
            CompOp.LTE: current_sum <= threshold,
            CompOp.NEQ: current_sum != threshold,
        }.get(cond.op, False)

        if condition_holds:
            continue

        n = len(prereq_datas)
        target_values = _sum_target_values(cond.op, threshold, n=n, satisfying=True)
        if target_values is None:
            continue

        clamped_values = []
        for i, data in enumerate(prereq_datas):
            clamped = target_values[i]
            if field_def.minimum is not None:
                clamped = max(clamped, field_def.minimum)
            if field_def.maximum is not None:
                clamped = min(clamped, field_def.maximum)
            # Re-coerce AFTER clamping: a float bound (e.g. maximum=2000.0 on an int
            # field) would otherwise turn `clamped` into a float via min()/max().
            if field_def.type == "int":
                clamped = int(clamped)
            data[agg.value_field] = clamped
            clamped_values.append(clamped)

        # Verify the clamped sum still satisfies the condition
        clamped_sum = sum(clamped_values)
        still_holds = {
            CompOp.GT: clamped_sum > threshold,
            CompOp.GTE: clamped_sum >= threshold,
            CompOp.EQ: clamped_sum == threshold,
            CompOp.LT: clamped_sum < threshold,
            CompOp.LTE: clamped_sum <= threshold,
            CompOp.NEQ: clamped_sum != threshold,
        }.get(cond.op, False)
        if not still_holds:
            raise RuntimeError(
                f"Sum prereq fix left condition unsatisfied: "
                f"sum({clamped_values})={clamped_sum} {cond.op.value} {threshold}. "
                f"Field {agg.value_field} constraints: "
                f"min={field_def.minimum}, max={field_def.maximum}"
            )


def _collect_prereq_steps(cond, entity, ir, satisfying, steps, ref_counter,
                          reserved_counts=None, count_limits=None,
                          running_counts=None):
    """Recursively collect prereq steps for a condition.

    Args:
        reserved_counts: items reserved by effect prereqs (from caller)
        count_limits: max items allowed per list field (from count conditions)
        running_counts: mutable dict tracking items added so far across conditions.
            Updated in-place as prereqs are added. Ensures multiple conditions on the
            same list field don't collectively exceed count limits.
    """
    from .action_model import Comparison, Aggregate, AnyAll, And, FieldRef, Literal, CompOp

    if reserved_counts is None:
        reserved_counts = {}
    if count_limits is None:
        count_limits = {}
    if running_counts is None:
        running_counts = {}

    def _available_capacity(list_field):
        """How many more items can be added to this list field."""
        if list_field not in count_limits:
            return float('inf')
        limit = count_limits[list_field]
        used = reserved_counts.get(list_field, 0) + running_counts.get(list_field, 0)
        return max(0, limit - used)

    def _record_added(list_field, n=1):
        """Record that n items were added to a list field."""
        running_counts[list_field] = running_counts.get(list_field, 0) + n

    if isinstance(cond, And):
        for sub in cond.conditions:
            _collect_prereq_steps(sub, entity, ir, satisfying, steps, ref_counter,
                                  reserved_counts=reserved_counts,
                                  count_limits=count_limits,
                                  running_counts=running_counts)
    elif isinstance(cond, Comparison) and isinstance(cond.left, Aggregate):
        agg = cond.left
        ref_entity = ir.entities.get(agg.ref_entity)
        if not ref_entity:
            raise RuntimeError(f"Aggregate references unknown entity: {agg.ref_entity}")
        ref_lower = agg.ref_entity.lower()

        if agg.func == "count":
            val = cond.right.value if isinstance(cond.right, Literal) else 0
            n_needed = _count_needed(cond.op, val, satisfying=satisfying)
            # Subtract items already reserved (effect prereqs) AND items already
            # added by other conditions on the same list field.
            n_already = reserved_counts.get(agg.list_field, 0) + running_counts.get(agg.list_field, 0)
            n_needed = max(0, n_needed - n_already)
            # Never exceed the tightest upper-bound count limit when satisfying: with
            # two guards like count <= 2 AND count <= 3, processing the looser one would
            # otherwise top the list up to 3 and violate the tighter <= 2. count_limits
            # already holds the tightest LTE/LT/EQ limit for this field.
            if satisfying and agg.list_field in count_limits:
                room = max(0, count_limits[agg.list_field] - n_already)
                n_needed = min(n_needed, room)
            for i in range(n_needed):
                ref_id = f"_prereq_{ref_counter[0]}"
                ref_counter[0] += 1
                ref_data = generate_entity_test_data(ref_entity, enums=ir.enums)
                ref_data["id"] = ref_id
                steps.append((f"/{ref_lower}", ref_data, agg.list_field, ref_id))
            _record_added(agg.list_field, n_needed)

        elif agg.func == "sum":
            if not isinstance(cond.right, Literal):
                raise RuntimeError(f"Sum aggregate condition has non-Literal right side: {cond.right}")
            threshold = cond.right.value
            ref_entity_def = ir.entities.get(agg.ref_entity)
            if not ref_entity_def or agg.value_field not in ref_entity_def.fields:
                raise RuntimeError(
                    f"Sum aggregate references unknown entity/field: "
                    f"{agg.ref_entity}.{agg.value_field}"
                )
            field_def = ref_entity_def.fields[agg.value_field]

            # `n_refs` is the first member count to try, not a ceiling. The search below can go
            # up to `n_max`.
            capacity = _available_capacity(agg.list_field)
            n_refs = min(2, int(capacity)) if capacity != float('inf') else 2
            # Each extra member adds a POST to the test. Without a declared capacity the cap is 12.
            n_max = int(capacity) if capacity != float('inf') else 12
            if n_refs < 1:
                # No capacity left; skip sum prereqs (existing items should already
                # be handled by _fix_sum_prereq_values)
                return
            from .action_model import CompOp

            def _clamp(target_val):
                """Return `target_val` moved inside the value field's declared bounds."""
                clamped = int(target_val) if field_def.type == "int" else target_val
                if field_def.minimum is not None:
                    clamped = max(clamped, field_def.minimum)
                if field_def.maximum is not None:
                    clamped = min(clamped, field_def.maximum)
                return int(clamped) if field_def.type == "int" else clamped

            def _holds(total):
                return {
                    CompOp.GT: total > threshold,
                    CompOp.GTE: total >= threshold,
                    CompOp.EQ: total == threshold,
                    CompOp.LT: total < threshold,
                    CompOp.LTE: total <= threshold,
                    CompOp.NEQ: total != threshold,
                }.get(cond.op, False)

            # A declared min or max can stop a fixed member count from reaching the needed sum.
            # Counts are tried from `n_refs` down to 0, then up to `n_max`.
            counts_to_try = list(range(n_refs, -1, -1)) + list(range(n_refs + 1, n_max + 1))
            chosen = None
            for n_try in counts_to_try:
                if n_try == 0:
                    candidate = []
                else:
                    target_values = _sum_target_values(
                        cond.op, threshold, n=n_try, satisfying=satisfying
                    )
                    if target_values is None:
                        continue
                    candidate = [_clamp(v) for v in target_values]
                if _holds(sum(candidate)) == satisfying:
                    chosen = candidate
                    break

            if chosen is None:
                raise RuntimeError(
                    f"No member count in 0..{max(n_refs, n_max)} makes sum({agg.value_field}) "
                    f"{'satisfy' if satisfying else 'violate'} {cond.op.value} {threshold} "
                    f"within the field's bounds "
                    f"(min={field_def.minimum}, max={field_def.maximum}). Condition: {cond}"
                )

            if chosen:
                for clamped in chosen:
                    ref_id = f"_prereq_{ref_counter[0]}"
                    ref_counter[0] += 1
                    ref_data = generate_entity_test_data(ref_entity_def, enums=ir.enums)
                    ref_data["id"] = ref_id
                    ref_data[agg.value_field] = clamped
                    # Literal type must match the declared field type.
                    if field_def.type == "int":
                        assert isinstance(clamped, int), (
                            f"int field {agg.ref_entity}.{agg.value_field} got "
                            f"non-int prereq value {clamped!r}"
                        )
                    steps.append((f"/{ref_lower}", ref_data, agg.list_field, ref_id))
                _record_added(agg.list_field, len(chosen))

    elif isinstance(cond, AnyAll):
        ref_entity = ir.entities.get(cond.ref_entity)
        if not ref_entity:
            raise RuntimeError(f"AnyAll references unknown entity: {cond.ref_entity}")
        ref_lower = cond.ref_entity.lower()

        if satisfying:
            if cond.quantifier == "any":
                # Need at least one ref that satisfies sub_condition
                capacity = _available_capacity(cond.list_field)
                if capacity < 1:
                    # No room — existing items on the list should already satisfy
                    # via cross-satisfaction. Skip creating a new prereq.
                    return
                ref_id = f"_prereq_{ref_counter[0]}"
                ref_counter[0] += 1
                ref_data = generate_entity_test_data(ref_entity, enums=ir.enums)
                ref_data["id"] = ref_id
                _satisfy_condition(ref_data, cond.sub_condition, ref_entity, ir)
                steps.append((f"/{ref_lower}", ref_data, cond.list_field, ref_id))
                _record_added(cond.list_field)
            else:  # "all"
                # Need all refs to satisfy — create up to 2, respecting count limits
                capacity = _available_capacity(cond.list_field)
                n_create = min(2, int(capacity)) if capacity != float('inf') else 2
                for i in range(n_create):
                    ref_id = f"_prereq_{ref_counter[0]}"
                    ref_counter[0] += 1
                    ref_data = generate_entity_test_data(ref_entity, enums=ir.enums)
                    ref_data["id"] = ref_id
                    _satisfy_condition(ref_data, cond.sub_condition, ref_entity, ir)
                    steps.append((f"/{ref_lower}", ref_data, cond.list_field, ref_id))
                _record_added(cond.list_field, n_create)
        else:
            if cond.quantifier == "any":
                # For violation: no refs, or refs that don't satisfy
                # Simplest: no prereqs (empty list → any returns False)
                pass
            else:  # "all"
                # For violation: create one ref that violates
                ref_id = f"_prereq_{ref_counter[0]}"
                ref_counter[0] += 1
                ref_data = generate_entity_test_data(ref_entity, enums=ir.enums)
                ref_data["id"] = ref_id
                violating = _make_condition_violating_data(ref_data, cond.sub_condition, ref_entity, ir)
                if violating is None:
                    # Can't violate sub-condition within field constraints; skip prereq
                    logger.warning(
                        f"Cannot generate violating prereq for AnyAll condition on "
                        f"{ref_entity.name}: sub_condition {cond.sub_condition} cannot be "
                        f"violated within field constraints. Skipping."
                    )
                    ref_counter[0] -= 1  # undo counter increment
                    return steps  # return steps collected so far
                ref_data = violating
                ref_data["id"] = ref_id
                steps.append((f"/{ref_lower}", ref_data, cond.list_field, ref_id))
                _record_added(cond.list_field)


def _count_needed(op, val, satisfying: bool) -> int:
    """How many items needed to satisfy/violate a count comparison."""
    from .action_model import CompOp
    if satisfying:
        match op:
            case CompOp.GT: return val + 1
            case CompOp.GTE: return val
            case CompOp.EQ: return val
            case CompOp.LT: return max(0, val - 1)
            case CompOp.LTE: return val
            case _: return 1
    else:
        match op:
            case CompOp.GT:
                if val < 0:
                    raise RuntimeError(
                        f"Cannot violate count > {val}: count is always >= 0"
                    )
                return 0  # count=0 does NOT satisfy > val (for val>=0)
            case CompOp.GTE:
                if val <= 0:
                    raise RuntimeError(
                        f"Cannot violate count >= {val}: count is always >= 0"
                    )
                return 0  # count=0 does NOT satisfy >= val (for val>0)
            case CompOp.EQ: return 0 if val != 0 else 1  # count=0 violates ==N (N>0), count=1 violates ==0
            case CompOp.LT: return val  # count=val does NOT satisfy < val
            case CompOp.LTE: return val + 1  # count=val+1 does NOT satisfy <= val
            case _: return 0
    return 0


def _sum_share_at_most(threshold, n: int):
    """Return an equal share for n items whose actual sum is verified to be <= threshold.

    Raises RuntimeError if 64 float steps below `threshold / n` still overshoot.
    """
    import math

    share = threshold / n
    for _ in range(64):
        if sum([share] * n) <= threshold:
            return share
        share = math.nextafter(share, float("-inf"))
    raise RuntimeError(
        f"No equal share of {threshold} across {n} items sums to <= {threshold}: "
        f"stepped down 64 floats from {threshold / n} and still overshoots"
    )


def _sum_target_values(op, threshold, n: int, satisfying: bool):
    """Target values for n items so their sum satisfies/violates the comparison.

    Returns a list of n values (not a single value) because some operators
    (like EQ) need non-uniform distribution across items.

    Uses math.ceil for >= to avoid integer truncation issues
    (e.g., threshold=5, n=2: 5/2=2.5 -> int(2)*2=4 < 5).
    """
    import math
    from .action_model import CompOp
    if satisfying:
        match op:
            case CompOp.GT:
                each = (threshold / n) + 1
                return [each] * n
            case CompOp.GTE:
                each = math.ceil(threshold / n)
                return [each] * n
            case CompOp.EQ:
                # Distribute threshold exactly: first (n-1) items get threshold//n,
                # last item gets the remainder so sum == threshold exactly
                base = threshold // n
                remainder = threshold - base * (n - 1)
                return [base] * (n - 1) + [remainder]
            case CompOp.LT:
                each = max(0, (threshold / n) - 1)
                return [each] * n
            case CompOp.LTE:
                # n copies of `threshold / n` can round to just over the threshold.
                return [_sum_share_at_most(threshold, n)] * n
            case _:
                each = threshold / n
                return [each] * n
    else:
        match op:
            case CompOp.GT:
                if threshold < 0:
                    raise RuntimeError(
                        f"Cannot violate sum > {threshold}: sum of non-negative values is always >= 0"
                    )
                return [0] * n  # sum=0 does NOT satisfy > threshold (for threshold>=0)
            case CompOp.GTE:
                if threshold <= 0:
                    raise RuntimeError(
                        f"Cannot violate sum >= {threshold}: sum of non-negative values is always >= 0"
                    )
                return [0] * n  # sum=0 does NOT satisfy >= threshold (for threshold>0)
            case CompOp.LT:
                each = (threshold / n) + 1  # sum > threshold does NOT satisfy < threshold
                return [each] * n
            case CompOp.LTE:
                each = (threshold / n) + 1  # sum > threshold does NOT satisfy <= threshold
                return [each] * n
            case CompOp.EQ:
                each = 0 if threshold != 0 else 1  # sum != threshold
                return [each] * n
            case _:
                raise RuntimeError(f"Unhandled CompOp in _sum_target_values: {op}")
    raise RuntimeError(f"Unhandled branch in _sum_target_values: satisfying={satisfying}")


def _safe_string(desired: str, field_def: Optional[FieldDef]) -> str:
    """Return a string that respects field_def's min_len/max_len constraints."""
    if field_def is None:
        return desired
    max_len = field_def.max_len
    min_len = field_def.min_len
    result = desired
    if max_len is not None and len(result) > max_len:
        result = result[:max_len]
    if min_len is not None and len(result) < min_len:
        result = result + "x" * (min_len - len(result))
    return result


def _comparable(current, candidate) -> bool:
    """True when `current` can be order-compared with `candidate` to reconcile two
    guards on one field. Both numeric, or both strings (canonical datetime strings sort
    chronologically). bool is excluded — it's an int subclass but not an ordered guard
    target here. Prevents a looser sibling guard from clobbering a tighter one."""
    if current is None:
        return False
    num = (int, float)
    if isinstance(current, num) and not isinstance(current, bool) \
            and isinstance(candidate, num) and not isinstance(candidate, bool):
        return True
    return isinstance(current, str) and isinstance(candidate, str)


def _satisfy_condition(data: Dict, cond, entity: EntityDef, ir: IR, sibling_bounds=None):
    """Modify data in-place to satisfy a condition.

    `sibling_bounds` maps a field to the inclusive (lo, hi) window its other guards leave open.
    Only the `!=` repair uses it.
    """
    from .action_model import Comparison, IsNull, IsNotNull, And, FieldRef, Literal, CompOp

    sibling_bounds = sibling_bounds or {}

    if isinstance(cond, And):
        for sub in cond.conditions:
            _satisfy_condition(data, sub, entity, ir, sibling_bounds=sibling_bounds)
    elif isinstance(cond, IsNotNull):
        if isinstance(cond.expr, FieldRef):
            field_name = cond.expr.path[-1]
            if data.get(field_name) is None:
                field_def = entity.fields.get(field_name)
                if field_def:
                    data[field_name] = _generate_field_value(field_name, field_def, enums=ir.enums)
    elif isinstance(cond, IsNull):
        if isinstance(cond.expr, FieldRef):
            field_name = cond.expr.path[-1]
            data[field_name] = None
    elif isinstance(cond, Comparison):
        if isinstance(cond.left, FieldRef) and isinstance(cond.right, Literal):
            field_name = cond.left.path[-1]
            val = cond.right.value
            field_def = entity.fields.get(field_name)
            current = data.get(field_name)
            match cond.op:
                case CompOp.EQ:
                    data[field_name] = val
                case CompOp.NEQ:
                    # Only adjust if the current value actually equals val (i.e. would
                    # violate !=). Otherwise leave it — overwriting would clobber a value
                    # already set to satisfy a sibling condition on the same field (e.g.
                    # estimated_cost >= 100 then != 0 must not reset cost to 1).
                    if current is not None and current != val:
                        pass  # already satisfies !=, keep it
                    elif isinstance(val, (int, float)):
                        # The new value must stay within [min, max]. The tries are val+step,
                        # val-step, then a scan of the range.
                        step = 1 if (field_def is None or field_def.type == "int") else 0.01
                        fmin = field_def.minimum if field_def is not None else None
                        fmax = field_def.maximum if field_def is not None else None
                        # The field's other guards can be tighter than its declared range.
                        sib_lo, sib_hi = sibling_bounds.get(field_name, (None, None))
                        if sib_lo is not None:
                            fmin = sib_lo if fmin is None else max(fmin, sib_lo)
                        if sib_hi is not None:
                            fmax = sib_hi if fmax is None else min(fmax, sib_hi)

                        def _in_range(x):
                            if fmin is not None and x < fmin:
                                return False
                            if fmax is not None and x > fmax:
                                return False
                            return True

                        candidate = val + step
                        if not _in_range(candidate):
                            candidate = val - step
                        if not _in_range(candidate):
                            # A linear scan is cheap since ranges are small in practice.
                            candidate = None
                            if fmin is not None and fmax is not None:
                                lo = int(fmin) if (field_def is None or field_def.type == "int") else fmin
                                x = lo
                                count = 0
                                while (fmax is None or x <= fmax) and count < 1000:
                                    if x != val and _in_range(x):
                                        candidate = x
                                        break
                                    x += step
                                    count += 1
                            if candidate is None:
                                candidate = val + step  # unbounded / unsatisfiable-elsewhere
                        data[field_name] = candidate
                    elif isinstance(val, str):
                        neq_str = _safe_string(val + "_x" if val else "other", field_def)
                        if neq_str == val:
                            neq_str = _safe_string("z" + val if val else "zz", field_def)
                        data[field_name] = neq_str
                    else:
                        data[field_name] = "other"
                case CompOp.GT:
                    # A datetime string steps forward one second. Canonical datetime strings sort
                    # chronologically, which lets max() keep a tighter bound set earlier.
                    if isinstance(val, str):
                        candidate = _datetime_shift(val, 1)
                        if _comparable(current, candidate):
                            data[field_name] = max(current, candidate)
                        else:
                            data[field_name] = candidate
                    # A numeric value that already satisfies > val is kept. It may already sit
                    # under a sibling upper bound.
                    elif _comparable(current, val) and current > val:
                        data[field_name] = current
                    else:
                        step = 1 if isinstance(val, int) else 0.01
                        data[field_name] = val + step
                case CompOp.GTE:
                    if _comparable(current, val):
                        data[field_name] = max(current, val)
                    else:
                        data[field_name] = val
                case CompOp.LT:
                    # A datetime string steps back one second. min() mirrors the GT case's max().
                    if isinstance(val, str):
                        candidate = _datetime_shift(val, -1)
                        if _comparable(current, candidate):
                            data[field_name] = min(current, candidate)
                        else:
                            data[field_name] = candidate
                    # A numeric value that already satisfies < val is kept, as in the GT case.
                    elif _comparable(current, val) and current < val:
                        data[field_name] = current
                    else:
                        step = 1 if isinstance(val, int) else 0.01
                        data[field_name] = val - step
                case CompOp.LTE:
                    if _comparable(current, val):
                        data[field_name] = min(current, val)
                    else:
                        data[field_name] = val

            # Clamp numeric values to field constraints and verify condition still holds
            if field_def is not None and field_name in data and isinstance(data[field_name], (int, float)):
                original = data[field_name]
                if field_def.minimum is not None:
                    data[field_name] = max(data[field_name], field_def.minimum)
                if field_def.maximum is not None:
                    data[field_name] = min(data[field_name], field_def.maximum)
                # Re-coerce AFTER clamping: a float bound on an int field would otherwise
                # turn the value into a float via min()/max() and fail strict int validation.
                if field_def.type == "int" and isinstance(data[field_name], float):
                    data[field_name] = int(data[field_name])
                if data[field_name] != original:
                    # Verify condition still satisfied after clamping
                    clamped_val = data[field_name]
                    still_satisfied = True
                    match cond.op:
                        case CompOp.EQ: still_satisfied = clamped_val == val
                        case CompOp.NEQ: still_satisfied = clamped_val != val
                        case CompOp.GT: still_satisfied = clamped_val > val
                        case CompOp.GTE: still_satisfied = clamped_val >= val
                        case CompOp.LT: still_satisfied = clamped_val < val
                        case CompOp.LTE: still_satisfied = clamped_val <= val
                    if not still_satisfied:
                        raise RuntimeError(
                            f"Cannot satisfy condition {field_name} {cond.op.value} {val} "
                            f"within field constraints (min={field_def.minimum}, max={field_def.maximum}). "
                            f"Wanted {original}, clamped to {clamped_val}. "
                            f"This indicates a schema/action inconsistency."
                        )


def _make_condition_violating_data(
    base_data: Dict[str, Any],
    condition,
    entity: EntityDef,
    ir: IR,
) -> Optional[Dict[str, Any]]:
    """Produce entity data that violates a specific condition but respects field constraints.

    Returns None if the violation is impossible (e.g. field min == guard boundary).
    """
    from .action_model import Comparison, IsNull, IsNotNull, And, AnyAll, Aggregate, FieldRef, Literal, CompOp

    data = dict(base_data)
    if isinstance(condition, Comparison) and isinstance(condition.left, Aggregate):
        # Aggregate conditions: violation depends on the operator.
        # For GT/GTE/EQ: empty list (count=0, sum=0) violates the condition.
        # For LT/LTE: prereqs created by _build_prereq_steps will populate the list
        #   with enough items to exceed the threshold, so we just init an empty list
        #   here as a placeholder — prereqs will be wired in by the caller.
        agg = condition.left
        val = condition.right.value if isinstance(condition.right, Literal) else 0
        match condition.op:
            case CompOp.GT | CompOp.GTE:
                data[agg.list_field] = []
            case CompOp.LT | CompOp.LTE:
                # Prereqs will add enough refs to violate the condition.
                # Skip if too many prereqs needed (threshold too high).
                max_prereqs = 10
                n_needed = _count_needed(condition.op, val, satisfying=False) if agg.func == "count" else 2
                if n_needed > max_prereqs:
                    raise RuntimeError(
                        f"Aggregate LT/LTE violation needs {n_needed} prereqs (max {max_prereqs}). "
                        f"Condition: {condition}"
                    )
                data[agg.list_field] = []
            case CompOp.EQ:
                if val != 0:
                    data[agg.list_field] = []
                else:
                    # count==0 violated by adding items (prereqs handle it)
                    data[agg.list_field] = []
            case CompOp.NEQ:
                raise RuntimeError(
                    f"Aggregate NEQ violation not implemented. Condition: {condition}"
                )
    elif isinstance(condition, Comparison):
        if isinstance(condition.left, FieldRef) and isinstance(condition.right, Literal):
            field_name = condition.left.path[-1]
            val = condition.right.value
            field_def = entity.fields.get(field_name)
            # For enum fields, use a different valid enum value instead of "WRONG_VALUE"
            is_enum = (
                field_def is not None
                and isinstance(field_def.type, str)
                and field_def.type in ir.enums
            )
            match condition.op:
                case CompOp.EQ:
                    if isinstance(val, (int, float)):
                        # Any value != val violates `== val`. Pick one that stays in
                        # bounds: step DOWN if there's room above the minimum, else UP.
                        # (val + 999 alone clamps back to val when val sits at the max,
                        # e.g. completion_ratio == 100.0 on a [0, 100] field, which then
                        # reads as "violation impossible" and drops the guard test.)
                        step = 1 if isinstance(val, int) else 1.0
                        lo = field_def.minimum if field_def is not None else None
                        if lo is None or val - step >= lo:
                            data[field_name] = val - step
                        else:
                            data[field_name] = val + step
                    elif is_enum:
                        enum_values = ir.enums[field_def.type].values
                        other_values = [v for v in enum_values if v != val]
                        if other_values:
                            data[field_name] = other_values[0]
                        else:
                            raise RuntimeError(
                                f"Only one enum value for {field_name}, can't violate EQ condition"
                            )
                    else:
                        # Generate a different string that respects constraints
                        candidate = _safe_string("WRONG_VALUE", field_def)
                        if candidate == val:
                            candidate = _safe_string("OTHER_VAL", field_def)
                        if candidate == val:
                            raise RuntimeError(
                                f"Can't produce distinct violating string for {field_name} "
                                f"(val={val!r}, max_len={field_def.max_len if field_def else None})"
                            )
                        data[field_name] = candidate
                case CompOp.NEQ:
                    data[field_name] = val
                case CompOp.GT:
                    # Any value <= val violates `> val`; val itself is the simplest.
                    data[field_name] = val
                case CompOp.GTE:
                    # Need a value < val. For datetime (string), step back one second;
                    # for numerics, subtract one unit.
                    if isinstance(val, str):
                        data[field_name] = _datetime_shift(val, -1)
                    else:
                        data[field_name] = val - 1 if isinstance(val, int) else val - 1.0
                case CompOp.LT:
                    # Any value >= val violates `< val`; val itself is the simplest.
                    data[field_name] = val
                case CompOp.LTE:
                    # Need a value > val. For datetime (string), step forward one second.
                    if isinstance(val, str):
                        data[field_name] = _datetime_shift(val, 1)
                    else:
                        data[field_name] = val + 1 if isinstance(val, int) else val + 1.0
            # Clamp to field constraints so the entity can actually be created.
            # If clamping makes the value satisfy the condition again, return None
            # to signal the guard failure test is impossible.
            if field_def is not None and field_name in data and isinstance(data[field_name], (int, float)):
                clamped = False
                if field_def.minimum is not None and data[field_name] < field_def.minimum:
                    data[field_name] = field_def.minimum
                    clamped = True
                if field_def.maximum is not None and data[field_name] > field_def.maximum:
                    data[field_name] = field_def.maximum
                    clamped = True
                # Re-coerce AFTER clamping: a float bound on an int field would otherwise
                # leak a float (the bound is assigned directly above) and fail strict int
                # validation, making the entity uncreatable.
                if field_def.type == "int" and isinstance(data[field_name], float):
                    data[field_name] = int(data[field_name])
                if clamped:
                    # Check if the clamped value still violates the condition
                    clamped_val = data[field_name]
                    still_violates = False
                    match condition.op:
                        case CompOp.GT:
                            still_violates = not (clamped_val > val)
                        case CompOp.GTE:
                            still_violates = not (clamped_val >= val)
                        case CompOp.LT:
                            still_violates = not (clamped_val < val)
                        case CompOp.LTE:
                            still_violates = not (clamped_val <= val)
                        case CompOp.EQ:
                            still_violates = clamped_val != val
                        case CompOp.NEQ:
                            still_violates = clamped_val == val
                    if not still_violates:
                        logger.warning(
                            f"Can't produce violating value for {field_name} {condition.op.value} {val} "
                            f"within constraints (min={field_def.minimum}, max={field_def.maximum}). "
                            f"Skipping guard failure test."
                        )
                        return None
    elif isinstance(condition, IsNotNull):
        if isinstance(condition.expr, FieldRef):
            field_name = condition.expr.path[-1]
            data[field_name] = None
    elif isinstance(condition, IsNull):
        if isinstance(condition.expr, FieldRef):
            field_name = condition.expr.path[-1]
            field_def = entity.fields.get(field_name)
            # Use a type-appropriate non-null value that respects constraints
            if field_def:
                data[field_name] = _generate_field_value(field_name, field_def, enums=ir.enums)
            else:
                data[field_name] = "not_null_value"
    elif isinstance(condition, And):
        # Violate the first sub-condition
        if condition.conditions:
            return _make_condition_violating_data(base_data, condition.conditions[0], entity, ir)
    elif isinstance(condition, AnyAll):
        # For any: empty list → any returns False. For all: prereqs handle violation.
        if condition.quantifier == "any":
            data[condition.list_field] = []
    return data


def generate_entity_test_data(entity: EntityDef, enums: Optional[Dict] = None) -> Dict[str, Any]:
    """Generate test data for an entity. Pass enums dict to generate valid enum values."""
    data = {}
    for field_name, field in entity.fields.items():
        data[field_name] = _generate_field_value(
            field_name,
            field,
            for_code_generation=False,
            enums=enums,
        )
    return data


def generate_analytics_endpoint_setup_data(
    endpoint: AnalyticsEndpoint, ir: IR
) -> List[Dict[str, Any]]:
    """Generate setup data for analytics endpoint tests"""
    setup_data = []

    # Determine which entities the endpoint needs
    scope_entity = None
    if isinstance(endpoint.scope, (ScopeAll, ScopeEntity)):
        scope_entity = endpoint.scope.entity

    if scope_entity and scope_entity in ir.entities:
        entity = ir.entities[scope_entity]
        # Create 3 test entities for the operation
        for i in range(3):
            test_data = generate_entity_test_data(entity, enums=ir.enums)
            test_data["id"] = f"op_test_{i}"
            test_data["_entity_type"] = entity.name
            setup_data.append(test_data)

    return setup_data
