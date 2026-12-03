#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path
from typing import Union, Optional

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.builder import build_ir
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_load import load_schema_yaml
from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.test_generator import generate_standalone_tests


def generate_requirements():
    """Generate requirements.txt for the test suite"""
    return """requests>=2.25.0
"""


def generate_readme(schema_name):
    """Generate README for the test suite"""
    return f"""# API Test Suite

This test suite was generated from the schema: {schema_name}

## Usage

1. Start your API server
2. Run the test suite:

```bash
python run_all_tests.py --address localhost:8000
```

## What it tests

- **CRUD Operations**: Create, Read, Update, Delete for all entities
- **Analytics Operations**: All defined operations with result verification
- **Relationships**: Data consistency between related entities
- **Bulk Operations**: Creating and managing multiple entities
- **Error Handling**: Proper HTTP status codes

## Test Data

The test suite creates its own test data and cleans up after itself.
It does not interfere with existing data in your database.

## HTTP Status Codes Supported

- 200 OK - Traditional success response
- 201 Created - For POST operations
- 204 No Content - For DELETE and PATCH operations
- 404 Not Found - For missing resources
"""


def generate_test_suite(
    schema: Union[str, dict, IR],
    output: Union[str, Path],
    schema_name: Optional[str] = None,
    additional_test_specs: Optional[list] = None,
    verbose: bool = True,
) -> Path:
    """Generate standalone test suite for API server.

    Args:
        schema: Can be:
            - Path to YAML config file (str)
            - Dictionary with schema data (dict)
            - IR object (IR)
        output: Output directory for test suite
        schema_name: Optional schema name for README (defaults to 'schema' if not provided)
        additional_test_specs: Optional list of additional test specs to include
        verbose: Whether to print progress messages

    Returns:
        Path: The output directory path
    """
    # Load schema based on input type
    if isinstance(schema, str):
        schema_path = schema
        ir = build_ir(load_schema_yaml(schema))
        if not schema_name:
            schema_name = schema_path
    elif isinstance(schema, dict):
        ir = build_ir(schema)
        if not schema_name:
            schema_name = "schema"
    elif isinstance(schema, IR):
        ir = schema
        if not schema_name:
            schema_name = ir.name if hasattr(ir, "name") and ir.name else "schema"
    else:
        raise TypeError(
            f"schema must be str (path), dict, or IR object, got {type(schema)}"
        )

    # Create output directory
    output_dir = Path(output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate standalone test suite using TestSpecs
    test_code = generate_standalone_tests(ir, additional_test_specs)

    # Write test runner
    with open(output_dir / "run_all_tests.py", "w") as f:
        f.write(test_code)

    # Make executable
    os.chmod(output_dir / "run_all_tests.py", 0o755)

    # Generate requirements.txt
    with open(output_dir / "requirements.txt", "w") as f:
        f.write(generate_requirements())

    # Generate README
    with open(output_dir / "README.md", "w") as f:
        f.write(generate_readme(schema_name))

    if verbose:
        print(f"Test suite generated in {output_dir}")
        print(f"Usage: python {output_dir}/run_all_tests.py --address localhost:8000")

    return output_dir


def main():
    parser = argparse.ArgumentParser(
        description="Generate standalone test suite for API server"
    )
    parser.add_argument("--config", required=True, help="YAML schema file")
    parser.add_argument(
        "--output", required=True, help="Output directory for test suite"
    )

    args = parser.parse_args()

    generate_test_suite(schema=args.config, output=args.output)


if __name__ == "__main__":
    main()
