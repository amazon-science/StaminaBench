"""REST API iterative benchmark -- wires REST implementations into the generic framework.

This module preserves the original public API (IterativeRESTfulServerBenchmark,
IterativeRESTfulServerBenchmarkConfig, DatabaseType, TestFailFeedbackType) so that
existing configs and run_eval.py continue to work unchanged.
"""

from typing import Optional, Callable

from staminabench.framework.iterative_benchmark import IterativeBenchmark
from staminabench.framework.scenario import BenchmarkGenerator
from staminabench.framework.config import TestFailFeedbackType
from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
    RESTBenchmarkConfig,
    RESTSpecSampler,
    RESTSpecDescriber,
    RESTSpecSaver,
    RESTChangeSampler,
    RESTChangeApplier,
    RESTChangeDescriber,
    RESTTestGenerator,
    RESTGroundTruthGenerator,
    RESTTestRunner,
    RESTPromptRenderer,
    DatabaseType,
)

import logging

logger = logging.getLogger(__name__)


# Re-export config under the old name for backward compatibility
IterativeRESTfulServerBenchmarkConfig = RESTBenchmarkConfig


def _build_samplers(config: RESTBenchmarkConfig, topic: Optional[str] = None):
    """Build spec and change samplers based on config."""
    if config.use_llm_sampler:
        from staminabench.benchmarks.restful_server_generation.llm_samplers import (
            LLMSpecSampler, LLMChangeSampler,
        )
        spec_sampler = LLMSpecSampler(
            num_entities=config.num_entities_initial,
            num_analytics=config.num_operations_initial,
            model_id=config.llm_sampler_model_id,
            topic=topic,
        )
        change_sampler = LLMChangeSampler(
            model_id=config.llm_sampler_model_id,
        )
    else:
        spec_sampler = RESTSpecSampler(config)
        change_sampler = RESTChangeSampler()
    return spec_sampler, change_sampler


class IterativeRESTfulServerBenchmark(IterativeBenchmark):
    """Multi-turn benchmark for REST server generation with iterative changes.

    Thin subclass that instantiates the REST-specific implementations and
    passes them to the generic IterativeBenchmark.
    """

    def __init__(
        self,
        config: RESTBenchmarkConfig,
        env_starter_fn: Callable,
        output_dir: Optional[str] = None,
        scenarios_dir: Optional[str] = None,
    ):
        spec_sampler, change_sampler = _build_samplers(config)

        generator = BenchmarkGenerator(
            spec_sampler=spec_sampler,
            spec_describer=RESTSpecDescriber(),
            change_sampler=change_sampler,
            change_applier=RESTChangeApplier(),
            change_describer=RESTChangeDescriber(),
            test_generator=RESTTestGenerator(),
            ground_truth_generator=RESTGroundTruthGenerator(),
            spec_saver=RESTSpecSaver(),
        )

        super().__init__(
            config=config,
            env_starter_fn=env_starter_fn,
            output_dir=output_dir,
            test_runner=RESTTestRunner(env_holder=self),
            prompt_renderer=RESTPromptRenderer(),
            generator=generator,
            scenarios_dir=scenarios_dir,
        )
