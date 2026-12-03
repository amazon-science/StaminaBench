"""elevator_sim benchmark: domain implementations of the framework interfaces.

The agent builds the simulator of the elevator group of a building (`run_sim.sh`) from a specification that
changes every turn. Validation runs a generated, self-contained test suite that feeds workload files to the
simulator and compares its stdout with the output of the reference simulator.
"""

import logging
import random
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import yaml

from staminabench.data_structures import Result
from staminabench.framework.config import IterativeBenchmarkConfig
from staminabench.framework.interfaces import (
    Change,
    ChangeApplier,
    ChangeDescriber,
    ChangeSampler,
    GroundTruthGenerator,
    PromptRenderer,
    SpecDescriber,
    SpecSampler,
    SpecSaver,
    TestGenerator,
    TestRunner,
)
from staminabench.framework.iterative_benchmark import IterativeBenchmark
from staminabench.framework.scenario import BenchmarkGenerator

from staminabench.benchmarks.sim_languages import language
from staminabench.benchmarks.elevator_sim import test_gen
from staminabench.benchmarks.elevator_sim.changes import describe_turn, sample_changes
from staminabench.benchmarks.elevator_sim.describe import describe_spec
from staminabench.benchmarks.elevator_sim.gt_gen import generate_ground_truth
from staminabench.benchmarks.elevator_sim.sampling import sample_initial_spec
from staminabench.benchmarks.elevator_sim.spec import ElevatorSpec

logger = logging.getLogger(__name__)

TEST_TIMEOUT_SECONDS = 600


@dataclass
class ElevatorSimBenchmarkConfig(IterativeBenchmarkConfig):
    language: str = "C"  # language the agent must use (README ${LANG})


def python_random(rng) -> random.Random:
    """The domain code uses random.Random; the framework passes a numpy Generator."""
    return random.Random(int(rng.integers(0, 2**31)))


# ---------------------------------------------------------------------------
# Generation interfaces
# ---------------------------------------------------------------------------

class ElevatorSimSpecSampler(SpecSampler):
    def sample(self, scenario_id: int, scenario_dir: Path, rng) -> ElevatorSpec:
        return sample_initial_spec(python_random(rng))


class ElevatorSimSpecDescriber(SpecDescriber):
    def describe(self, spec: ElevatorSpec) -> str:
        return describe_spec(spec)


class ElevatorSimSpecSaver(SpecSaver):
    def save(self, spec: ElevatorSpec, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(spec.to_dict(), default_flow_style=False, sort_keys=False))


class ElevatorSimChangeSampler(ChangeSampler):
    def sample(self, spec: ElevatorSpec, rng, n_changes: int = 1) -> Change:
        turn = sample_changes(python_random(rng), spec, n_changes)
        return Change(data=turn, descriptions=turn.summaries())


class ElevatorSimChangeApplier(ChangeApplier):
    def apply(self, spec: ElevatorSpec, change: Change, rng) -> ElevatorSpec:
        return change.data.after


class ElevatorSimChangeDescriber(ChangeDescriber):
    def describe(self, change: Change) -> str:
        return describe_turn(change.data)


class ElevatorSimTestGenerator(TestGenerator):
    def generate(self, spec: ElevatorSpec, scenario_dir: Path, turn: int, scenario_id: int,
                 change: Optional[Change] = None) -> Path:
        test_suite_dir = scenario_dir / "test_suites" / f"turn_{turn}"
        test_suite_dir.mkdir(parents=True, exist_ok=True)
        test_path = test_suite_dir / "run_all_tests.py"
        test_path.write_text(test_gen.generate_test_suite_code(spec, scenario_id, turn,
                                                               change.data if change else None))
        test_path.chmod(0o755)
        return test_suite_dir


class ElevatorSimGroundTruthGenerator(GroundTruthGenerator):
    def generate(self, spec: ElevatorSpec, scenario_dir: Path, turn: int, rng) -> Path:
        return generate_ground_truth(spec, scenario_dir / "ground_truth" / f"turn_{turn}")


def build_generator() -> BenchmarkGenerator:
    return BenchmarkGenerator(
        spec_sampler=ElevatorSimSpecSampler(),
        spec_describer=ElevatorSimSpecDescriber(),
        change_sampler=ElevatorSimChangeSampler(),
        change_applier=ElevatorSimChangeApplier(),
        change_describer=ElevatorSimChangeDescriber(),
        test_generator=ElevatorSimTestGenerator(),
        ground_truth_generator=ElevatorSimGroundTruthGenerator(),
        spec_saver=ElevatorSimSpecSaver(),
    )


# ---------------------------------------------------------------------------
# TestRunner
# ---------------------------------------------------------------------------

_RESULTS_RE = re.compile(
    r"RESULTS:\s*(\d+)/(\d+)\s*tests passed.*?"
    r"Feedback messages:\s*(.*?)\s*Feedback messages end\.",
    re.DOTALL,
)


def _failure(turn: int, error: str, feedback: str) -> Result:
    return Result(success=False, score=0.0,
                  details={"error": error, "turn": turn, "feedback_messages": feedback})


class ElevatorSimTestRunner(TestRunner):
    """Runs the generated test suite against the agent's simulator.

    With a Docker environment the suite runs inside the container, and the suite file is removed afterwards so the
    agent never sees the expected outputs. Otherwise it runs on the host against the working dir.
    """

    def __init__(self, env_holder):
        self._env_holder = env_holder

    @property
    def env(self):
        return self._env_holder.env

    def _run_tests(self, test_code: str, agent_working_dir: Path) -> subprocess.CompletedProcess:
        from staminabench.docker_environment import DockerEnvironment

        env = self.env
        if isinstance(env, DockerEnvironment):
            remote_dir = "/tmp/elevator_sim_tests"
            env.write_file(f"{remote_dir}/run_all_tests.py", test_code)
            output = env.execute(
                f"cd {remote_dir} && python3 run_all_tests.py --tool-dir /workspace; "
                f"status=$?; rm -rf {remote_dir}; exit $status",
                timeout=TEST_TIMEOUT_SECONDS,
            )
            if output.error is not None and "timed out" in output.error:
                raise subprocess.TimeoutExpired(cmd="run_all_tests.py", timeout=TEST_TIMEOUT_SECONDS)
            return subprocess.CompletedProcess(args=["run_all_tests.py"], returncode=output.returncode,
                                               stdout=output.stdout, stderr=output.stderr)

        with tempfile.TemporaryDirectory(prefix="elevator_sim_tests_") as tmp:
            test_path = Path(tmp) / "run_all_tests.py"
            test_path.write_text(test_code)
            return subprocess.run(["python3", str(test_path), "--tool-dir", str(agent_working_dir)],
                                  capture_output=True, text=True, timeout=TEST_TIMEOUT_SECONDS)

    def validate_turn(self, turn: int, attempt: int, agent_working_dir: Path, test_suite_dir: Path,
                      scenario_dir: Path) -> Result:
        if not (agent_working_dir / "run_sim.sh").exists():
            logger.error(f"Turn {turn}: run_sim.sh not found")
            return _failure(turn, "run_sim.sh not found",
                            "run_sim.sh not found in your workspace. You must create a script named run_sim.sh "
                            "that runs your simulator: `bash run_sim.sh <workload_file>`.")

        test_code = (test_suite_dir / "run_all_tests.py").read_text()
        try:
            proc = self._run_tests(test_code, agent_working_dir)
        except subprocess.TimeoutExpired:
            logger.error(f"Turn {turn} attempt {attempt}: test execution timed out")
            return _failure(turn, "Execution timed out",
                            "Test execution timed out. Each workload must finish within 10 seconds, and all "
                            "workloads of a turn together within 10 minutes. Does your simulator hang or wait for "
                            "input? It must read the workload file, write to stdout, and exit.")

        test_output_path = scenario_dir / "test_results" / f"turn_{turn}_{attempt}.txt"
        test_output_path.parent.mkdir(exist_ok=True)
        test_output_path.write_text("=== STDOUT ===\n" + proc.stdout + "\n=== STDERR ===\n" + proc.stderr)

        test_output = proc.stdout + "\n" + proc.stderr
        match = _RESULTS_RE.search(test_output)
        if not match:
            logger.warning(f"Turn {turn}: could not parse test results")
            return _failure(turn, "Could not parse test results",
                            "The test harness failed to produce results. This is usually an infrastructure "
                            "issue, not your code. Output: " + test_output[:1000])

        passed, total = int(match.group(1)), int(match.group(2))
        score = passed / total if total > 0 else 0.0
        logger.info(f"Turn {turn}, attempt {attempt}: tests {passed}/{total} passed (score: {score:.2%})")
        return Result(
            success=passed == total,
            score=score,
            details={
                "turn": turn,
                "tests_passed": passed,
                "tests_total": total,
                "feedback_messages": match.group(3),
                "failed_test_names": re.findall(r"✗ FAIL: (\S+)", test_output),
            },
        )


# ---------------------------------------------------------------------------
# PromptRenderer
# ---------------------------------------------------------------------------

def attempts_rule(config: ElevatorSimBenchmarkConfig) -> str:
    """The README sentence on how often a turn is tested; attempt_limit counts the retries after the first run."""
    if not config.enable_feedback or config.attempt_limit == 0:
        return "Each turn is tested once, and a turn that fails a test ends the evaluation."
    return (f"When tests fail you get feedback and up to {config.attempt_limit} more attempts, and the "
            "evaluation ends when the last attempt fails.")


class ElevatorSimPromptRenderer(PromptRenderer):
    def initial_prompt(self, config: ElevatorSimBenchmarkConfig) -> str:
        return ("Implement the simulator of the elevator group of a building based on the specification in "
                "`initial_specification.md`, following the instructions in `README.md`.")

    def setup_agent_working_dir(self, spec_description: str, agent_working_dir: Path,
                                config: ElevatorSimBenchmarkConfig):
        (agent_working_dir / "initial_specification.md").write_text(spec_description)
        readme = (Path(__file__).parent / "templates" / "README_template.md").read_text()
        rules = language(config.language)
        readme = (readme.replace("${LANG}", config.language).replace("${ATTEMPTS}", attempts_rule(config))
                  .replace("${RUN_LINE}", rules.run_line).replace("${BUILD_RULE}", rules.build_rule))
        (agent_working_dir / "README.md").write_text(readme)

    def next_turn_message(self, change_description: str, turn: int, config: ElevatorSimBenchmarkConfig) -> str:
        spec_string = ""
        if config.pass_spec_every_turn:
            spec_string = (f"The updated full specification is in specification_turn_{turn}.md.\n"
                           "Update your implementation to match it.\n")
        return ("Great work! The specification has changed. Apply the following changes to your simulator. They "
                "are given only here, so keep track of them yourself.\n\n"
                f"{change_description}\n\n"
                f"{spec_string}"
                f"{language(config.language).turn_reminder}")


# ---------------------------------------------------------------------------
# Benchmark
# ---------------------------------------------------------------------------

class IterativeElevatorSimBenchmark(IterativeBenchmark):
    """Multi-turn benchmark: the simulator of an elevator group under a changing specification."""

    def __init__(self, config: ElevatorSimBenchmarkConfig, env_starter_fn: Callable,
                 output_dir: Optional[str] = None, scenarios_dir: Optional[str] = None):
        super().__init__(
            config=config,
            env_starter_fn=env_starter_fn,
            output_dir=output_dir,
            test_runner=ElevatorSimTestRunner(env_holder=self),
            prompt_renderer=ElevatorSimPromptRenderer(),
            generator=build_generator(),
            scenarios_dir=scenarios_dir,
        )
