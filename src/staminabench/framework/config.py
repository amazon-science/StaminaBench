import enum
from dataclasses import dataclass
from typing import Optional

from staminabench.configs import ConfigBase


class TestFailFeedbackType(enum.Enum):
    DETAILED = "detailed"   # Full feedback_messages from test suite
    MEDIUM = "medium"       # "N/M tests failed, test names: ..."
    MINIMAL = "minimal"     # "Tests detected one or more issues in your code."


@dataclass
class IterativeBenchmarkConfig(ConfigBase):
    n_scenarios: int = 10
    n_turns: int = 3
    num_changes_per_turn: int = 5
    attempt_limit: int = 10
    enable_feedback: bool = True
    test_fail_feedback_type: TestFailFeedbackType = TestFailFeedbackType.DETAILED
    base_seed: int = 42
    ignore_failure: bool = False
    pass_spec_every_turn: bool = False

    # Optional list of specific episodes/scenarios to execute
    # If None, runs all scenarios 1 to n_scenarios
    # Example: "1,5,10" or "3" for single scenario
    execute_episodes: Optional[str] = None
