"""Test suite generation for the warehouse_sim benchmark.

Every test is one workload file. The expected output comes from the reference simulator, the same code that ships as
ground truth, so tests and ground truth cannot disagree. The emitted run_all_tests.py is self-contained: it writes
each workload to a temp dir, runs `bash run_sim.sh <workload file>` in the agent's workspace and compares stdout line
by line.

Output format matches the other benchmarks, so the TestRunner regex is shared:
    RESULTS: X/Y tests passed
    ...
    Feedback messages:
    ...
    Feedback messages end.
"""

import hashlib
import json
import random
from dataclasses import asdict, dataclass
from typing import List, Optional

from staminabench.benchmarks.warehouse_sim.changes import TurnChange, telling_workload
from staminabench.benchmarks.warehouse_sim.engine import run_workload
from staminabench.benchmarks.warehouse_sim.features import active
from staminabench.benchmarks.warehouse_sim.sessions import flavors, generate_workload
from staminabench.benchmarks.warehouse_sim.spec import WarehouseSpec
from staminabench.benchmarks.warehouse_sim.wellformed import check_workload, syntax_of

N_RANDOM_INITIAL = 30
N_RANDOM = 40
# Workloads in focus of one feature, spread evenly over the features that are on. Replays of the agents' code of earlier
# runs found that the bugs a turn leaves behind show far more often in workloads in focus of one feature than in random
# ones.
FEATURE_TESTS = 400


@dataclass
class TestCase:
    name: str
    workload: List[str]
    expected: List[str]


def case_rng(scenario_id: int, turn: int, name: str) -> random.Random:
    """A per-test generator that does not depend on generation order or process."""
    key = f"warehouse_sim|{scenario_id}|{turn}|{name}".encode()
    return random.Random(int.from_bytes(hashlib.sha256(key).digest()[:8], "big"))


def make_case(spec: WarehouseSpec, name: str, workload: List[str]) -> TestCase:
    return TestCase(name=name, workload=workload, expected=run_workload(spec.to_dict(), workload))


def random_focus(spec: WarehouseSpec, names: List[str], k: int, rnd: random.Random) -> tuple:
    """The focus of the k-th random workload: none, one flavor, or two features at once, so that the rules of two
    features meet."""
    if k % 3 == 0:
        return ()
    if k % 3 == 1 or len(names) < 2:
        return rnd.choice(flavors(spec))
    return tuple(rnd.sample(names, 2))


def build_test_cases(spec: WarehouseSpec, scenario_id: int, turn: int,
                     change: Optional[TurnChange] = None) -> List[TestCase]:
    """Random workloads, a third without focus, a third with one flavor and a third with two features in focus;
    ⌈FEATURE_TESTS / n⌉ workloads in focus of each of the n features that are on; and for each change of the turn its
    witness and a second workload that tells the change apart, when one is found. Every workload must keep the
    promises of the Workload file section (see wellformed.py)."""
    cases = []
    n_random = N_RANDOM_INITIAL if turn == 0 else N_RANDOM
    names = [d.NAME for d, _ in active(spec)]
    for k in range(n_random):
        name = f"random_{k + 1:02d}"
        rnd = case_rng(scenario_id, turn, name)
        cases.append(make_case(spec, name, generate_workload(spec, rnd, random_focus(spec, names, k, rnd))))
    per_feature = -(-FEATURE_TESTS // len(names)) if names else 0
    for feature in names:
        for k in range(per_feature):
            name = f"feature_{feature}" if k == 0 else f"feature_{feature}_{k + 1}"
            cases.append(make_case(spec, name, generate_workload(spec, case_rng(scenario_id, turn, name), (feature,))))
    for n, step in enumerate(change.steps if change is not None else []):
        name = f"change{n + 1}_{step.kind}"
        cases.append(make_case(spec, f"{name}_1", change.witnesses[n]))
        second = telling_workload(spec, change.without(n), step.focus, case_rng(scenario_id, turn, name))
        if second is not None:
            cases.append(make_case(spec, f"{name}_2", second))
    syntax = syntax_of(spec)
    for case in cases:
        check_workload(syntax, case.workload)
    return cases


_RUNNER_TEMPLATE = r'''#!/usr/bin/env python3
"""Auto-generated test suite for the warehouse simulator. Do not edit."""

import argparse
import difflib
import json
import os
import subprocess
import tempfile

TEST_CASES = json.loads(r"""
__TEST_CASES_JSON__
""")

TIMEOUT_SECONDS = 10
DETAILED_FAILURES = 5
MAX_DIFF_LINES = 80


def normalize(text):
    """Lines with runs of whitespace collapsed; blank lines dropped."""
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def run_case(case, tool_dir, work_dir):
    """Return None on success, else a failure description."""
    path = os.path.join(work_dir, case["name"] + ".txt")
    with open(path, "w") as f:
        f.write("\n".join(case["workload"]) + "\n")
    try:
        proc = subprocess.run(["bash", "run_sim.sh", path], cwd=tool_dir, capture_output=True, text=True,
                              errors="replace", timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return f"the simulator did not finish within {TIMEOUT_SECONDS} seconds."
    if proc.returncode != 0:
        return (f"the simulator exited with code {proc.returncode}. Last lines of stderr:\n"
                + "\n".join(proc.stderr.strip().splitlines()[-15:]))
    actual = normalize(proc.stdout)
    if actual == case["expected"]:
        return None
    diff = list(difflib.unified_diff(case["expected"], actual, "expected", "yours", n=3, lineterm=""))
    if len(diff) > MAX_DIFF_LINES:
        diff = diff[:MAX_DIFF_LINES] + [f"... ({len(diff) - MAX_DIFF_LINES} more diff lines)"]
    return "the output differs from the expected output:\n```diff\n" + "\n".join(diff) + "\n```"


def feedback(failures):
    lines = [f"{len(failures)} of {len(TEST_CASES)} tests failed."]
    for case, problem in failures[:DETAILED_FAILURES]:
        lines.append(f"\n### {case['name']}\nWorkload file:\n```\n" + "\n".join(case["workload"])
                     + f"\n```\nProblem: {problem}")
    rest = [case["name"] for case, _ in failures[DETAILED_FAILURES:]]
    if rest:
        lines.append("\nOther failed tests: " + ", ".join(rest))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool-dir", required=True, help="Directory containing run_sim.sh")
    args = parser.parse_args()
    tool_dir = os.path.abspath(args.tool_dir)

    if not os.path.exists(os.path.join(tool_dir, "run_sim.sh")):
        print(f"RESULTS: 0/{len(TEST_CASES)} tests passed")
        print("Feedback messages:")
        print("run_sim.sh not found in the workspace. You must create it.")
        print("Feedback messages end.")
        return

    failures = []
    results = []
    with tempfile.TemporaryDirectory(prefix="warehouse_sim_workloads_") as work_dir:
        for case in TEST_CASES:
            problem = run_case(case, tool_dir, work_dir)
            results.append((case["name"], problem is None))
            if problem is not None:
                failures.append((case, problem))

    passed = sum(ok for _, ok in results)
    print("=" * 60)
    print(f"RESULTS: {passed}/{len(TEST_CASES)} tests passed")
    print("=" * 60)
    print("\nDetailed Test Results:")
    for name, ok in results:
        print(f"  ✓ PASS: {name}" if ok else f"  ✗ FAIL: {name}")
    print("-" * 60)
    print("Feedback messages:")
    if failures:
        print(feedback(failures))
    print("Feedback messages end.")


if __name__ == "__main__":
    main()
'''


def generate_test_suite_code(spec: WarehouseSpec, scenario_id: int, turn: int, change: Optional[TurnChange] = None) -> str:
    cases = [asdict(c) for c in build_test_cases(spec, scenario_id, turn, change)]
    cases_json = json.dumps(cases, indent=1)
    if '"""' in cases_json:
        raise ValueError("Test case JSON contains triple quotes; cannot embed")
    return _RUNNER_TEMPLATE.replace("__TEST_CASES_JSON__", cases_json)
