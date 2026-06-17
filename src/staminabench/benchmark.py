from abc import ABC, abstractmethod
from typing import Tuple, override, Optional, Any, Dict
import logging
import multiprocessing
import dataclasses
from pathlib import Path

from staminabench.agent import Agent
from staminabench.data_structures import EvalSummary, AgentOutput, Result
from staminabench.trajectory_info import TrajectoryInfo
from tqdm import tqdm
from staminabench.utils import redirect_logging_to_file


logger = logging.getLogger(__name__)


class Benchmark(ABC):
    """Abstract base class for benchmarks."""

    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)

    @abstractmethod
    def eval(self, agent: Agent) -> EvalSummary:
        """Run full evaluation with multiple tasks."""
        pass

    @abstractmethod
    def validate_output(self, output: AgentOutput) -> Result:
        """Validate agent output against ground truth."""
        pass


def _parallel_worker(args: Tuple) -> Tuple[dict, dict]:
    """
    Worker function for parallel execution (must be module-level for pickling).

    Args:
        args: Tuple of (benchmark, agent, scenario_id, output_path)

    Returns:
        Tuple of (result_dict, trajectory_summary_dict)
    """
    benchmark, agent, scenario_id, output_path = args

    # Setup per-scenario logging
    output_path.mkdir(parents=True, exist_ok=True)
    log_file = output_path / f"scenario_{scenario_id}.log"

    with redirect_logging_to_file(log_file):
        try:
            # Simply call run_single_task on the benchmark
            # Heavy state (Docker, sessions, etc.) gets created here inside the worker
            # Benchmark handles any seeding internally based on scenario_id
            agent_output, result = benchmark.run_single_task(agent, scenario_id, output_path)

            # Convert to dicts for pickling
            result_dict = {
                "success": result.success,
                "score": result.score,
                "details": result.details,
            }
            trajectory_summary = agent_output.trajectory.get_summary()

            return result_dict, trajectory_summary

        except Exception as e:
            logger.error(f"Scenario {scenario_id} failed with error: {str(e)}")
            import traceback

            traceback.print_exc()

            # Return failed result
            failed_result = {
                "success": False,
                "score": 0.0,
                "details": {"error": f"Worker exception: {str(e)}"},
            }
            failed_trajectory = {"error": str(e)}

            return failed_result, failed_trajectory


class MultiTaskBenchmark(Benchmark):
    """A benchmark that contains multiple tasks, and the result is the aggregate of multiple tasks."""

    @abstractmethod
    def run_single_task(
        self, agent: Agent, task_id: int, output_path: str
    ) -> Tuple[AgentOutput, Result]:
        pass

    def eval_parallel(self, agent: Agent, n_workers: int) -> EvalSummary:
        """
        Run evaluation in parallel using multiprocessing.

        Args:
            agent: Agent instance (will be pickled and copied to each worker)
            n_workers: Number of parallel worker processes

        Returns:
            EvalSummary with aggregated results
        """
        logger.info(f"Starting parallel evaluation with {n_workers} workers")

        # Get filtered scenario indices (0-based)
        scenario_indices = self._get_scenario_indices()

        # Prepare arguments for each scenario
        scenario_args = [
            (
                self,
                agent,
                i,
                self.output_dir / f"scenario_{i}",
            )  # (benchmark, agent, scenario_id)
            for i in scenario_indices
        ]

        # Execute in parallel with progress bar
        with multiprocessing.Pool(processes=n_workers) as pool:
            worker_results = list(
                tqdm(
                    pool.imap_unordered(_parallel_worker, scenario_args),
                    total=len(scenario_indices),
                    desc="Running scenarios",
                    unit="scenario",
                )
            )

        # Reconstruct results and trajectories
        results = []
        trajectories = []

        for result_dict, trajectory_summary in worker_results:
            # Convert dict back to Result object
            result = Result(
                success=result_dict["success"],
                score=result_dict["score"],
                details=result_dict["details"],
            )
            results.append(result)

            # Create minimal TrajectoryInfo from summary
            traj = TrajectoryInfo(logging_path=None)
            traj.summary = trajectory_summary
            trajectories.append(traj)

        # Compute aggregate metrics
        success_count = sum(1 for r in results if r.success)
        success_rate = success_count / len(results) if results else 0.0
        average_score = sum(r.score for r in results) / len(results) if results else 0.0

        logger.info(
            f"Parallel evaluation complete: {success_count}/{len(results)} scenarios succeeded "
            f"({len(results)}/{self.config.n_scenarios} total scenarios executed), "
            f"average score: {average_score:.2%}"
        )

        return EvalSummary(
            success_rate=success_rate,
            average_score=average_score,
            results=results,
            trajectories=trajectories,
        )

    @override
    def eval(self, agent: Agent) -> EvalSummary:
        results = []
        trajectories = []

        # Get filtered scenario indices (0-based)
        scenario_indices = self._get_scenario_indices()

        for i in scenario_indices:
            try:
                agent_output, result = self.run_single_task(
                    agent,
                    scenario_id=i,
                    output_path=self.output_dir / f"scenario_{i}",
                )
                results.append(result)
                trajectories.append(agent_output.trajectory)
                logger.info(
                    f"Scenario {i} completed: {'SUCCESS' if result.success else 'FAILED'} "
                    f"(score: {result.score:.2%})"
                )
            except Exception as e:
                logger.error(f"Scenario {i} crashed with error: {str(e)}")
                raise

        success_count = sum(1 for r in results if r.success)
        success_rate = success_count / len(results) if results else 0.0
        average_score = sum(r.score for r in results) / len(results) if results else 0.0

        logger.info(
            f"Evaluation completed: {success_count}/{len(results)} scenarios succeeded "
            f"({len(results)}/{self.config.n_scenarios} total scenarios executed), "
            f"average score: {average_score:.2%}"
        )

        return EvalSummary(
            success_rate=success_rate,
            average_score=average_score,
            results=results,
            trajectories=trajectories,
        )
