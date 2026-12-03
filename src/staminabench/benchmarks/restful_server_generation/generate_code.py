#!/usr/bin/env python3
import argparse
from pathlib import Path
from typing import Union

from staminabench.benchmarks.restful_server_generation.schema_gen.ir.builder import build_ir
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_load import load_schema_yaml
from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.generators import (
    generate_models,
    generate_repository,
    generate_app,
    generate_tests,
    generate_serve_script,
    generate_example_script,
)


def generate_code(
    schema: Union[str, dict, IR],
    output: Union[str, Path],
    verbose: bool = True,
    rng=None,
) -> Path:
    """Generate REST API code from a schema.

    Args:
        schema: Can be:
            - Path to YAML config file (str)
            - Dictionary with schema data (dict)
            - IR object (IR)
        output: Output directory path
        verbose: Whether to print progress messages
        rng: Random number generator (numpy Generator) or seed (int) for test fixture generation

    Returns:
        Path: The output directory path
    """
    # Load schema based on input type
    if isinstance(schema, str):
        # Load from file
        ir = build_ir(load_schema_yaml(schema))
    elif isinstance(schema, dict):
        # Build from dictionary
        ir = build_ir(schema)
    elif isinstance(schema, IR):
        # Use IR directly
        ir = schema
    else:
        raise TypeError(
            f"schema must be str (path), dict, or IR object, got {type(schema)}"
        )

    # Create output directory structure
    output_dir = Path(output)
    output_dir.mkdir(exist_ok=True)

    app_dir = output_dir / "app"
    app_dir.mkdir(exist_ok=True)

    tests_dir = output_dir / "tests"
    tests_dir.mkdir(exist_ok=True)

    # Generate files
    (app_dir / "__init__.py").write_text("")
    (app_dir / "models.py").write_text(generate_models(ir))
    (app_dir / "repository.py").write_text(generate_repository(ir))
    (app_dir / "main.py").write_text(generate_app(ir))

    (tests_dir / "__init__.py").write_text("")
    (tests_dir / "test_endpoints.py").write_text(generate_tests(ir, rng=rng))

    (output_dir / "serve.py").write_text(generate_serve_script(ir))
    (output_dir / "serve_and_run_example_requests.py").write_text(
        generate_example_script(ir)
    )

    # Generate requirements
    requirements = """fastapi==0.104.1
uvicorn==0.24.0
pydantic==2.5.0
pytest==7.4.3
pytest-asyncio==0.21.1
httpx==0.25.2
requests==2.31.0
"""
    (output_dir / "requirements.txt").write_text(requirements)

    if verbose:
        print(f"Generated code in {output_dir}")

    return output_dir


def main():
    parser = argparse.ArgumentParser(
        description="Generate REST API code from YAML schema"
    )
    parser.add_argument("--config", required=True, help="Path to YAML config file")
    parser.add_argument("--output", required=True, help="Output directory")

    args = parser.parse_args()

    generate_code(schema=args.config, output=args.output)


if __name__ == "__main__":
    main()
