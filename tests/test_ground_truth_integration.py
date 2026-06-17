#!/usr/bin/env python3
"""Integration tests: generate scenarios, start ground truth server, run tests against it.

Tests both on-the-fly generation and pre-generated (ScenarioStaticData) modes.
"""

import subprocess
import sys
import tempfile
import time
import signal
import socket
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
    RESTSpecSampler,
    RESTSpecSaver,
    RESTSpecDescriber,
    RESTChangeSampler,
    RESTChangeApplier,
    RESTChangeDescriber,
    RESTTestGenerator,
    RESTGroundTruthGenerator,
    RESTBenchmarkConfig,
)
from staminabench.framework.scenario import BenchmarkGenerator, ScenarioStaticData


def _find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def _build_generator(config):
    return BenchmarkGenerator(
        spec_sampler=RESTSpecSampler(config),
        spec_saver=RESTSpecSaver(),
        spec_describer=RESTSpecDescriber(),
        change_sampler=RESTChangeSampler(),
        change_applier=RESTChangeApplier(),
        change_describer=RESTChangeDescriber(),
        test_generator=RESTTestGenerator(),
        ground_truth_generator=RESTGroundTruthGenerator(),
    )


def _run_ground_truth_and_tests(ground_truth_dir: Path, test_suite_dir: Path):
    """Start ground truth server, run tests, return (passed, total)."""
    port = _find_free_port()

    # Install ground truth requirements
    req_file = ground_truth_dir / "requirements.txt"
    if req_file.exists():
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-q", "-r", str(req_file)],
            capture_output=True,
            timeout=60,
        )

    # Start ground truth server
    server_proc = subprocess.Popen(
        [sys.executable, "serve.py", "--port", str(port)],
        cwd=ground_truth_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        # Wait for server to start
        time.sleep(3)
        assert server_proc.poll() is None, (
            f"Ground truth server died: {server_proc.stdout.read().decode()[:500]}"
        )

        # Run tests
        test_result = subprocess.run(
            [sys.executable, "run_all_tests.py", "--address", f"localhost:{port}"],
            cwd=test_suite_dir,
            capture_output=True,
            text=True,
            timeout=120,
        )

        output = test_result.stdout + "\n" + test_result.stderr
        import re
        match = re.search(r"RESULTS:\s*(\d+)/(\d+)\s*tests passed", output)
        assert match, f"Could not parse test results from:\n{output[:1000]}"

        passed = int(match.group(1))
        total = int(match.group(2))
        return passed, total, output

    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_proc.kill()
            server_proc.wait()


class TestOnTheFlyGeneration:
    """Test on-the-fly mode: generate + test ground truth in one go."""

    def test_initial_turn_passes(self):
        """Ground truth for turn 0 should pass all tests."""
        config = RESTBenchmarkConfig(
            n_scenarios=1, n_turns=0, base_seed=42,
            num_entities_initial=2, num_operations_initial=2, num_links_initial=1,
        )
        rng = np.random.default_rng(42)
        generator = _build_generator(config)

        with tempfile.TemporaryDirectory() as tmpdir:
            scenario_dir = Path(tmpdir) / "scenario_0"
            scenario_dir.mkdir()

            static_data = generator.generate(
                scenario_id=0, scenario_dir=scenario_dir,
                n_turns=0, num_changes_per_turn=0, rng=rng,
            )

            passed, total, output = _run_ground_truth_and_tests(
                static_data.ground_truth_dir(0),
                static_data.test_suite_dir(0),
            )
            assert passed == total, (
                f"Ground truth failed: {passed}/{total}\n{output[:2000]}"
            )

    def test_with_changes(self):
        """Ground truth for each turn should pass that turn's tests."""
        config = RESTBenchmarkConfig(
            n_scenarios=1, n_turns=2, base_seed=42,
            num_entities_initial=2, num_operations_initial=1, num_links_initial=0,
        )
        rng = np.random.default_rng(42)
        generator = _build_generator(config)

        with tempfile.TemporaryDirectory() as tmpdir:
            scenario_dir = Path(tmpdir) / "scenario_0"
            scenario_dir.mkdir()

            static_data = generator.generate(
                scenario_id=0, scenario_dir=scenario_dir,
                n_turns=2, num_changes_per_turn=2, rng=rng,
            )

            for turn in range(static_data.n_turns + 1):
                passed, total, output = _run_ground_truth_and_tests(
                    static_data.ground_truth_dir(turn),
                    static_data.test_suite_dir(turn),
                )
                assert passed == total, (
                    f"Turn {turn} ground truth failed: {passed}/{total}\n{output[:2000]}"
                )


class TestPreGeneratedMode:
    """Test pre-generated mode: generate to disk, load, test ground truth."""

    def test_load_and_run(self):
        """Generate scenarios, save to disk, load, and verify ground truth passes."""
        config = RESTBenchmarkConfig(
            n_scenarios=1, n_turns=1, base_seed=42,
            num_entities_initial=2, num_operations_initial=1, num_links_initial=0,
        )
        rng = np.random.default_rng(42)
        generator = _build_generator(config)

        with tempfile.TemporaryDirectory() as gen_dir, \
             tempfile.TemporaryDirectory() as run_dir:

            gen_path = Path(gen_dir) / "scenario_0"
            gen_path.mkdir()

            # Phase 1: generate and save
            static_data = generator.generate(
                scenario_id=0, scenario_dir=gen_path,
                n_turns=1, num_changes_per_turn=2, rng=rng,
            )

            # Phase 2: load from disk
            loaded = ScenarioStaticData.load(gen_path)
            assert loaded.n_turns == 1

            # Verify descriptions match
            assert loaded.spec_description(0) == static_data.spec_description(0)
            assert loaded.change_description(1) == static_data.change_description(1)

            # Verify ground truth passes for each turn
            for turn in range(loaded.n_turns + 1):
                passed, total, output = _run_ground_truth_and_tests(
                    loaded.ground_truth_dir(turn),
                    loaded.test_suite_dir(turn),
                )
                assert passed == total, (
                    f"Turn {turn} (pre-generated) failed: {passed}/{total}\n{output[:2000]}"
                )

    def test_determinism(self):
        """Same seed should produce identical scenarios."""
        config = RESTBenchmarkConfig(
            n_scenarios=1, n_turns=1, base_seed=42,
            num_entities_initial=2, num_operations_initial=1, num_links_initial=0,
        )

        with tempfile.TemporaryDirectory() as dir1, \
             tempfile.TemporaryDirectory() as dir2:

            gen = _build_generator(config)

            path1 = Path(dir1) / "scenario_0"
            path2 = Path(dir2) / "scenario_0"
            path1.mkdir()
            path2.mkdir()

            gen.generate(0, path1, n_turns=1, num_changes_per_turn=2,
                         rng=np.random.default_rng(42))
            gen.generate(0, path2, n_turns=1, num_changes_per_turn=2,
                         rng=np.random.default_rng(42))

            sd1 = ScenarioStaticData.load(path1)
            sd2 = ScenarioStaticData.load(path2)

            assert sd1.spec_description(0) == sd2.spec_description(0)
            assert sd1.change_description(1) == sd2.change_description(1)
            assert sd1.spec_description(1) == sd2.spec_description(1)


class TestGenerateScenariosScript:
    """Test the generate_scenarios.py CLI."""

    def test_cli_generates_scenarios(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = subprocess.run(
                [
                    sys.executable, "-m", "staminabench.generate_scenarios",
                    "--values",
                    "benchmark=RESTFUL_SERVER_GEN_ITERATIVE",
                    f"output_dir={tmpdir}/output",
                    "restful_server_gen_iterative.n_scenarios=1",
                    "restful_server_gen_iterative.n_turns=1",
                    "restful_server_gen_iterative.num_changes_per_turn=2",
                    "restful_server_gen_iterative.base_seed=42",
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            assert result.returncode == 0, f"CLI failed:\n{result.stderr}"

            output_path = Path(tmpdir) / "output"
            assert (output_path / "scenario_0" / "metadata.yaml").exists()
            assert (output_path / "generation_config.yaml").exists()

            # Load and verify
            sd = ScenarioStaticData.load(output_path / "scenario_0")
            assert sd.n_turns == 1
            assert sd.test_suite_dir(0).exists()
            assert sd.ground_truth_dir(0).exists()
