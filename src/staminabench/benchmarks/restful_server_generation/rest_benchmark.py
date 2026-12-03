"""REST API benchmark -- domain-specific implementations of framework interfaces."""

import os
import re
import subprocess
import sys
import time
import enum
import yaml
import requests
from dataclasses import dataclass, field
from pathlib import Path
from typing import Tuple, Optional, Any, List, Dict

from staminabench.data_structures import Result
from staminabench.framework.interfaces import (
    Change,
    SpecSampler,
    SpecDescriber,
    SpecSaver,
    ChangeSampler,
    ChangeApplier as ChangeApplierInterface,
    ChangeDescriber,
    TestGenerator,
    GroundTruthGenerator,
    TestRunner,
    PromptRenderer,
    SpecContinuityValidator,
)
from staminabench.framework.config import IterativeBenchmarkConfig

import logging

logger = logging.getLogger(__name__)

# Per-test wall-clock budget for a turn's suite, wide enough for a slow but correct server.
SECS_PER_TEST_BUDGET = 2.0


def count_suite_tests(suite_path: Path) -> int:
    """Count the test methods a generated suite will run."""
    return len(re.findall(r"^\s+def test_", suite_path.read_text(), re.MULTILINE))


@dataclass
class RESTChangeBundle:
    """Domain-specific wrapper for change data passed through framework's Change.data.

    Holds both the change specs and the affected artifacts computed during apply,
    so test generation doesn't need to re-plan against the wrong IR.
    """
    specs: list  # List[ChangeSpec]
    affected_artifacts: list = field(default_factory=list)  # List[AffectedArtifacts]


# ---------------------------------------------------------------------------
# REST-specific config
# ---------------------------------------------------------------------------

class DatabaseType(enum.Enum):
    ANY = "any"
    SQLITE = "sqlite"
    MONGO = "mongo"
    IN_MEMORY = "in_memory"

    def description(self) -> str:
        match self:
            case DatabaseType.ANY:
                return "any database solution you'd like, including in-memory"
            case DatabaseType.SQLITE:
                return "sqlite"
            case DatabaseType.MONGO:
                return "MongoDB"
            case DatabaseType.IN_MEMORY:
                return "in-memory storage"
            case _:
                raise NotImplementedError(f"Unsupported db_type: {self}")


@dataclass
class RESTBenchmarkConfig(IterativeBenchmarkConfig):
    num_entities_initial: int = 2
    num_operations_initial: int = 2
    num_links_initial: int = 1
    language: str = "python"
    database: DatabaseType = DatabaseType.ANY
    use_llm_sampler: bool = False
    llm_sampler_model_id: Optional[str] = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    # If True, the agent gets the README template from the paper's experiments.
    paper_readme_template: bool = False


# ---------------------------------------------------------------------------
# SpecSampler -- p(S)
# ---------------------------------------------------------------------------

class RESTSpecSampler(SpecSampler):
    """Samples a random REST API schema."""

    def __init__(self, config: RESTBenchmarkConfig):
        self.config = config

    def sample(self, scenario_id: int, scenario_dir: Path, rng) -> Any:
        from staminabench.benchmarks.restful_server_generation.generate_schema import generate_schema

        logger.info(f"Generating initial schema for scenario {scenario_id}")

        schema_path = scenario_dir / "schemas" / "turn_0.yaml"
        ir = generate_schema(
            num_entities=self.config.num_entities_initial,
            num_operations=self.config.num_operations_initial,
            num_links=self.config.num_links_initial,
            output=str(schema_path),
            rng=rng,
        )
        return ir


# ---------------------------------------------------------------------------
# SpecDescriber -- g_S
# ---------------------------------------------------------------------------

class RESTSpecDescriber(SpecDescriber):
    """Renders a REST API schema IR to natural language."""

    def describe(self, spec: Any) -> str:
        from staminabench.benchmarks.restful_server_generation.describe_schema import describe_schema
        return describe_schema(spec)


# ---------------------------------------------------------------------------
# SpecSaver -- serialize IR to YAML
# ---------------------------------------------------------------------------

class RESTSpecSaver(SpecSaver):
    """Saves a REST API IR to YAML."""

    def save(self, spec: Any, path: Path) -> None:
        from staminabench.benchmarks.restful_server_generation.schema_gen.schemagen.yaml_export import ir_to_yaml_dict

        path.parent.mkdir(parents=True, exist_ok=True)
        schema_dict = ir_to_yaml_dict(spec)
        with open(path, "w") as f:
            yaml.dump(schema_dict, f, default_flow_style=False, sort_keys=False)


# ---------------------------------------------------------------------------
# Continuity validator -- detect schema discontinuities
# ---------------------------------------------------------------------------

class RESTContinuityValidator(SpecContinuityValidator):
    """Validates entity continuity between consecutive turns.

    Detects impossible transitions where entities appear/disappear without
    corresponding add/rename/delete changes. This catches data corruption
    from generation retries with different seeds.
    """

    def validate(self, old_spec: Any, new_spec: Any, change: Change, num_changes: int) -> None:
        from staminabench.benchmarks.restful_server_generation.schema_gen.changes.model import (
            AddEntity, DeleteEntity, RenameEntity,
        )

        old_entities = set(old_spec.entities.keys())
        new_entities = set(new_spec.entities.keys())

        disappeared = old_entities - new_entities
        appeared = new_entities - old_entities

        # Count how many entity-level changes the ChangeSpecs actually contain
        bundle = change.data  # RESTChangeBundle
        expected_disappeared = set()
        expected_appeared = set()
        for cs in bundle.specs:
            if isinstance(cs, DeleteEntity):
                expected_disappeared.add(cs.entity_name)
            elif isinstance(cs, AddEntity):
                expected_appeared.add(cs.entity.name)
            elif isinstance(cs, RenameEntity):
                expected_disappeared.add(cs.old_name)
                expected_appeared.add(cs.new_name)

        # Every disappeared/appeared entity must be explained by a ChangeSpec
        unexplained_disappeared = disappeared - expected_disappeared
        unexplained_appeared = appeared - expected_appeared

        if unexplained_disappeared or unexplained_appeared:
            raise ValueError(
                f"Schema discontinuity: entity changes not explained by ChangeSpecs. "
                f"Unexplained disappearances: {unexplained_disappeared or 'none'}, "
                f"Unexplained appearances: {unexplained_appeared or 'none'}. "
                f"Changes applied: {[type(cs).__name__ for cs in bundle.specs]}"
            )

        # A turn where no old entity survives, by name or by rename, is suspicious.
        # One bundle can rename an entity several times.
        renamed_to = {cs.old_name: cs.new_name for cs in bundle.specs
                      if isinstance(cs, RenameEntity)}

        def _final_name(name):
            """Return where `name` ends up after this bundle's renames, guarding against a cycle."""
            seen = {name}
            while name in renamed_to:
                name = renamed_to[name]
                if name in seen:
                    break
                seen.add(name)
            return name

        carried_over = {n for n in old_entities if _final_name(n) in new_entities}
        if old_entities and not carried_over:
            raise ValueError(
                f"Schema discontinuity detected: no entity carried over between turns, by name "
                f"or by rename. Old: {old_entities}, New: {new_entities}, "
                f"renames in this bundle: {renamed_to or 'none'}"
            )


# ---------------------------------------------------------------------------
# ChangeSampler -- p_theta(C | S)
# ---------------------------------------------------------------------------

class RESTChangeSampler(ChangeSampler):
    """Samples random schema changes."""

    def __init__(self, change_weights=None):
        self.change_weights = change_weights

    def sample(self, spec: Any, rng, n_changes: int = 1) -> Change:
        from staminabench.benchmarks.restful_server_generation.schema_gen.changes.generator import ChangeGenerator

        generator = ChangeGenerator(rng=rng, change_weights=self.change_weights)
        change_specs = generator.sample_changes(spec, n_changes)

        # Generate NL descriptions against intermediate IRs so that each
        # change's description reflects the IR state it was generated against.
        from staminabench.benchmarks.restful_server_generation.schema_gen.changes.dependency import DepBuilder
        descriptions = []
        evolving_ir = spec
        dep_builder = DepBuilder()
        for cs in change_specs:
            descriptions.append(cs.natural_language_desc(ir=evolving_ir))
            graph = dep_builder.build(evolving_ir)
            evolving_ir = cs.apply(evolving_ir, graph).new_ir

        return Change(
            data=RESTChangeBundle(specs=change_specs),
            descriptions=descriptions,
        )


# ---------------------------------------------------------------------------
# ChangeApplier -- f(S, C) -> S'
# ---------------------------------------------------------------------------

class RESTChangeApplier(ChangeApplierInterface):
    """Applies schema changes to produce a new IR."""

    def apply(self, spec: Any, change: Change, rng) -> Any:
        from staminabench.benchmarks.restful_server_generation.schema_gen.changes.applier import (
            ChangeApplier as LowLevelApplier,
        )

        bundle = change.data  # RESTChangeBundle
        seed = rng if isinstance(rng, int) else 42

        applier = LowLevelApplier()
        current_ir = spec
        all_artifacts = []

        for cs in bundle.specs:
            # Plan against pre-apply IR (correct: sees the entity/field before deletion)
            artifacts = applier.plan(current_ir, cs, seed)
            all_artifacts.append(artifacts)
            result = applier.apply(current_ir, artifacts)
            current_ir = result.new_ir

        # Store affected artifacts on the bundle for test generation
        bundle.affected_artifacts = all_artifacts

        # Clean up orphaned analytics (referencing deleted entities/fields)
        current_ir = self._clean_orphaned_analytics(current_ir)
        return current_ir

    @staticmethod
    def _clean_orphaned_analytics(ir: Any) -> Any:
        """Remove analytics endpoints that reference non-existent entities or fields."""
        from dataclasses import replace as dc_replace
        from staminabench.benchmarks.restful_server_generation.schema_gen.ir.model import ScopeAll, ScopeEntity

        valid = []
        for ep in ir.analytics:
            if not isinstance(ep.scope, (ScopeAll, ScopeEntity)):
                logger.warning(f"Removing orphaned analytics endpoint {ep.path} (no entity scope)")
                continue
            entity_name = ep.scope.entity
            if entity_name not in ir.entities:
                logger.warning(f"Removing orphaned analytics endpoint {ep.path} (entity gone)")
                continue
            # Check if field references exist (for non-count operations)
            # Parse field from expr like "sum(map($, .field_name))"
            field_match = re.search(r'\.\s*(\w+)', ep.expr_src or '')
            if field_match:
                field_name = field_match.group(1)
                if field_name not in ir.entities[entity_name].fields:
                    logger.warning(f"Removing orphaned analytics endpoint {ep.path} (field {field_name} gone)")
                    continue
            valid.append(ep)

        if len(valid) != len(ir.analytics):
            ir = dc_replace(ir, analytics=valid)
        return ir


# ---------------------------------------------------------------------------
# ChangeDescriber -- g_C
# ---------------------------------------------------------------------------

class RESTChangeDescriber(ChangeDescriber):
    """Renders schema changes to natural language."""

    def describe(self, change: Change) -> str:
        return "; ".join(change.descriptions)


# ---------------------------------------------------------------------------
# TestGenerator -- tau(S, C?)
# ---------------------------------------------------------------------------

class RESTTestGenerator(TestGenerator):
    """Generates HTTP test suites from a REST schema."""

    def generate(
        self,
        spec: Any,
        scenario_dir: Path,
        turn: int,
        scenario_id: int,
        change: Optional[Change] = None,
    ) -> Path:
        from staminabench.benchmarks.restful_server_generation.schema_gen.codegen.test_generator import (
            generate_standalone_tests,
        )

        test_suite_dir = scenario_dir / "test_suites" / f"turn_{turn}"
        test_suite_dir.mkdir(parents=True, exist_ok=True)

        # Get change-specific test specs if we have a change
        additional_test_specs = None
        if change is not None:
            additional_test_specs = self._get_change_test_specs(spec, change)

        test_code = generate_standalone_tests(
            ir=spec,
            additional_test_specs=additional_test_specs,
        )
        (test_suite_dir / "run_all_tests.py").write_text(test_code)
        os.chmod(test_suite_dir / "run_all_tests.py", 0o755)
        (test_suite_dir / "requirements.txt").write_text("requests\n")

        return test_suite_dir

    def _get_change_test_specs(self, spec: Any, change: Change):
        """Generate test specs for change-affected artifacts."""
        from staminabench.benchmarks.restful_server_generation.schema_gen.changes.applier import (
            generate_tests_from_affected_artifacts,
        )

        bundle = change.data  # RESTChangeBundle
        return generate_tests_from_affected_artifacts(spec, bundle.affected_artifacts)


# ---------------------------------------------------------------------------
# GroundTruthGenerator
# ---------------------------------------------------------------------------

class RESTGroundTruthGenerator(GroundTruthGenerator):
    """Generates reference REST API implementation."""

    def generate(self, spec: Any, scenario_dir: Path, turn: int, rng) -> Path:
        from staminabench.benchmarks.restful_server_generation.generate_code import generate_code

        ground_truth_dir = scenario_dir / "ground_truth" / f"turn_{turn}"
        generate_code(
            schema=spec,
            output=str(ground_truth_dir),
            verbose=False,
            rng=rng,
        )
        return ground_truth_dir


# ---------------------------------------------------------------------------
# TestRunner -- t(A) -> F
# ---------------------------------------------------------------------------

class RESTTestRunner(TestRunner):
    """Validates agent code by starting a server and running HTTP tests."""

    def __init__(self, env_holder):
        """
        Args:
            env_holder: object with .env attribute that provides the current
                        Environment (with host_port, container_port, dockerize_command, etc.)
        """
        self._env_holder = env_holder

    @property
    def env(self):
        return self._env_holder.env

    def validate_turn(
        self,
        turn: int,
        attempt: int,
        agent_working_dir: Path,
        test_suite_dir: Path,
        scenario_dir: Path,
    ) -> Result:
        run_server_script = agent_working_dir / "run_server.sh"
        if not run_server_script.exists():
            logger.error(f"Turn {turn}: run_server.sh not found")
            return Result(
                success=False,
                score=0.0,
                details={
                    "error": "run_server.sh not found",
                    "turn": turn,
                    "feedback_messages": "run_server.sh not found",
                },
            )

        try:
            os.chmod(run_server_script, 0o755)
        except (OSError, PermissionError) as e:
            logger.warning(
                f"Could not chmod run_server.sh: {e}. Trying to run anyway..."
            )

        logger.info(f"Turn {turn}: Starting server on port {self.env.host_port}")

        server_logs_path = scenario_dir / "server_logs" / f"turn_{turn}_{attempt}.txt"
        server_process = None

        try:
            server_logs_file = open(server_logs_path, "w")
            server_command = ["bash", "run_server.sh", str(self.env.container_port)]
            self.env.free_up_exposed_port()
            server_command = self.env.dockerize_command(server_command)
            server_process = subprocess.Popen(
                server_command,
                cwd=agent_working_dir,
                stdout=server_logs_file,
                stderr=subprocess.STDOUT,
            )

            time.sleep(5)

            if server_process.poll() is not None:
                logger.error(f"Turn {turn}: Server failed to start")
                server_logs_file.close()
                with open(server_logs_path, "r") as f:
                    server_logs = f.read()
                return Result(
                    success=False,
                    score=0.0,
                    details={
                        "error": "Server failed to start",
                        "turn": turn,
                        "server_logs": server_logs,
                        "feedback_messages": f"Server failed to start: {server_logs}",
                    },
                )

            # Verify server is reachable via HTTP /reset probe (app-layer readiness)
            reachable = False
            url = f"http://localhost:{self.env.host_port}"
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                try:
                    resp = requests.post(f"{url}/reset", timeout=2)
                    reachable = True
                    break
                except requests.ConnectionError:
                    time.sleep(2)
                except requests.Timeout:
                    time.sleep(1)
            if not reachable:
                server_logs_file.close()
                with open(server_logs_path, "r") as f:
                    server_logs = f.read()
                return Result(
                    success=False,
                    score=0.0,
                    details={
                        "error": "Server not reachable",
                        "turn": turn,
                        "server_logs": server_logs,
                        "feedback_messages": (
                            "Server process started but is not reachable. "
                            "This usually means the server is bound to 127.0.0.1 "
                            "instead of 0.0.0.0. Make sure run_server.sh starts "
                            "the server on host 0.0.0.0 and the correct port.\n"
                            f"Server logs:\n{server_logs}"
                        ),
                    },
                )

            # Install test dependencies
            test_requirements = test_suite_dir / "requirements.txt"
            if test_requirements.exists():
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"],
                    cwd=test_suite_dir,
                    capture_output=True,
                    timeout=60,
                )

            # The budget scales with the suite, which grows to about 2000 tests by turn 100.
            # A flat ceiling would turn a hang detector into a speed requirement.
            test_count = count_suite_tests(test_suite_dir / "run_all_tests.py")
            test_timeout = max(600, int(test_count * SECS_PER_TEST_BUDGET))
            logger.info(
                f"Turn {turn}: Running test suite "
                f"({test_count} tests, {test_timeout}s budget)"
            )
            test_result = subprocess.run(
                [
                    sys.executable,
                    "run_all_tests.py",
                    "--address",
                    f"localhost:{self.env.host_port}",
                ],
                cwd=test_suite_dir,
                capture_output=True,
                text=True,
                timeout=test_timeout,
            )

            # Save test output
            test_output_path = scenario_dir / "test_results" / f"turn_{turn}_{attempt}.txt"
            with open(test_output_path, "w") as f:
                f.write("=== STDOUT ===\n")
                f.write(test_result.stdout)
                f.write("\n=== STDERR ===\n")
                f.write(test_result.stderr)

            # Parse test results
            test_output = test_result.stdout + "\n" + test_result.stderr
            match = re.search(
                r"RESULTS:\s*(\d+)/(\d+)\s*tests passed.*?"
                r"Feedback messages:\s*(.*?)\s*Feedback messages end\.",
                test_output,
                re.DOTALL,
            )

            if not match:
                # If tests couldn't connect to the server, route through
                # the same feedback path as the "not reachable" check above
                # so the agent gets actionable server logs.
                server_down = (
                    "Cannot connect to server" in test_output
                    or "ConnectionRefusedError" in test_output
                    or "ConnectionResetError" in test_output
                )
                if server_down:
                    logger.warning(f"Turn {turn}: Tests failed to connect to server (race / crash)")
                    server_logs_file.close()
                    return Result(
                        success=False,
                        score=0.0,
                        details={
                            "error": "Server not reachable",
                            "turn": turn,
                            "feedback_messages": (
                                "Server crashed during testing. "
                                "Make sure your server handles all requests without crashing. "
                                "Check for unhandled exceptions, missing error handling, "
                                "and ensure run_server.sh starts the server on host 0.0.0.0 "
                                "and the correct port."
                            ),
                        },
                    )
                logger.warning(f"Turn {turn}: Could not parse test results")
                return Result(
                    success=False,
                    score=0.0,
                    details={
                        "error": "Could not parse test results",
                        "turn": turn,
                        "test_output": test_output[:1000],
                    },
                )

            passed = int(match.group(1))
            total = int(match.group(2))
            score = passed / total if total > 0 else 0.0
            success = passed == total
            feedback_messages = match.group(3)

            failed_test_names = re.findall(r"✗ FAIL: (\S+)", test_output)

            logger.info(
                f"Turn {turn}, attempt {attempt}: Tests {passed}/{total} passed (score: {score:.2%})"
            )
            logger.info(f"Feedback: {feedback_messages}")

            return Result(
                success=success,
                score=score,
                details={
                    "turn": turn,
                    "tests_passed": passed,
                    "tests_total": total,
                    "feedback_messages": feedback_messages,
                    "failed_test_names": failed_test_names,
                },
            )

        except subprocess.TimeoutExpired:
            logger.error(f"Turn {turn} attempt {attempt}: Test execution timed out")
            return Result(
                success=False,
                score=0.0,
                details={
                    "error": "Execution timed out",
                    "turn": turn,
                    "feedback_messages": "Execution timed out, did the server hang?",
                },
            )
        except FileNotFoundError as e:
            # The harness itself failed to find a binary (pip / python /
            # interpreter). Don't paper this over with score=0.0 — the
            # benchmark would silently report 0% across every scenario.
            raise RuntimeError(
                f"Test harness could not exec a required binary: {e}. "
                "This is a configuration bug, not an agent failure."
            ) from e
        except Exception as e:
            logger.exception(f"Turn {turn} attempt {attempt}: Unexpected error during validation")
            return Result(
                success=False,
                score=0.0,
                details={
                    "error": f"Validation error: {e}",
                    "turn": turn,
                    "feedback_messages": (
                        f"An unexpected error occurred during test validation: {e}. "
                        "Check your server implementation and run_server.sh."
                    ),
                },
            )
        finally:
            if server_process and server_process.poll() is None:
                try:
                    server_process.terminate()
                    server_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server_process.kill()
                    server_process.wait()
                except Exception as e:
                    logger.error(f"Error cleaning up server: {str(e)}")

            try:
                server_logs_file.close()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# PromptRenderer
# ---------------------------------------------------------------------------

class RESTPromptRenderer(PromptRenderer):
    """Renders REST-specific prompts, README, and spec files."""

    def initial_prompt(self, config: RESTBenchmarkConfig) -> str:
        templates_dir = Path(__file__).parent / "templates"
        agent_prompt = (templates_dir / "agent_prompt_lang_db.txt").read_text()
        agent_prompt = agent_prompt.replace("${LANG}", config.language).replace(
            "${DB}", config.database.description()
        )
        return agent_prompt

    def setup_agent_working_dir(
        self, spec_description: str, agent_working_dir: Path, config: RESTBenchmarkConfig
    ):
        (agent_working_dir / "initial_specification.md").write_text(spec_description)

        templates_dir = Path(__file__).parent / "templates"
        if config.paper_readme_template:
            template_name = "README_template_paper.md"
        else:
            template_name = "README_template.md"
        readme_template = (templates_dir / template_name).read_text()
        readme_template = readme_template.replace("${LANG}", config.language).replace(
            "${DB}", config.database.description()
        )
        (agent_working_dir / "README.md").write_text(readme_template)

    def next_turn_message(
        self, change_description: str, turn: int, config: RESTBenchmarkConfig
    ) -> str:
        spec_string = ""
        if config.pass_spec_every_turn:
            spec_string = (
                f"The updated specification is in specification_turn_{turn}.md.\n"
                "Please update your implementation to match the updated specification."
            )

        return (
            f"Great work! Now I need you to make the following changes:\n\n"
            f"{change_description}\n\n"
            f"{spec_string}"
            f"Ensure the server still starts with: bash run_server.sh <port>\n"
        )
