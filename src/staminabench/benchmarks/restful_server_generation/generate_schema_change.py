#!/usr/bin/env python3
"""Generate schema changes and tests"""

import argparse
import yaml
import numpy as np
from typing import Optional, Union, List
from dataclasses import dataclass

from pathlib import Path
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.builder import build_ir
from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import IR
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.generator import ChangeGenerator
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.applier import ChangeApplier
from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import ChangeSpec
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_export import ir_to_yaml_dict
from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_load import load_schema_yaml
from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.test_generator import generate_standalone_tests


@dataclass
class ChangeResult:
    """Result of applying schema changes"""
    original_ir: IR
    modified_ir: IR
    changes: List[ChangeSpec]
    test_specs: List
    change_descriptions: List[str]


def generate_schema_changes(
    schema: Union[str, dict, IR],
    n_changes: int = 3,
    rng: Optional[Union[int, np.random.Generator]] = None,
    output_schema: Optional[Union[str, Path]] = None,
    output_tests_path: Optional[Union[str, Path]] = None,
    change_description_path: Optional[Union[str, Path]] = None,
    verbose: bool = True,
) -> ChangeResult:
    """Generate schema changes and tests.

    Args:
        schema: Can be:
            - Path to YAML config file (str)
            - Dictionary with schema data (dict)
            - IR object (IR)
        n_changes: Number of changes to apply
        rng: Random number generator (numpy Generator) or seed (int) for reproducibility
        output_schema: Optional path to save modified schema
        output_tests_path: Optional path to save test files
        change_description_path: Optional path to save change descriptions
        verbose: Whether to print progress messages

    Returns:
        ChangeResult: Object containing original IR, modified IR, changes, and test specs
    """
    # Load schema based on input type
    if isinstance(schema, str):
        ir = build_ir(load_schema_yaml(schema))
    elif isinstance(schema, dict):
        ir = build_ir(schema)
    elif isinstance(schema, IR):
        ir = schema
    else:
        raise TypeError(
            f"schema must be str (path), dict, or IR object, got {type(schema)}"
        )

    if verbose:
        print(
            f"Loaded schema with {len(ir.entities)} entities, {len(ir.analytics)} analytics endpoints"
        )

    # Generate changes
    generator = ChangeGenerator(rng=rng)
    changes = generator.sample_changes(ir, n_changes)

    # Collect natural language descriptions against intermediate IRs so that each
    # change's description reflects the IR state it was generated against.
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
    change_descriptions = []
    evolving_ir = ir
    dep_builder = DepBuilder()
    for change in changes:
        desc = change.natural_language_desc(ir=evolving_ir)
        change_descriptions.append(desc)
        graph = dep_builder.build(evolving_ir)
        evolving_ir = change.apply(evolving_ir, graph).new_ir

    if verbose:
        print(f"\nGenerated {len(changes)} changes:")
        for i, change in enumerate(changes, 1):
            print(f"  {i}. {change}")

    # Extract seed value for applier (needs int, not Generator)
    # If rng is an int, use it; if Generator or None, use a default
    seed = rng if isinstance(rng, int) else 42

    # Apply changes sequentially
    applier = ChangeApplier()
    current_ir = ir
    all_plans = []

    for i, change in enumerate(changes, 1):
        if verbose:
            print(f"\nApplying change {i}: {change}")

        # Plan the change
        plan = applier.plan(current_ir, change, seed)
        if verbose:
            print(
                f"  Plan: {len(plan.affected_entities)} entities, {len(plan.affected_fields)} fields, {len(plan.affected_ops)} ops affected"
            )

        # Apply the change
        result = applier.apply(current_ir, plan)
        current_ir = result.new_ir

        all_plans.append(plan)

        if verbose:
            print(
                f"  Applied: Schema now has {len(current_ir.entities)} entities, {len(current_ir.analytics)} analytics endpoints"
            )

    # Generate tests from final state and affected artifacts
    from staminabench.benchmarks.restful_server_generation.schema_gen.changes.applier import (
        generate_tests_from_affected_artifacts,
    )

    all_test_specs = generate_tests_from_affected_artifacts(current_ir, all_plans)

    if verbose:
        print(f"\nGenerated {len(all_test_specs)} test specs based on final state")

    # Save output schema if path provided
    if output_schema:
        output_schema_dict = ir_to_yaml_dict(current_ir)
        with open(output_schema, "w") as f:
            yaml.dump(output_schema_dict, f, default_flow_style=False, sort_keys=False)
        if verbose:
            print(f"\nSaved modified schema to {output_schema}")

    # Generate tests if output path provided
    if output_tests_path:
        output_tests_path = Path(output_tests_path)
        output_tests_path.mkdir(parents=True, exist_ok=True)

        # Generate standalone test suite for the modified schema
        standalone_suite_path = output_tests_path / "standalone_suite"
        standalone_suite_path.mkdir(exist_ok=True)

        # Pass the change test specs to generate_standalone_tests
        standalone_test_code = generate_standalone_tests(current_ir, all_test_specs)
        (standalone_suite_path / "run_all_tests.py").write_text(standalone_test_code)

        # Make executable
        import os
        os.chmod(standalone_suite_path / "run_all_tests.py", 0o755)

        if verbose:
            print(f"Generated standalone test suite in {standalone_suite_path}/")

        # Generate summary
        summary = {
            "changes_applied": len(changes),
            "original_entities": len(ir.entities),
            "final_entities": len(current_ir.entities),
            "original_analytics": len(ir.analytics),
            "final_analytics": len(current_ir.analytics),
            "test_specs_generated": len(all_test_specs),
            "changes": [str(change) for change in changes],
            "plans": [
                {
                    "change": str(plan.spec),
                    "affected_entities": list(plan.affected_entities),
                    "affected_fields": list(plan.affected_fields),
                    "affected_ops": list(plan.affected_ops),
                    "notes": list(plan.meta.notes),
                }
                for plan in all_plans
            ],
        }

        with open(output_tests_path / "change_summary.yaml", "w") as f:
            yaml.dump(summary, f, default_flow_style=False)

        if verbose:
            print(f"\nSummary saved to {output_tests_path}/change_summary.yaml")

    # Generate and output natural language description
    nl_description = "# Schema Changes\n\n"
    nl_description += f"Applied {len(change_descriptions)} change(s) to the schema:\n\n"
    for i, desc in enumerate(change_descriptions, 1):
        nl_description += f"{i}. {desc}\n"

    # Print to stdout if verbose
    if verbose:
        print("\n" + "=" * 60)
        print("NATURAL LANGUAGE DESCRIPTION OF CHANGES")
        print("=" * 60)
        print(nl_description)

    # Save to file if path is provided
    if change_description_path:
        with open(change_description_path, "w") as f:
            f.write(nl_description)
        if verbose:
            print(f"Change description saved to {change_description_path}")

    if verbose:
        print(f"\n✅ Successfully applied {len(changes)} changes and generated tests!")

    return ChangeResult(
        original_ir=ir,
        modified_ir=current_ir,
        changes=changes,
        test_specs=all_test_specs,
        change_descriptions=change_descriptions,
    )


def main():
    parser = argparse.ArgumentParser(description="Generate schema changes and tests")
    parser.add_argument("--input", required=True, help="Input schema YAML file")
    parser.add_argument("--output", required=True, help="Output schema YAML file")
    parser.add_argument(
        "--output_tests_path", required=True, help="Output tests directory"
    )
    parser.add_argument(
        "--n_changes", type=int, default=3, help="Number of changes to apply"
    )
    parser.add_argument("--seed", type=int, default=None, help="Random seed")
    parser.add_argument(
        "--change_description_path",
        type=str,
        default=None,
        help="Optional path to save natural language description of changes",
    )

    args = parser.parse_args()

    generate_schema_changes(
        schema=args.input,
        n_changes=args.n_changes,
        rng=args.seed,  # Pass seed as rng (will be converted to Generator)
        output_schema=args.output,
        output_tests_path=args.output_tests_path,
        change_description_path=args.change_description_path,
    )


if __name__ == "__main__":
    main()
