"""Generic iterative benchmark evaluation loop.

This module contains the domain-agnostic multi-turn evaluation loop.
Domain-specific behavior is injected via the interfaces in framework.interfaces.

Supports two modes:
- Pre-generated: loads ScenarioStaticData from disk
- On-the-fly: generates ScenarioStaticData at the start of each run using BenchmarkGenerator
"""

import os
import shutil
import tempfile
from pathlib import Path
from typing import Tuple, Optional, Callable, List

import numpy as np

from staminabench.benchmark import MultiTaskBenchmark
from staminabench.data_structures import EvalSummary, AgentOutput, Result
from staminabench.agent import Agent
from staminabench.user import CallbackUser
from staminabench.environment import Environment
from staminabench.framework.config import IterativeBenchmarkConfig, TestFailFeedbackType
from staminabench.framework.interfaces import TestRunner, PromptRenderer
from staminabench.framework.scenario import ScenarioStaticData, BenchmarkGenerator

import logging

logger = logging.getLogger(__name__)


class TurnEvaluator:
    """Callable that validates turns and advances through pre-generated scenario data.

    This is the core state machine of the iterative benchmark. It is called
    after each agent action to check if the current turn passes, and if so,
    load the next change description from the ScenarioStaticData.
    """

    def __init__(
        self,
        config: IterativeBenchmarkConfig,
        static_data: ScenarioStaticData,
        test_runner: TestRunner,
        prompt_renderer: PromptRenderer,
        agent_working_dir: Path,
        agent_specific_prompt_update_fn: Optional[Callable] = None,
    ):
        self.config = config
        self.static_data = static_data
        self.test_runner = test_runner
        self.prompt_renderer = prompt_renderer
        self.agent_working_dir = agent_working_dir
        self.current_turn = 0
        self.current_attempt = 0
        self.turn_results: List[Result] = []
        self.agent_specific_prompt_update_fn = agent_specific_prompt_update_fn

    _FEEDBACK_FILENAME = "test_feedback.md"

    def _cleanup_feedback_file(self):
        feedback_path = self.agent_working_dir / self._FEEDBACK_FILENAME
        if feedback_path.exists():
            feedback_path.unlink()

    def __call__(self) -> Optional[str]:
        """Validate current turn and load next change if needed."""
        self._cleanup_feedback_file()
        logger.info(f"Validating turn {self.current_turn}")

        result = self.test_runner.validate_turn(
            turn=self.current_turn,
            attempt=self.current_attempt,
            agent_working_dir=self.agent_working_dir,
            test_suite_dir=self.static_data.test_suite_dir(self.current_turn),
            scenario_dir=self.static_data.scenario_dir,
        )
        self.turn_results.append(result)

        # Save snapshot after validation
        _save_turn_snapshot(
            turn=self.current_turn,
            attempt=self.current_attempt,
            agent_working_dir=self.agent_working_dir,
            scenario_dir=self.static_data.scenario_dir,
        )

        # If validation failed
        if not result.success and not self.config.ignore_failure:
            if not self.config.enable_feedback:
                logger.info(
                    f"Turn {self.current_turn} failed validation. "
                    f"Score: {result.score:.2%}. Stopping."
                )
                return None

            self.current_attempt += 1
            logger.info(f"Turn {self.current_turn} failed validation.")
            if self.current_attempt > self.config.attempt_limit:
                logger.info(
                    f"Agent took too many attempts {self.current_attempt}. Ending the episode."
                )
                return None

            feedback = _format_feedback_message(result, self.config.test_fail_feedback_type)
            logger.info(f"Passing feedback to the agent (len={len(feedback)})")

            if self.config.test_fail_feedback_type == TestFailFeedbackType.MINIMAL:
                message = (
                    f"I ran some tests and, according to the tests, there are the "
                    f"following issues:\n{feedback}\nNote: the issues may be caused "
                    f"by issues that are indirectly related to the tests, check your "
                    f"code carefully."
                )
            else:
                feedback_path = self.agent_working_dir / self._FEEDBACK_FILENAME
                feedback_path.write_text(feedback)
                message = (
                    "I ran some tests and there are failing tests. "
                    f"Read `{self._FEEDBACK_FILENAME}` in your workspace for the "
                    "full test output, then fix the issues.\n"
                    "Note: the issues may be caused by issues that are indirectly "
                    "related to the tests, check your code carefully."
                )
            if self.agent_specific_prompt_update_fn is not None:
                message = self.agent_specific_prompt_update_fn(message)
            return message

        logger.info(f"Turn {self.current_turn} passed! Score: {result.score:.2%}")

        # Increment turn counter after successful validation
        self.current_turn += 1
        self.current_attempt = 0

        # Check if we've done enough turns
        if self.current_turn > self.static_data.n_turns:
            logger.info("All turns completed successfully!")
            return None

        # Load pre-generated change description
        description = self.static_data.change_description(self.current_turn)
        logger.info(f"Turn {self.current_turn} change: {description}")

        # Optionally write updated spec to agent working dir
        if self.config.pass_spec_every_turn:
            updated_spec_text = self.static_data.spec_description(self.current_turn)
            (self.agent_working_dir / f"specification_turn_{self.current_turn}.md").write_text(
                updated_spec_text
            )

        message = self.prompt_renderer.next_turn_message(
            description, self.current_turn, self.config
        )
        if self.agent_specific_prompt_update_fn is not None:
            message = self.agent_specific_prompt_update_fn(message)
        return message


def _format_feedback_message(result: Result, feedback_type: TestFailFeedbackType) -> str:
    """Format feedback message based on configured feedback granularity.

    Server startup failures always get full details regardless of feedback type,
    since without a running server the agent can't make progress.
    """
    details = result.details

    # Server/infrastructure failures always get full details
    error = details.get("error", "")
    if error in ("run_server.sh not found", "Server failed to start", "Execution timed out"):
        if "feedback_messages" in details:
            return details["feedback_messages"]
        return error

    if feedback_type == TestFailFeedbackType.MINIMAL:
        return "One or more issues were detected, no further information is available. Double-check and test carefully."

    if feedback_type == TestFailFeedbackType.MEDIUM:
        passed = details.get("tests_passed")
        total = details.get("tests_total")
        if passed is not None and total is not None:
            failed = total - passed
            failed_test_names = details.get("failed_test_names", [])
            msg = f"{failed}/{total} tests failed."
            if failed_test_names:
                msg += "\nFailed tests:\n" + "\n".join(f"- {name}" for name in failed_test_names)
            return msg
        return "Tests detected one or more issues in your code."

    # DETAILED
    if "feedback_messages" in details:
        return details["feedback_messages"]

    # Fallback for infrastructure errors that don't produce feedback_messages
    if error:
        return error

    raise RuntimeError(
        f"Could not format feedback for result with details: {list(details.keys())}"
    )


_BUILD_ARTIFACT_DIRS = {"__pycache__", ".venv", "venv", "node_modules", "dist", "target"}


def _ignore_transient_files(directory, files):
    """Ignore build artifacts and temp files that may vanish during copytree."""
    import os
    ignored = []
    for f in files:
        if f in _BUILD_ARTIFACT_DIRS:
            ignored.append(f)
            continue
        path = os.path.join(directory, f)
        if ".tmp." in f and not os.path.exists(path):
            ignored.append(f)
    return ignored


def _save_turn_snapshot(
    turn: int,
    attempt: int,
    agent_working_dir: Path,
    scenario_dir: Path,
) -> None:
    """Save snapshot of agent's code after completing a turn."""
    snapshot_dir = scenario_dir / "agent_code" / f"turn_{turn}_{attempt}"

    if snapshot_dir.exists():
        shutil.rmtree(snapshot_dir)

    shutil.copytree(
        agent_working_dir,
        snapshot_dir,
        dirs_exist_ok=True,
        symlinks=True,
        ignore=_ignore_transient_files,
        copy_function=_safe_copy2,
    )
    logger.info(f"Saved snapshot for turn {turn} to {snapshot_dir}")


def _safe_copy2(src, dst):
    """Copy that silently skips files deleted between listing and copying."""
    import os
    if not os.path.exists(src):
        logger.debug(f"Skipping vanished file during snapshot: {src}")
        return
    shutil.copy2(src, dst)


class IterativeBenchmark(MultiTaskBenchmark):
    """Generic multi-turn iterative benchmark.

    Supports two modes:
    - On-the-fly: pass generation interfaces, scenario data is generated at run start
    - Pre-generated: pass scenarios_dir, data is loaded from disk
    """

    def __init__(
        self,
        config: IterativeBenchmarkConfig,
        env_starter_fn: Callable,
        output_dir: Optional[str],
        test_runner: TestRunner,
        prompt_renderer: PromptRenderer,
        generator: Optional[BenchmarkGenerator] = None,
        scenarios_dir: Optional[str] = None,
    ):
        super().__init__(output_dir)
        self.config = config
        self.env_starter_fn = env_starter_fn
        self.test_runner = test_runner
        self.prompt_renderer = prompt_renderer
        self.scenarios_dir = Path(scenarios_dir) if scenarios_dir else None
        self.generator = generator

    @property
    def spec_sampler(self):
        """Access the spec sampler from the generator (for tests)."""
        return self.generator.spec_sampler if self.generator else None

    def _get_scenario_indices(self) -> List[int]:
        """Get list of scenario indices (0-based) to execute."""
        if self.config.execute_episodes is None:
            return list(range(self.config.n_scenarios))

        episode_numbers = [
            int(x.strip()) for x in self.config.execute_episodes.split(",")
        ]
        for ep_num in episode_numbers:
            if ep_num < 0:
                raise ValueError(f"Episode numbers must be >= 0, got {ep_num}")
            if ep_num >= self.config.n_scenarios:
                raise ValueError(
                    f"Episode {ep_num} exceeds n_scenarios={self.config.n_scenarios}. "
                    f"Valid range is 0 to {self.config.n_scenarios-1}."
                )
        indices = episode_numbers
        logger.info(
            f"Executing {len(indices)} specific episodes: "
            f"{sorted(episode_numbers)} (out of {self.config.n_scenarios} total)"
        )
        return indices

    def _get_static_data(self, scenario_id: int, scenario_dir: Path, rng) -> ScenarioStaticData:
        """Get ScenarioStaticData either from pre-generated dir or by generating on-the-fly."""
        if self.scenarios_dir is not None:
            # Pre-generated mode: load from disk
            pre_gen_dir = self.scenarios_dir / f"scenario_{scenario_id}"
            logger.info(f"Loading pre-generated scenario from {pre_gen_dir}")
            static_data = ScenarioStaticData.load(pre_gen_dir)

            # Symlink read-only scenario artifacts into the output dir
            # so test runner and agent prompts can find them at the expected paths
            for turn in range(static_data.n_turns + 1):
                # Symlink test suites
                src_tests = static_data.test_suite_dir(turn)
                dst_tests = scenario_dir / "test_suites" / f"turn_{turn}"
                if src_tests.exists() and not dst_tests.exists():
                    os.symlink(src_tests.resolve(), dst_tests)

                # Symlink ground truth
                src_gt = static_data.ground_truth_dir(turn)
                dst_gt = scenario_dir / "ground_truth" / f"turn_{turn}"
                if src_gt.exists() and not dst_gt.exists():
                    os.symlink(src_gt.resolve(), dst_gt)

            # Symlink spec_descriptions, change_descriptions, and schemas
            for subdir in ("spec_descriptions", "change_descriptions", "schemas"):
                src = pre_gen_dir / subdir
                dst = scenario_dir / subdir
                if src.exists():
                    if dst.exists() and not dst.is_symlink():
                        dst.rmdir()
                    if not dst.exists():
                        os.symlink(src.resolve(), dst)

            # Return a static data pointing to the pre-generated dir
            # (descriptions are read from there, test suites are copied to scenario_dir)
            return ScenarioStaticData(
                scenario_dir=scenario_dir,
                n_turns=min(self.config.n_turns, static_data.n_turns),
            )

        # On-the-fly mode: generate now
        assert self.generator is not None, (
            "Either scenarios_dir or generation interfaces must be provided"
        )
        return self.generator.generate(
            scenario_id=scenario_id,
            scenario_dir=scenario_dir,
            n_turns=self.config.n_turns,
            num_changes_per_turn=self.config.num_changes_per_turn,
            rng=rng,
        )

    def run_single_task(
        self,
        agent: Agent,
        scenario_id: int,
        output_path: str,
    ) -> Tuple[AgentOutput, Result]:
        """Run single task and validate."""
        if self.config.base_seed is not None:
            scenario_seed = self.config.base_seed + scenario_id
            rng = np.random.default_rng(scenario_seed)
        else:
            rng = None

        output = self.run(agent, scenario_id, output_dir=output_path, rng=rng)
        result = self.validate_output(output)
        output.trajectory.update_summary(
            success=result.success,
            score=result.score,
            details=result.details,
            scenario_id=scenario_id,
        )
        output.trajectory.scenario_eval_completed = True
        output.trajectory.save_to_json()
        return output, result

    def run(
        self, agent: Agent, scenario_id: int, output_dir: Optional[str] = None, rng=None
    ) -> AgentOutput:
        """Run multi-turn scenario."""
        # Setup scenario directory
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            scenario_dir = Path(output_dir)
        else:
            scenario_dir = Path(tempfile.mkdtemp(prefix=f"scenario_{scenario_id}_"))

        logger.info(f"Starting scenario {scenario_id} in {scenario_dir}")

        for subdir in ["agent_code", "ground_truth", "test_suites", "schemas",
                       "server_logs", "test_results", "agent_logs",
                       "spec_descriptions", "change_descriptions"]:
            (scenario_dir / subdir).mkdir(exist_ok=True)

        # Get static data (pre-generated or on-the-fly)
        static_data = self._get_static_data(scenario_id, scenario_dir, rng)

        # Setup agent working directory
        agent_working_dir = scenario_dir / "agent_working_dir"
        agent_working_dir.mkdir(exist_ok=True)

        initial_spec_text = static_data.spec_description(0)
        self.prompt_renderer.setup_agent_working_dir(
            initial_spec_text, agent_working_dir, self.config
        )

        # Get initial prompt
        agent_prompt = self.prompt_renderer.initial_prompt(self.config)
        agent_prompt = agent.add_agent_specific_prompt(agent_prompt)

        # Create callback using static data
        callback = TurnEvaluator(
            config=self.config,
            static_data=static_data,
            test_runner=self.test_runner,
            prompt_renderer=self.prompt_renderer,
            agent_working_dir=agent_working_dir,
            agent_specific_prompt_update_fn=lambda x: agent.add_agent_specific_prompt(x),
        )

        user = CallbackUser(get_message_callback=callback)

        self.env = self.env_starter_fn(working_dir=str(agent_working_dir))

        try:
            logger.info(f"Running agent for up to {static_data.n_turns + 1} turns")
            trajectory = agent.run(
                env=self.env,
                user=user,
                prompt=agent_prompt,
                working_dir=str(agent_working_dir),
                output_dir=str(scenario_dir),
            )

            return AgentOutput(
                final_message=user.received_messages[-1] if user.received_messages else "",
                trajectory=trajectory,
                env_state={
                    "agent_working_dir": str(agent_working_dir),
                    "scenario_dir": str(scenario_dir),
                    "turn_results": callback.turn_results,
                    "turns_completed": callback.current_turn,
                    "total_turns": static_data.n_turns + 1,
                },
            )
        finally:
            self.env.cleanup()
            self.env = None

    def validate_output(self, output: AgentOutput) -> Result:
        """Validate agent output using collected turn results."""
        all_results = output.env_state["turn_results"]
        turns_completed = output.env_state["turns_completed"]
        total_turns = output.env_state["total_turns"]

        # Deduplicate: keep only the last result per turn (retries produce multiple)
        last_per_turn: dict[int, Result] = {}
        for r in all_results:
            turn = r.details.get("turn", 0)
            last_per_turn[turn] = r
        per_turn_results = [last_per_turn[t] for t in sorted(last_per_turn)]

        turns_passed = sum(1 for r in per_turn_results if r.success)
        scenario_score = turns_passed / total_turns if total_turns > 0 else 0.0

        all_completed = turns_completed == total_turns
        all_passed = all(r.success for r in per_turn_results) if per_turn_results else False
        success = all_completed and all_passed

        logger.info(
            f"Scenario complete: {turns_passed}/{turns_completed} turns passed "
            f"(out of {total_turns} total), score: {scenario_score:.2%}"
        )

        return Result(
            success=success,
            score=scenario_score,
            details={
                "total_turns": total_turns,
                "turns_completed": turns_completed,
                "turns_passed": turns_passed,
                "stopped_early": not all_completed,
                "turn_results": [
                    {
                        "turn": r.details.get("turn", t),
                        "success": r.success,
                        "score": r.score,
                        "tests_passed": r.details.get("tests_passed", 0),
                        "tests_total": r.details.get("tests_total", 0),
                    }
                    for t, r in enumerate(per_turn_results)
                ],
                "aggregate_score": scenario_score,
            },
        )
