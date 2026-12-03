#!/usr/bin/env python3
"""Pre-generate scenario static data for iterative benchmarks.

Usage:
    python generate_scenarios.py --values \
        benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
        output_dir=./pre_generated/experiment_1 \
        restful_server_gen_iterative.n_scenarios=10 \
        restful_server_gen_iterative.n_turns=3 \
        restful_server_gen_iterative.base_seed=42

This produces a directory of ScenarioStaticData that can be loaded by run_eval.py:
    python run_eval.py --values \
        scenarios_dir=./pre_generated/experiment_1 \
        ...
"""

import logging
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

import numpy as np
from omegaconf import MISSING

from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
    SECS_PER_TEST_BUDGET,
    count_suite_tests,
)
from staminabench.configs import ConfigBase
from staminabench.framework.scenario import BenchmarkGenerator

logger = logging.getLogger(__name__)


class BenchmarkType(Enum):
    RESTFUL_SERVER_GEN_ITERATIVE = "restful_server_gen_iterative"


@dataclass
class GenerateConfig(ConfigBase):
    benchmark: BenchmarkType = MISSING
    output_dir: str = MISSING
    validate_only: bool = False  # Skip generation, only run GT validation
    base_port: int = 19000  # Base port for GT validation servers

    # Import the config type
    from staminabench.benchmarks.restful_server_generation.iterative_benchmark import (
        IterativeRESTfulServerBenchmarkConfig,
    )
    restful_server_gen_iterative: IterativeRESTfulServerBenchmarkConfig = field(
        default_factory=IterativeRESTfulServerBenchmarkConfig,
    )


def build_generator(benchmark_type: BenchmarkType, config: GenerateConfig, topic: Optional[str] = None) -> BenchmarkGenerator:
    """Build a BenchmarkGenerator from the appropriate domain implementations."""
    match benchmark_type:
        case BenchmarkType.RESTFUL_SERVER_GEN_ITERATIVE:
            from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
                RESTSpecDescriber,
                RESTSpecSaver,
                RESTChangeApplier,
                RESTChangeDescriber,
                RESTTestGenerator,
                RESTGroundTruthGenerator,
                RESTContinuityValidator,
            )
            from staminabench.benchmarks.restful_server_generation.iterative_benchmark import (
                _build_samplers,
            )
            bench_config = config.restful_server_gen_iterative
            spec_sampler, change_sampler = _build_samplers(bench_config, topic=topic)
            return BenchmarkGenerator(
                spec_sampler=spec_sampler,
                spec_describer=RESTSpecDescriber(),
                change_sampler=change_sampler,
                change_applier=RESTChangeApplier(),
                change_describer=RESTChangeDescriber(),
                test_generator=RESTTestGenerator(),
                ground_truth_generator=RESTGroundTruthGenerator(),
                spec_saver=RESTSpecSaver(),
                continuity_validator=RESTContinuityValidator(),
            )
        case _:
            raise ValueError(f"Unknown benchmark type: {benchmark_type}")


def _wait_for_server(port: int, timeout: float = 30) -> bool:
    """Wait until the GT server actually serves the app on the given port.
    """
    import http.client

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                conn.request("POST", "/reset", body="{}",
                             headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                resp.read()
                if resp.status in (200, 204):
                    return True
                # Any reply means the app is mounted. GET / is a second check.
                conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    conn2.request("GET", "/")
                    r2 = conn2.getresponse()
                    r2.read()
                    if r2.status < 500:
                        return True
                finally:
                    conn2.close()
            finally:
                conn.close()
        except (ConnectionRefusedError, OSError, http.client.HTTPException):
            pass
        time.sleep(0.2)
    return False


def _run_gt_turn_once(gt_dir: Path, test_dir: Path, port: int):
    """Start the GT server for one turn, run its tests once, return (passed, total, failed, output).

    An infra problem, such as a server that never gets ready or a timeout, gives
    (None, None, None, reason).
    """
    test_count = count_suite_tests(test_dir / "run_all_tests.py")
    test_timeout = max(600, int(test_count * SECS_PER_TEST_BUDGET))
    server_process = subprocess.Popen(
        [sys.executable, "serve.py", "--port", str(port)],
        cwd=gt_dir,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        if server_process.poll() is not None:
            return (None, None, None, f"GT server exited immediately (exit {server_process.returncode})")
        if not _wait_for_server(port, timeout=30):
            return (None, None, None, "GT server not ready after 30s")
        try:
            test_result = subprocess.run(
                [sys.executable, "run_all_tests.py", "--address", f"localhost:{port}"],
                cwd=test_dir, capture_output=True, text=True, timeout=test_timeout,
            )
        except subprocess.TimeoutExpired:
            # A timeout says nothing about GT correctness. The caller retries it like any
            # infra problem.
            return (
                None, None, None,
                f"suite of {test_count} tests timed out after {test_timeout}s",
            )
        output = test_result.stdout + "\n" + test_result.stderr
        match = re.search(r"RESULTS:\s*(\d+)/(\d+)\s*tests passed", output)
        if not match:
            return (None, None, None, f"could not parse test results.\nOutput: {output[:2000]}")
        passed, total = int(match.group(1)), int(match.group(2))
        failed = re.findall(r"✗ FAIL: (\S+)", output)
        return (passed, total, failed, output)
    finally:
        if server_process.poll() is None:
            server_process.terminate()
            try:
                server_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_process.kill()
                server_process.wait()


def validate_ground_truth(scenario_id: int, scenario_dir: Path, n_turns: int, base_port: int = 19000):
    """Validate that the ground-truth server passes all tests for every turn.

    Each turn gets a few attempts with a fresh server. RuntimeError is raised only if
    every attempt fails.
    """
    port = base_port + scenario_id
    max_turn_val_attempts = 3

    for turn in range(n_turns + 1):
        gt_dir = scenario_dir / "ground_truth" / f"turn_{turn}"
        test_dir = scenario_dir / "test_suites" / f"turn_{turn}"

        if not (gt_dir / "serve.py").exists():
            raise RuntimeError(
                f"Scenario {scenario_id} turn {turn}: GT serve.py missing at {gt_dir}"
            )
        if not (test_dir / "run_all_tests.py").exists():
            raise RuntimeError(
                f"Scenario {scenario_id} turn {turn}: run_all_tests.py missing at {test_dir}"
            )

        last_err = None
        for val_attempt in range(max_turn_val_attempts):
            passed, total, failed, info = _run_gt_turn_once(gt_dir, test_dir, port)
            if passed is None:
                last_err = f"{info}"
            elif passed == total:
                logger.info(f"Scenario {scenario_id} turn {turn}: GT passed {passed}/{total} tests")
                last_err = None
                break
            else:
                last_err = (
                    f"GT failed {total - passed}/{total} tests. Failed: {failed[:10]}\n"
                    f"Output: {info[:3000]}"
                )
            if val_attempt < max_turn_val_attempts - 1:
                logger.warning(
                    f"Scenario {scenario_id} turn {turn}: GT validation attempt "
                    f"{val_attempt + 1}/{max_turn_val_attempts} not clean; retrying "
                    f"(prev: {str(last_err)[:120]})"
                )
                time.sleep(2)
        if last_err is not None:
            raise RuntimeError(f"Scenario {scenario_id} turn {turn}: {last_err}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    config = GenerateConfig.parse_from_command_line()
    bench_config = config.restful_server_gen_iterative

    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    n_scenarios = bench_config.n_scenarios
    n_turns = bench_config.n_turns
    num_changes_per_turn = bench_config.num_changes_per_turn
    base_seed = bench_config.base_seed

    # Pre-sample unique topics for each scenario (without replacement)
    topic_rng = np.random.default_rng(base_seed if base_seed is not None else 0)
    from staminabench.benchmarks.restful_server_generation.llm_samplers import _load_domain_topics
    all_topics = _load_domain_topics()
    topic_indices = topic_rng.choice(len(all_topics), size=min(n_scenarios, len(all_topics)), replace=False)
    topics = [all_topics[i] for i in topic_indices]
    # If more scenarios than topics, cycle through
    if n_scenarios > len(all_topics):
        topics = topics * (n_scenarios // len(all_topics) + 1)
    topics = topics[:n_scenarios]

    logger.info(
        f"Generating {n_scenarios} scenarios with {n_turns} turns each, "
        f"base_seed={base_seed}, output_dir={output_dir}"
    )

    # Full-scenario retries are a last resort. Per-turn retry in
    # BenchmarkGenerator.generate() handles most transient failures
    # (LLM validation errors, etc.) without discarding prior turns.
    max_scenario_retries = 3

    validate_only = config.validate_only

    def generate_one(scenario_id: int):
        scenario_dir = output_dir / f"scenario_{scenario_id}"

        # Check if scenario is already fully generated (skip expensive re-generation)
        expected_turns = n_turns + 1  # turn_0 through turn_{n_turns}
        already_complete = (
            scenario_dir.exists()
            and len(list((scenario_dir / "test_suites").glob("turn_*"))) == expected_turns
            and len(list((scenario_dir / "ground_truth").glob("turn_*"))) == expected_turns
        ) if scenario_dir.exists() else False

        if validate_only:
            if not scenario_dir.exists():
                raise RuntimeError(f"Scenario {scenario_id}: directory missing for validate-only mode")
            logger.info(f"Scenario {scenario_id}: validate-only mode, skipping generation")
        elif already_complete:
            logger.info(f"Scenario {scenario_id}: already complete ({expected_turns} turns), skipping generation")
        else:
            import shutil
            for attempt in range(max_scenario_retries):
                gen = build_generator(config.benchmark, config, topic=topics[scenario_id])
                if scenario_dir.exists():
                    shutil.rmtree(scenario_dir)
                scenario_dir.mkdir(parents=True, exist_ok=True)

                if base_seed is not None:
                    rng = np.random.default_rng(base_seed + scenario_id + attempt * 1000)
                else:
                    rng = None

                try:
                    static_data = gen.generate(
                        scenario_id=scenario_id,
                        scenario_dir=scenario_dir,
                        n_turns=n_turns,
                        num_changes_per_turn=num_changes_per_turn,
                        rng=rng,
                    )
                    break  # generation succeeded, proceed to GT validation
                except Exception as e:
                    logger.error(
                        f"Scenario {scenario_id} attempt {attempt + 1}/{max_scenario_retries} "
                        f"failed (after per-turn retries exhausted): {e}"
                    )
                    if attempt == max_scenario_retries - 1:
                        raise

        # Validate GT passes all tests — outside retry loop because
        # GT failure means a bug in test/GT generator, not a transient error
        validate_ground_truth(scenario_id, scenario_dir, n_turns, base_port=config.base_port)

        logger.info(f"Scenario {scenario_id}: done (GT validated {n_turns + 1} turns)")
        return scenario_id

    max_workers = min(n_scenarios, 8)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(generate_one, sid): sid
            for sid in range(n_scenarios)
        }
        for future in as_completed(futures):
            sid = futures[future]
            future.result()  # propagate exceptions

    # Save generation config for reference
    config.save(str(output_dir / "generation_config.yaml"))
    logger.info(f"All {n_scenarios} scenarios generated in {output_dir}")


if __name__ == "__main__":
    main()
