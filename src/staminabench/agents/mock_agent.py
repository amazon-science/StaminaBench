from typing import Optional
import os

from staminabench.agent import Agent
from staminabench.environment import Environment
from staminabench.user import User

from staminabench.trajectory_info import TrajectoryInfo


class MockAgent(Agent):
    """Mock agent that always answers 42."""

    def run(
        self,
        env: Environment,
        user: User,
        prompt: str,
        working_dir: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> TrajectoryInfo:
        """Always respond with 42."""
        user.send_message("42")

        # Handle any additional messages
        while user.get_message() is not None:
            user.send_message("42")

        return TrajectoryInfo(os.path.join(output_dir, "trajectory.json"))
