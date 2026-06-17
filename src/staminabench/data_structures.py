from dataclasses import dataclass
from typing import Any, Dict, List
from staminabench.trajectory_info import TrajectoryInfo


@dataclass
class Result:
    """Evaluation result for a single task."""

    success: bool
    score: float
    details: Dict[str, Any]


@dataclass
class AgentOutput:
    """Output from agent execution."""

    final_message: str
    trajectory: TrajectoryInfo
    env_state: Dict[str, Any]


@dataclass
class EvalSummary:
    """Summary of full evaluation."""

    success_rate: float
    average_score: float
    results: List[Result]
    trajectories: List[TrajectoryInfo]
