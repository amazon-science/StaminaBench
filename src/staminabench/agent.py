from abc import ABC, abstractmethod
from typing import Any, Optional


from staminabench.trajectory_info import TrajectoryInfo

from staminabench.environment import Environment
from staminabench.user import User


# def setup_prod_account():
#     print("Setting up prod account!")
#     sts_client = boto3.client("sts")
#     assumed_role = sts_client.assume_role(
#         RoleArn="arn:aws:iam::314296197680:role/BedrockCrossAccountRole",
#         RoleSessionName="BedrockCrossAccountSession",
#     )

#     os.environ["AWS_ACCESS_KEY_ID"] = assumed_role["Credentials"]["AccessKeyId"]
#     os.environ["AWS_SECRET_ACCESS_KEY"] = assumed_role["Credentials"]["SecretAccessKey"]
#     os.environ["AWS_SESSION_TOKEN"] = assumed_role["Credentials"]["SessionToken"]

# setup_prod_account()

# ANSI color codes

COLOR_RED = "\033[91m"
COLOR_GREEN = "\033[92m"
COLOR_YELLOW = "\033[93m"
COLOR_RESET = "\033[0m"


class Agent(ABC):
    """Abstract base class for all agents."""

    @abstractmethod
    def run(
        self,
        env: "Environment",
        user: "User",
        prompt: str,
        working_dir: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> TrajectoryInfo:
        """Run the agent with given environment, user, and initial prompt."""
        pass

    def reset(self) -> None:
        pass

    def add_agent_specific_prompt(self, prompt: str) -> str:
        return prompt

    def pretty_print_user(self, step_count: int, content: str) -> None:
        """Print user message with green header.

        Args:
            step_count: Current step number
            content: User message content
        """
        print(f"\n{COLOR_GREEN}{'=' * 80}")
        print(f"USER (step {step_count})")
        print(f"{'=' * 80}{COLOR_RESET}")
        print(content)
        print(f"{COLOR_GREEN}{'=' * 80}{COLOR_RESET}\n")

    def pretty_print_assistant(self, step_count: int, content: str) -> None:
        """Print assistant message with yellow header.

        Args:
            step_count: Current step number
            content: Assistant response content
        """
        print(f"\n{COLOR_YELLOW}{'=' * 80}")
        print(f"ASSISTANT (step {step_count})")
        print(f"{'=' * 80}{COLOR_RESET}")
        print(content)
        print(f"{COLOR_YELLOW}{'=' * 80}{COLOR_RESET}\n")

    def pretty_print_error(self, error_message: str) -> None:
        """Print error message in red.

        Args:
            error_message: Error message to display
        """
        print(f"\n{COLOR_RED}{'=' * 80}")
        print("ERROR")
        print(f"{'=' * 80}")
        print(error_message)
        print(f"{'=' * 80}{COLOR_RESET}\n")
