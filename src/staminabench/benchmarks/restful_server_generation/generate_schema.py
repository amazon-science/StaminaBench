#!/usr/bin/env python3
import argparse
import yaml
import numpy as np
from typing import Optional, Union
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.generator import generate_schema_ir
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_export import ir_to_yaml_dict
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR


def generate_schema(
    num_entities: int = 3,
    num_operations: int = 3,
    num_links: int = 2,
    name: Optional[str] = None,
    output: Optional[str] = None,
    rng: Optional[Union[int, np.random.Generator]] = None,
) -> IR:
    """Generate a random API schema.

    Args:
        num_entities: Number of entities to generate
        num_operations: Number of operations to generate
        num_links: Number of relationships to generate
        name: Schema name (auto-generated if not provided)
        output: Output file path (optional, won't write if not provided)
        rng: Random number generator (numpy Generator) or seed (int) for reproducibility

    Returns:
        IR: The generated schema as an IR object
    """
    # Generate schema as IR
    ir = generate_schema_ir(
        num_entities=num_entities,
        num_operations=num_operations,
        num_links=num_links,
        name=name,
        rng=rng,
    )

    # Write to file if output path is provided
    if output:
        from pathlib import Path

        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        schema_dict = ir_to_yaml_dict(ir)
        with open(output_path, "w") as f:
            yaml.dump(schema_dict, f, default_flow_style=False, sort_keys=False)
        print(
            f"Generated schema with {len(ir.entities)} entities and {len(ir.analytics)} analytics endpoints"
        )
        print(f"Saved to {output}")

    return ir


def main():
    parser = argparse.ArgumentParser(description="Generate random API schema")
    parser.add_argument(
        "--num_entities", type=int, default=3, help="Number of entities to generate"
    )
    parser.add_argument(
        "--num_operations", type=int, default=3, help="Number of operations to generate"
    )
    parser.add_argument(
        "--num_links", type=int, default=2, help="Number of relationships to generate"
    )
    parser.add_argument("--output", default="generated_schema.yaml", help="Output file")
    parser.add_argument("--name", help="Schema name (auto-generated if not provided)")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")

    args = parser.parse_args()

    generate_schema(
        num_entities=args.num_entities,
        num_operations=args.num_operations,
        num_links=args.num_links,
        name=args.name,
        output=args.output,
        rng=args.seed,  # Pass seed as rng (will be converted to Generator)
    )


if __name__ == "__main__":
    main()
