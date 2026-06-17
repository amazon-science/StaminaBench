"""Test code generation using TestSpecs"""

from typing import List
import random
import string

from ..ir.model import IR, RefType, ListType
from ..ir.test_model import generate_test_specs, _generate_field_value


def generate_common_test_logic(ir: IR, standalone_mode: bool = False) -> str:
    """Generate common test logic using TestSpec.generate_code() methods"""
    specs = generate_test_specs(ir)

    # Generate entity-specific test data
    # Sort entities and fields for deterministic code generation
    data_gen_code = "def generate_test_data(entity_type):\n"
    data_gen_code += '    """Generate test data for any entity type"""\n'

    for entity_name, entity_def in sorted(ir.entities.items()):
        data_items = []
        for field_name, field_def in sorted(entity_def.fields.items()):
            # Use shared utility function for code generation
            value_code = _generate_field_value(
                field_name, field_def, for_code_generation=True,
                enums=ir.enums,
            )
            data_items.append(f"'{field_name}': {value_code}")

        test_data = "{" + ", ".join(data_items) + "}"
        data_gen_code += f"    if entity_type == '{entity_name}':\n"
        data_gen_code += f"        return {test_data}\n"

    data_gen_code += "    # Generic fallback\n"
    data_gen_code += '    return {"id": f"test_{random_id()}"}\n\n'

    # Generate test functions using appropriate method
    test_functions = []
    for spec in specs:
        if standalone_mode and hasattr(spec, "generate_standalone_code"):
            test_code = spec.generate_standalone_code()
        else:
            test_code = spec.generate_code()
        test_functions.append(test_code)

    return data_gen_code + "\n".join(test_functions)


def generate_pytest_tests(ir: IR, rng=None) -> str:
    """Generate pytest test file from IR using TestSpecs and fixtures

    Args:
        ir: The IR schema
        rng: Random number generator (numpy Generator) or seed (int)
    """
    from ..ir.fixture_model import FixtureBuilder, generate_fixture_code
    import numpy as np
    from typing import Union, Optional

    # Generate fixtures
    fixture_builder = FixtureBuilder()
    fixture_data = fixture_builder.make_baseline(ir, rng=rng)
    fixture_code = generate_fixture_code(fixture_data)

    # Generate imports and setup
    imports = '''import pytest
import random
import string
from fastapi.testclient import TestClient
from app.main import app

def random_id():
    return ''.join(random.choices(string.ascii_lowercase, k=8))

@pytest.fixture
def client():
    """FastAPI test client"""
    client = TestClient(app)
    client._is_persistent = False  # TestClient resets between tests
    return client

# ignore the decorator for pytest tests
from functools import wraps
def feedback_message(message: str):
    def decorator(fn):
        @wraps(fn)
        def new_fn(*args, **kwargs):
            return fn(*args, **kwargs)
        return new_fn
    return decorator
'''

    # Get common test logic
    common_tests = generate_common_test_logic(ir)

    return imports + fixture_code + common_tests


def generate_standalone_tests(ir: IR, additional_test_specs: List = None) -> str:
    """Generate standalone test suite from IR using TestSpec.generate_code() methods

    Args:
        ir: The IR to generate tests from
        additional_test_specs: Optional list of additional TestSpec instances to include
    """

    # Generate the main test runner structure with requests-based client
    imports = '''#!/usr/bin/env python3
import argparse
import requests
import json
import random
import string
import sys
from typing import Dict, List, Any

# decorator for feedback messages based on tests results
from functools import wraps
def feedback_message(message: str):
    def decorator(fn):
        @wraps(fn)
        def new_fn(*args, **kwargs):
            extra_details = None
            try:
                result = fn(*args, **kwargs)
            except AssertionError as e:
                result = False
                extra_details = str(e)
            except Exception as e:
                result = False
            if result:
                return (result, None)
            else:
                if extra_details:
                    return (result, f'{message} ({extra_details})')
                return (result, message)
        return new_fn
    return decorator

class RequestsClient:
    """Requests-based client that mimics FastAPI TestClient interface"""
    # Per-request timeout (seconds). All server ops are in-memory and finish in
    # milliseconds, so this only fires on a genuinely wedged socket — turning a
    # silent hang into a surfaced error instead of blocking the whole test run.
    REQUEST_TIMEOUT = 30

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip('/')
        self.session = requests.Session()
        self._is_persistent = True  # Requests client persists data between calls

    def post(self, path: str, json: Dict = None):
        url = f"{self.base_url}{path}"
        return self.session.post(url, json=json, timeout=self.REQUEST_TIMEOUT)

    def get(self, path: str):
        url = f"{self.base_url}{path}"
        return self.session.get(url, timeout=self.REQUEST_TIMEOUT)

    def patch(self, path: str, json: Dict = None):
        url = f"{self.base_url}{path}"
        return self.session.patch(url, json=json, timeout=self.REQUEST_TIMEOUT)

    def delete(self, path: str):
        url = f"{self.base_url}{path}"
        return self.session.delete(url, timeout=self.REQUEST_TIMEOUT)

def random_id():
    return ''.join(random.choices(string.ascii_lowercase, k=8))

'''

    # Get common test logic from TestSpec.generate_standalone_code()
    common_tests = generate_common_test_logic(ir, standalone_mode=True)

    # Generate additional test methods from change test specs
    additional_tests = ""
    if additional_test_specs:
        additional_tests = "\n    # Additional tests for schema changes\n"
        for test_spec in additional_test_specs:
            # Generate code for the test spec
            test_code = test_spec.generate_code()
            # Indent properly for class method
            indented_code = "\n".join(
                f"    {line}" if line else "" for line in test_code.split("\n")
            )
            additional_tests += indented_code + "\n"

    # Extract just the generate_test_data function
    lines = common_tests.split("\n")
    data_gen_lines = []
    test_function_lines = []
    in_data_gen = False

    for line in lines:
        if line.startswith("def generate_test_data"):
            in_data_gen = True
        elif (line.startswith("@feedback_message")) and in_data_gen:
            in_data_gen = False

        if in_data_gen:
            data_gen_lines.append(line)
        elif line.startswith("@feedback_message"):
            test_function_lines.append(line)
        elif test_function_lines:  # We're in a test function
            test_function_lines.append(line)

    # Convert test functions to methods and wrap in TestSuite class
    test_suite_start = """class TestSuite:
    def __init__(self, base_url: str):
        self.client = RequestsClient(base_url)
        
    def log(self, message: str):
        print(f"[TEST] {message}")
    
"""

    # Convert pytest functions to methods with error handling
    method_lines = []
    current_function = []

    for line in test_function_lines:
        if (line.startswith("@feedback_message")) and current_function:
            # Process previous function
            method_lines.extend(convert_function_to_method(current_function))
            current_function = [line]
        elif line.startswith("@feedback_message"):
            current_function = [line]
        else:
            current_function.append(line)

    # Handle last function
    if current_function:
        method_lines.extend(convert_function_to_method(current_function))

    # Generate main runner
    entity_names = list(ir.entities.keys())
    runner = f'''
    def run_all_tests(self):
        """Run all test suites"""
        print("=" * 60)
        print("RUNNING COMPREHENSIVE API TEST SUITE")
        print("=" * 60)

        total_tests = 0
        passed_tests = 0
        test_results = []  # Track individual test results

        # Test server connectivity
        try:
            first_entity = "{entity_names[0] if entity_names else "test"}"
            if first_entity != 'test':
                test_endpoint = f"/{{first_entity.lower()}}"
                response = self.client.get(test_endpoint)
                if response.status_code not in [200, 404]:
                    print(f"FAIL: Cannot connect to server")
                    return False
        except Exception as e:
            print(f"FAIL: Cannot connect to server: {{e}}")
            return False

        # Run all test methods
        test_methods = [method for method in dir(self) if method.startswith('test_') and callable(getattr(self, method))]
        all_messages = []
        for method_name in test_methods:
            method = getattr(self, method_name)
            result, message = method()
            if message is not None:
                all_messages.append(message)
            total_tests += 1
            if result:
                passed_tests += 1
                test_results.append((method_name, "PASS"))
            else:
                test_results.append((method_name, "FAIL"))

        print("=" * 60)
        print(f"RESULTS: {{passed_tests}}/{{total_tests}} tests passed")
        print("=" * 60)

        # Print detailed results
        print("\\nDetailed Test Results:")
        print("-" * 60)
        for test_name, status in test_results:
            status_symbol = "✓" if status == "PASS" else "✗"
            print(f"  {{status_symbol}} {{status}}: {{test_name}}")
        print("-" * 60)

        print("Feedback messages:")
        print(";\\n".join(all_messages))
        print("Feedback messages end.")

        return passed_tests == total_tests

def main():
    parser = argparse.ArgumentParser(description='Run comprehensive API test suite')
    parser.add_argument('--address', required=True, help='Server address (e.g., localhost:8000)')
    
    args = parser.parse_args()
    
    if not args.address.startswith(('http://', 'https://')):
        base_url = f"http://{{args.address}}"
    else:
        base_url = args.address
    
    test_suite = TestSuite(base_url)
    success = test_suite.run_all_tests()
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()'''

    code = (
        imports
        + "\n".join(data_gen_lines)
        + "\n\n"
        + test_suite_start
        + "\n".join(method_lines)
        + additional_tests
        + runner
    )

    # Inject reference entity creation after every /reset block
    ref_setup, ref_entities = _compute_ref_entity_setup(ir)
    if ref_setup:
        code = _inject_ref_setup_after_resets(code, ref_setup, ref_entities)

    return code


def _compute_ref_entity_setup(ir: IR):
    """Compute which entities are referenced by FK fields and generate setup code.

    Returns (setup_code, referenced_entity_names) where setup_code is inline code
    (at 12-space indentation) that creates reference entities after a /reset call.
    """
    # Find all entities referenced by FK fields in other entities
    referenced = set()
    for entity_def in ir.entities.values():
        for field_def in entity_def.fields.values():
            if isinstance(field_def.type, RefType) and field_def.type.entity in ir.entities:
                referenced.add(field_def.type.entity)

    if not referenced:
        return "", set()

    # Topological sort: create entities with no FK deps first
    deps = {}
    for entity_name in referenced:
        entity_def = ir.entities[entity_name]
        deps[entity_name] = set()
        for field_def in entity_def.fields.values():
            if isinstance(field_def.type, RefType) and field_def.type.entity in referenced:
                deps[entity_name].add(field_def.type.entity)

    sorted_entities = []
    visited = set()

    def visit(name):
        if name in visited:
            return
        visited.add(name)
        for dep in deps.get(name, set()):
            visit(dep)
        sorted_entities.append(name)

    for name in sorted(referenced):
        visit(name)

    # Generate setup code lines (12-space indent for inside try block)
    indent = " " * 12
    lines = [f"{indent}# Create reference entities needed by FK fields"]
    for entity_name in sorted_entities:
        entity_lower = entity_name.lower()
        ref_id = f"ref_{entity_lower}_1"
        lines.append(f"{indent}_ref_data = generate_test_data('{entity_name}')")
        lines.append(f"{indent}_ref_data['id'] = '{ref_id}'")
        lines.append(f"{indent}self.client.post('/{entity_lower}', json=_ref_data)")
    return "\n".join(lines) + "\n", referenced


def _inject_ref_setup_after_resets(code: str, ref_setup: str, ref_entities: set) -> str:
    """Inject reference entity creation code after every /reset block in the generated test code.

    Skips injection inside analytics tests for entities that are in ref_entities,
    because the ref setup would pollute analytics counts/sums.
    """
    import re

    # Build pattern for analytics test methods whose entity is in ref_entities
    skip_methods = set()
    for entity_name in ref_entities:
        entity_lower = entity_name.lower()
        skip_methods.add(f"test_analytics_{entity_lower}_")

    lines = code.split("\n")
    result = []
    current_method = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        # Track current test method
        if "    def test_" in line:
            current_method = line.strip()
        result.append(line)
        # Check if this is a reset block
        if "reset_response = self.client.post" in line and '"/reset"' in line:
            reset_indent = len(line) - len(line.lstrip())
            # Look ahead for the pass line to confirm it's a full reset block
            # Collect reset block lines
            j = i + 1
            while j < len(lines) and ("status_code not in" in lines[j] or "skip this check" in lines[j] or lines[j].strip() == "pass"):
                result.append(lines[j])
                j += 1
            # Should we skip ref setup for this method?
            should_skip = any(current_method and skip_key in current_method for skip_key in skip_methods)
            if not should_skip:
                # Re-indent ref_setup to match the reset line's indentation
                # ref_setup is generated with 12-space indent; adjust if different
                indent_diff = reset_indent - 12
                if indent_diff == 0:
                    result.append(ref_setup.rstrip())
                else:
                    adjusted_lines = []
                    for setup_line in ref_setup.rstrip().split("\n"):
                        if setup_line.strip():
                            if indent_diff > 0:
                                adjusted_lines.append(" " * indent_diff + setup_line)
                            else:
                                adjusted_lines.append(setup_line[-indent_diff:])
                        else:
                            adjusted_lines.append(setup_line)
                    result.append("\n".join(adjusted_lines))
            i = j
            continue
        i += 1
    return "\n".join(result)


def convert_function_to_method(function_lines):
    """Convert a pytest function to a TestSuite method with error handling"""
    if not function_lines:
        return []

    # Extract function signature and docstring
    idx = 0

    while function_lines[idx].startswith("@"):
        idx += 1

    decorator_lines = function_lines[:idx]
    func_line = function_lines[idx]

    method_name = func_line.replace("def ", "    def ").replace("(client)", "(self)")
    decorator_lines = [dec_line.replace("@", "    @") for dec_line in decorator_lines]

    # Find docstring
    docstring = ""
    for line in function_lines[1:]:
        if '"""' in line and "Test " in line:
            docstring = line.strip().replace('"""', "").replace("Test ", "")
            break

    result = decorator_lines + [method_name]
    result.append(f'        """Test: {docstring}"""')
    result.append("        try:")
    result.append(f'            self.log("Testing {docstring}")')

    # Convert function body - skip only the docstring line
    for i, line in enumerate(function_lines[1:], 1):
        stripped = line.strip()

        # Skip the docstring line (it's always the first line after function def)
        if i == 1 and '"""' in stripped:
            continue

        if stripped == "":
            result.append("")
        elif line.startswith("    "):
            # Convert existing indented code (function body) - add extra indentation for try block
            converted_line = "            " + line[4:].replace(
                "client.", "self.client."
            )
            # Handle deletion verification for persistent clients
            if "assert response.status_code == 404" in converted_line:
                result.append(
                    "            # Skip deletion verification for persistent clients"
                )
                result.append("            if not self.client._is_persistent:")
                result.append("    " + converted_line)
            else:
                result.append(converted_line)

    # Add error handling
    result.append("            return True")
    result.append("        except AssertionError:")
    result.append("            # Re-raise to let decorator handle it with feedback message")
    result.append("            raise")
    result.append("        except Exception as e:")
    result.append('            print(f"FAIL: Exception: {e}")')
    result.append("            return False")
    result.append("")

    return result
