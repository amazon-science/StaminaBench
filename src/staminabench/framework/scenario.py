"""ScenarioStaticData and BenchmarkGenerator.

ScenarioStaticData is a handle to pre-generated benchmark artifacts on disk.
BenchmarkGenerator produces ScenarioStaticData from the framework interfaces.
"""

import yaml
import numpy as np
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

from staminabench.framework.interfaces import (
    Change,
    SpecSampler,
    SpecDescriber,
    SpecSaver,
    ChangeSampler,
    ChangeApplier,
    ChangeDescriber,
    TestGenerator,
    GroundTruthGenerator,
    SpecContinuityValidator,
)

import logging

logger = logging.getLogger(__name__)


@dataclass
class ScenarioStaticData:
    """Handle to pre-generated scenario artifacts on disk.

    Directory layout:
        scenario_dir/
            metadata.yaml
            schemas/turn_{t}.yaml
            spec_descriptions/turn_{t}.md
            change_descriptions/turn_{t}.txt
            test_suites/turn_{t}/run_all_tests.py
            ground_truth/turn_{t}/...
    """
    scenario_dir: Path
    n_turns: int

    def spec_description(self, turn: int) -> str:
        return (self.scenario_dir / "spec_descriptions" / f"turn_{turn}.md").read_text()

    def change_description(self, turn: int) -> str:
        return (self.scenario_dir / "change_descriptions" / f"turn_{turn}.txt").read_text()

    def test_suite_dir(self, turn: int) -> Path:
        return self.scenario_dir / "test_suites" / f"turn_{turn}"

    def ground_truth_dir(self, turn: int) -> Path:
        return self.scenario_dir / "ground_truth" / f"turn_{turn}"

    def save_metadata(self):
        metadata = {"n_turns": self.n_turns}
        (self.scenario_dir / "metadata.yaml").write_text(
            yaml.dump(metadata, default_flow_style=False)
        )

    @classmethod
    def load(cls, scenario_dir: Path) -> "ScenarioStaticData":
        metadata_path = scenario_dir / "metadata.yaml"
        with open(metadata_path) as f:
            metadata = yaml.safe_load(f)
        return cls(
            scenario_dir=scenario_dir,
            n_turns=metadata["n_turns"],
        )


class BenchmarkGenerator:
    """Generates all static scenario data upfront using the framework interfaces.

    Produces a ScenarioStaticData on disk that can be used for execution.
    """

    def __init__(
        self,
        spec_sampler: SpecSampler,
        spec_describer: SpecDescriber,
        change_sampler: ChangeSampler,
        change_applier: ChangeApplier,
        change_describer: ChangeDescriber,
        test_generator: TestGenerator,
        ground_truth_generator: GroundTruthGenerator,
        spec_saver: Optional[SpecSaver] = None,
        continuity_validator: Optional[SpecContinuityValidator] = None,
    ):
        self.spec_sampler = spec_sampler
        self.spec_describer = spec_describer
        self.change_sampler = change_sampler
        self.change_applier = change_applier
        self.change_describer = change_describer
        self.test_generator = test_generator
        self.ground_truth_generator = ground_truth_generator
        self.spec_saver = spec_saver
        self.continuity_validator = continuity_validator

    def generate(
        self,
        scenario_id: int,
        scenario_dir: Path,
        n_turns: int,
        num_changes_per_turn: int,
        rng,
    ) -> ScenarioStaticData:
        """Generate all static data for a scenario.

        Args:
            scenario_id: Unique scenario identifier
            scenario_dir: Directory to write all artifacts to
            n_turns: Number of change turns (0 = initial only)
            num_changes_per_turn: Number of sub-changes per turn
            rng: numpy random generator

        Returns:
            ScenarioStaticData handle to the generated artifacts
        """
        # Create directory structure
        for subdir in ["schemas", "spec_descriptions", "change_descriptions",
                       "test_suites", "ground_truth"]:
            (scenario_dir / subdir).mkdir(parents=True, exist_ok=True)

        # Turn 0: initial spec
        logger.info(f"Scenario {scenario_id}: generating initial spec (turn 0)")
        spec = self.spec_sampler.sample(scenario_id, scenario_dir, rng)

        if self.spec_saver:
            self.spec_saver.save(spec, scenario_dir / "schemas" / "turn_0.yaml")

        spec_desc = self.spec_describer.describe(spec)
        (scenario_dir / "spec_descriptions" / "turn_0.md").write_text(spec_desc)

        self.test_generator.generate(
            spec=spec, scenario_dir=scenario_dir, turn=0, scenario_id=scenario_id,
        )
        self.ground_truth_generator.generate(
            spec=spec, scenario_dir=scenario_dir, turn=0, rng=rng,
        )

        # Turns 1..n_turns: changes with per-turn retry.
        # Each turn gets a child RNG so retries don't corrupt the sequence
        # for subsequent turns. On failure, we retry the same turn from the
        # same spec state with a different child seed.
        max_turn_retries = 3
        current_spec = spec
        for turn in range(1, n_turns + 1):
            # Deterministic child seed: parent RNG advances once per turn
            turn_base_seed = int(rng.integers(0, 2**31))

            last_error = None
            for turn_attempt in range(max_turn_retries):
                turn_rng = np.random.default_rng(turn_base_seed + turn_attempt)
                if turn_attempt > 0:
                    logger.warning(
                        f"Scenario {scenario_id} turn {turn}: "
                        f"retry {turn_attempt}/{max_turn_retries} (prev error: {last_error})"
                    )
                else:
                    logger.info(f"Scenario {scenario_id}: generating turn {turn}")

                try:
                    change = self.change_sampler.sample(
                        spec=current_spec, rng=turn_rng, n_changes=num_changes_per_turn,
                    )

                    new_spec = self.change_applier.apply(
                        spec=current_spec, change=change, rng=turn_rng,
                    )

                    # Validate continuity before writing anything for this turn
                    if self.continuity_validator:
                        self.continuity_validator.validate(
                            current_spec, new_spec, change, num_changes_per_turn,
                        )

                    # Success — write artifacts and advance
                    if self.spec_saver:
                        self.spec_saver.save(new_spec, scenario_dir / "schemas" / f"turn_{turn}.yaml")

                    change_desc = self.change_describer.describe(change)
                    (scenario_dir / "change_descriptions" / f"turn_{turn}.txt").write_text(change_desc)

                    spec_desc = self.spec_describer.describe(new_spec)
                    (scenario_dir / "spec_descriptions" / f"turn_{turn}.md").write_text(spec_desc)

                    self.test_generator.generate(
                        spec=new_spec, scenario_dir=scenario_dir, turn=turn,
                        scenario_id=scenario_id, change=change,
                    )
                    self.ground_truth_generator.generate(
                        spec=new_spec, scenario_dir=scenario_dir, turn=turn, rng=turn_rng,
                    )

                    current_spec = new_spec
                    break  # turn succeeded

                except Exception as e:
                    last_error = e
                    if turn_attempt == max_turn_retries - 1:
                        raise RuntimeError(
                            f"Scenario {scenario_id} turn {turn} failed after "
                            f"{max_turn_retries} attempts: {last_error}"
                        ) from last_error

        # Validate all expected files exist before reporting success
        missing = []
        for t in range(0, n_turns + 1):
            schema_file = scenario_dir / "schemas" / f"turn_{t}.yaml"
            if not schema_file.exists():
                missing.append(f"schemas/turn_{t}.yaml")
            test_dir = scenario_dir / "test_suites" / f"turn_{t}"
            if not (test_dir / "run_all_tests.py").exists():
                missing.append(f"test_suites/turn_{t}/run_all_tests.py")
        if missing:
            raise RuntimeError(
                f"Scenario {scenario_id}: {len(missing)} expected files missing after generation. "
                f"First 5: {missing[:5]}"
            )

        # Save metadata
        static_data = ScenarioStaticData(
            scenario_dir=scenario_dir,
            n_turns=n_turns,
        )
        static_data.save_metadata()

        logger.info(f"Scenario {scenario_id}: generation complete ({n_turns + 1} turns)")
        return static_data
