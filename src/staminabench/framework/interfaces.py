"""Framework interfaces mapping to the formal abstraction.

Formal tuple: (S, p(S), C, p(C|S), f(S,C)->S', tau(S,C?)->T, t(A)->F, g_S, g_C, g_F)
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Tuple, Optional, List


@dataclass
class Change:
    """A domain-specific change object (C in the formalism).

    Wraps whatever the domain uses to represent changes, plus metadata.
    """
    data: Any  # Domain-specific change data
    descriptions: List[str]  # Human-readable descriptions of each sub-change


class SpecSampler(ABC):
    """p(S) -- samples an initial spec."""

    @abstractmethod
    def sample(self, scenario_id: int, scenario_dir: Path, rng) -> Any:
        """Sample an initial spec S_0.

        Returns the domain-specific spec object.
        """
        ...


class SpecDescriber(ABC):
    """g_S: S -> D -- renders a spec to natural language."""

    @abstractmethod
    def describe(self, spec: Any) -> str:
        ...


class ChangeSampler(ABC):
    """p_theta(C | S, history) -- samples changes given current spec."""

    @abstractmethod
    def sample(self, spec: Any, rng, n_changes: int = 1) -> Change:
        ...


class ChangeApplier(ABC):
    """f: S x C -> S' -- applies a change to produce a new spec."""

    @abstractmethod
    def apply(self, spec: Any, change: Change, rng) -> Any:
        """Returns the new spec."""
        ...


class ChangeDescriber(ABC):
    """g_C: C -> D -- renders a change to natural language."""

    @abstractmethod
    def describe(self, change: Change) -> str:
        ...


class SpecSaver(ABC):
    """Serializes a spec to disk (e.g. as YAML)."""

    @abstractmethod
    def save(self, spec: Any, path: Path) -> None:
        ...


class TestGenerator(ABC):
    """tau: S x C? -> P(T) -- generates tests from spec and optional change."""

    @abstractmethod
    def generate(
        self,
        spec: Any,
        scenario_dir: Path,
        turn: int,
        scenario_id: int,
        change: Optional[Change] = None,
    ) -> Path:
        """Generate test suite. Returns test_suite_dir."""
        ...


class GroundTruthGenerator(ABC):
    """Generates reference implementation (not in formal abstraction, but needed in practice)."""

    @abstractmethod
    def generate(
        self,
        spec: Any,
        scenario_dir: Path,
        turn: int,
        rng,
    ) -> Path:
        """Generate ground truth code. Returns ground_truth_dir."""
        ...


class SpecContinuityValidator(ABC):
    """Validates that spec transitions between turns are consistent.

    Used during generation to detect data corruption (e.g., from retry
    seed mixing producing discontinuous schemas).
    """

    @abstractmethod
    def validate(self, old_spec: Any, new_spec: Any, change: Change, num_changes: int) -> None:
        """Raise ValueError if the transition from old_spec to new_spec is inconsistent.

        Args:
            old_spec: Spec before the change
            new_spec: Spec after the change
            change: The change that was applied
            num_changes: Number of sub-changes in this turn
        """
        ...


class TestRunner(ABC):
    """t: A -> F -- validates agent output by running tests."""

    @abstractmethod
    def validate_turn(
        self,
        turn: int,
        attempt: int,
        agent_working_dir: Path,
        test_suite_dir: Path,
        scenario_dir: Path,
    ) -> "Result":
        """Run tests against the agent's code and return a Result."""
        ...


class PromptRenderer(ABC):
    """Agent-facing text composition (combines g_S, g_C into agent messages)."""

    @abstractmethod
    def initial_prompt(self, config: Any) -> str:
        """The first message sent to the agent."""
        ...

    @abstractmethod
    def setup_agent_working_dir(
        self, spec_description: str, agent_working_dir: Path, config: Any
    ):
        """Write initial files (README, spec, etc.) to the agent working dir."""
        ...

    @abstractmethod
    def next_turn_message(self, change_description: str, turn: int, config: Any) -> str:
        """Message sent to the agent after a successful turn, describing the next changes."""
        ...
