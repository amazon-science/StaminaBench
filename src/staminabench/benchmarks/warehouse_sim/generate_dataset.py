#!/usr/bin/env python3
"""Pre-generate a warehouse_sim scenario dataset and validate its ground truth.

For each scenario, BenchmarkGenerator writes every turn's spec, change
description, test suite and ground truth. Then every turn's suite runs against
that turn's ground truth and must pass 100%. A failure means the benchmark
disagrees with itself. The validation summary is written to validation.txt in
the output dir.

Usage:
    python -m staminabench.benchmarks.warehouse_sim.generate_dataset \
        --output-dir /path/to/dataset \
        --n-scenarios 10 --n-turns 100 --num-changes-per-turn 10 --jobs 10
"""

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from staminabench.benchmarks.warehouse_sim.benchmark import build_generator

_RESULTS_RE = re.compile(r"RESULTS:\s*(\d+)/(\d+)\s*tests passed")


def validate_turn(scenario_dir: Path, turn: int) -> str:
    """Run one turn's suite against its ground truth; return a summary line."""
    suite = scenario_dir / "test_suites" / f"turn_{turn}" / "run_all_tests.py"
    gt_dir = scenario_dir / "ground_truth" / f"turn_{turn}"
    # No bytecode files, so that the dataset holds only the files the generator writes.
    proc = subprocess.run([sys.executable, str(suite), "--tool-dir", str(gt_dir)], capture_output=True, text=True,
                          timeout=600, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    match = _RESULTS_RE.search(proc.stdout)
    if not match:
        raise RuntimeError(f"{scenario_dir.name} turn {turn}: no results\n{proc.stdout[:2000]}\n{proc.stderr[:2000]}")
    passed, total = int(match.group(1)), int(match.group(2))
    if passed != total:
        raise RuntimeError(f"{scenario_dir.name} turn {turn}: ground truth passed {passed}/{total}\n"
                           + proc.stdout[-4000:])
    return f"{scenario_dir.name} turn {turn}: {passed}/{total}"


def generate_and_validate(job) -> str:
    output_dir, sid, n_turns, num_changes, base_seed, validate_only = job
    scenario_dir = output_dir / f"scenario_{sid}"
    if not validate_only:
        if scenario_dir.exists():
            shutil.rmtree(scenario_dir)
        scenario_dir.mkdir(parents=True)
        build_generator().generate(scenario_id=sid, scenario_dir=scenario_dir, n_turns=n_turns,
                                   num_changes_per_turn=num_changes, rng=np.random.default_rng(base_seed + sid))
    lines = [validate_turn(scenario_dir, turn) for turn in range(n_turns + 1)]
    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--n-scenarios", type=int, default=10)
    parser.add_argument("--n-turns", type=int, default=100)
    parser.add_argument("--num-changes-per-turn", type=int, default=3)
    parser.add_argument("--base-seed", type=int, default=0)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()

    output_dir = Path(args.output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(output_dir, sid, args.n_turns, args.num_changes_per_turn, args.base_seed, args.validate_only)
            for sid in range(args.n_scenarios)]
    with Pool(args.jobs) as pool:
        summaries = pool.map(generate_and_validate, jobs)

    (output_dir / "validation.txt").write_text("\n".join(summaries) + "\n")
    print(f"All {args.n_scenarios} scenarios x {args.n_turns + 1} turns generated; "
          f"ground truth passes every suite. Summary in {output_dir / 'validation.txt'}")


if __name__ == "__main__":
    main()
