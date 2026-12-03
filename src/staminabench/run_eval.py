#!/usr/bin/env python3

import json
from pathlib import Path
from dataclasses import asdict, dataclass, field
from typing import Optional
from enum import Enum
from functools import partial

from staminabench.agents.mock_agent import MockAgent
from staminabench.agents.mini_swe_agent import MiniSWEAgent, MiniSWEAgentConfig
from staminabench.agents.opencode_agent import OpenCodeAgent, OpenCodeAgentConfig
from staminabench.agents.qwen_code_agent import QwenCodeAgent, QwenCodeAgentConfig
from staminabench.agents.kimi_cli_agent import KimiCLIAgent, KimiCLIAgentConfig
from staminabench.agents.vibe_agent import VibeAgent, VibeAgentConfig
from staminabench.benchmarks.restful_server_generation.benchmark import (
    RESTfulServerGenerationBenchmark,
)
from staminabench.benchmarks.restful_server_generation.iterative_benchmark import (
    IterativeRESTfulServerBenchmark,
    IterativeRESTfulServerBenchmarkConfig,
)
from staminabench.benchmarks.kernel_sim.benchmark import (
    IterativeKernelSimBenchmark,
    KernelSimBenchmarkConfig,
)
from staminabench.benchmarks.factory_sim.benchmark import (
    IterativeFactorySimBenchmark,
    FactorySimBenchmarkConfig,
)
from staminabench.benchmarks.elevator_sim.benchmark import (
    IterativeElevatorSimBenchmark,
    ElevatorSimBenchmarkConfig,
)
from staminabench.benchmarks.warehouse_sim.benchmark import (
    IterativeWarehouseSimBenchmark,
    WarehouseSimBenchmarkConfig,
)
from staminabench.benchmarks.router_sim.benchmark import (
    IterativeRouterSimBenchmark,
    RouterSimBenchmarkConfig,
)
from staminabench.docker_environment import DockerEnvironmentConfig, DockerEnvironment

from staminabench.configs import ConfigBase
from omegaconf import MISSING

import logging

logger = logging.getLogger(__name__)


class BenchmarkType(Enum):
    RESTFUL_SERVER_GEN = "restful_server_gen"
    RESTFUL_SERVER_GEN_ITERATIVE = "restful_server_gen_iterative"
    KERNEL_SIM_ITERATIVE = "kernel_sim_iterative"
    FACTORY_SIM_ITERATIVE = "factory_sim_iterative"
    ELEVATOR_SIM_ITERATIVE = "elevator_sim_iterative"
    WAREHOUSE_SIM_ITERATIVE = "warehouse_sim_iterative"
    ROUTER_SIM_ITERATIVE = "router_sim_iterative"


class AgentType(Enum):
    MINI_SWE = "mini_swe"
    OPENCODE = "opencode"
    QWEN_CODE = "qwen_code"
    KIMI_CLI = "kimi_cli"
    VIBE = "vibe"
    MOCK = "MOCK"


@dataclass
class EvalConfig(ConfigBase):
    # Required parameters
    agent: AgentType = MISSING
    benchmark: BenchmarkType = MISSING
    output_dir: Optional[str] = None

    # Agent specific config classes
    mini_swe: MiniSWEAgentConfig = field(default_factory=MiniSWEAgentConfig)
    opencode: OpenCodeAgentConfig = field(default_factory=OpenCodeAgentConfig)
    qwen_code: QwenCodeAgentConfig = field(default_factory=QwenCodeAgentConfig)
    kimi_cli: KimiCLIAgentConfig = field(default_factory=KimiCLIAgentConfig)
    vibe: VibeAgentConfig = field(default_factory=VibeAgentConfig)

    docker: DockerEnvironmentConfig = field(default_factory=DockerEnvironmentConfig)

    # Benchmark specific config classes
    restful_server_gen_iterative: IterativeRESTfulServerBenchmarkConfig = field(
        default_factory=IterativeRESTfulServerBenchmarkConfig
    )
    kernel_sim_iterative: KernelSimBenchmarkConfig = field(
        default_factory=KernelSimBenchmarkConfig
    )
    factory_sim_iterative: FactorySimBenchmarkConfig = field(
        default_factory=FactorySimBenchmarkConfig
    )
    elevator_sim_iterative: ElevatorSimBenchmarkConfig = field(
        default_factory=ElevatorSimBenchmarkConfig
    )
    warehouse_sim_iterative: WarehouseSimBenchmarkConfig = field(
        default_factory=WarehouseSimBenchmarkConfig
    )
    router_sim_iterative: RouterSimBenchmarkConfig = field(
        default_factory=RouterSimBenchmarkConfig
    )

    # General agent parameters (kept for backward compatibility)
    max_steps: int = 10

    # General benchmark parameters
    n_scenarios: int = 1
    use_docker: bool = False
    batch_size: int = 1  # Number of parallel workers (1=sequential, >1=parallel)

    # RESTful server generation benchmark parameters
    num_entities: int = 3
    num_operations: int = 5
    num_links: int = 2

    # Iterative RESTful server generation benchmark parameters
    n_turns: int = 3

    # Path to pre-generated scenarios (if None, generates on-the-fly)
    scenarios_dir: Optional[str] = None

    quick_debug: bool = False

    def __post_init__(self):
        if self.quick_debug:
            self.n_scenarios = 1
            for iterative in (self.restful_server_gen_iterative, self.kernel_sim_iterative,
                              self.factory_sim_iterative, self.elevator_sim_iterative,
                              self.warehouse_sim_iterative, self.router_sim_iterative):
                iterative.n_scenarios = 2
                iterative.n_turns = 2


def get_agent(agent_type: AgentType, config: EvalConfig):
    """Get agent instance by type using config."""
    match agent_type:
        case AgentType.MINI_SWE:
            return MiniSWEAgent(config.mini_swe)
        case AgentType.OPENCODE:
            return OpenCodeAgent(config.opencode)
        case AgentType.QWEN_CODE:
            return QwenCodeAgent(config.qwen_code)
        case AgentType.KIMI_CLI:
            return KimiCLIAgent(config.kimi_cli)
        case AgentType.VIBE:
            return VibeAgent(config.vibe)
        case AgentType.MOCK:
            return MockAgent()
        case _:
            raise ValueError(f"Unknown agent: {agent_type}")


def get_benchmark(
    benchmark_type: BenchmarkType, output_dir: Optional[str] = None, **kwargs
):
    config = kwargs.get("config")
    """Get benchmark instance by type."""
    match benchmark_type:
        case BenchmarkType.RESTFUL_SERVER_GEN:
            from staminabench.benchmarks.restful_server_generation.benchmark import (
                RESTfulServerGenerationBenchmarkConfig,
            )
            bench_config = RESTfulServerGenerationBenchmarkConfig(
                n_scenarios=kwargs.get("n_scenarios", 1),
                num_entities=kwargs.get("num_entities", 3),
                num_operations=kwargs.get("num_operations", 5),
                num_links=kwargs.get("num_links", 2),
                use_docker=kwargs.get("use_docker", False),
            )
            benchmark = RESTfulServerGenerationBenchmark(
                bench_config,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                output_dir=output_dir,
            )
            return benchmark
        case BenchmarkType.RESTFUL_SERVER_GEN_ITERATIVE:
            benchmark = IterativeRESTfulServerBenchmark(
                config.restful_server_gen_iterative,
                output_dir=output_dir,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                scenarios_dir=config.scenarios_dir,
            )
            return benchmark
        case BenchmarkType.KERNEL_SIM_ITERATIVE:
            benchmark = IterativeKernelSimBenchmark(
                config.kernel_sim_iterative,
                output_dir=output_dir,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                scenarios_dir=config.scenarios_dir,
            )
            return benchmark
        case BenchmarkType.FACTORY_SIM_ITERATIVE:
            benchmark = IterativeFactorySimBenchmark(
                config.factory_sim_iterative,
                output_dir=output_dir,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                scenarios_dir=config.scenarios_dir,
            )
            return benchmark
        case BenchmarkType.ELEVATOR_SIM_ITERATIVE:
            benchmark = IterativeElevatorSimBenchmark(
                config.elevator_sim_iterative,
                output_dir=output_dir,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                scenarios_dir=config.scenarios_dir,
            )
            return benchmark
        case BenchmarkType.WAREHOUSE_SIM_ITERATIVE:
            benchmark = IterativeWarehouseSimBenchmark(
                config.warehouse_sim_iterative,
                output_dir=output_dir,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                scenarios_dir=config.scenarios_dir,
            )
            return benchmark
        case BenchmarkType.ROUTER_SIM_ITERATIVE:
            benchmark = IterativeRouterSimBenchmark(
                config.router_sim_iterative,
                output_dir=output_dir,
                env_starter_fn=partial(DockerEnvironment, config=config.docker),
                scenarios_dir=config.scenarios_dir,
            )
            return benchmark
        case _:
            raise ValueError(f"Unknown benchmark: {benchmark_type}")


def main(config: EvalConfig):
    """Run evaluation with the given configuration.

    Args:
        config: EvalConfig object with all parameters
    """
    # Create output directory
    output_dir = Path(config.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    config.save(output_dir / "config.yaml")

    logger.info(f"Running {config.agent.value} on {config.benchmark.value}...")

    # Create agent and benchmark
    agent = get_agent(config.agent, config)
    benchmark = get_benchmark(
        config.benchmark,
        config.output_dir,
        n_scenarios=config.n_scenarios,
        num_entities=config.num_entities,
        num_operations=config.num_operations,
        num_links=config.num_links,
        n_turns=config.n_turns,
        use_docker=config.use_docker,
        config=config,  # Pass config for iterative benchmark
    )

    # Choose execution mode based on batch_size
    if config.batch_size > 1:
        # Parallel execution
        logger.info(f"Running parallel evaluation with {config.batch_size} workers...")
        eval_summary = benchmark.eval_parallel(agent, n_workers=config.batch_size)
    else:
        # Sequential execution
        eval_summary = benchmark.eval(agent)

    # Get trajectory summaries
    trajectory_summaries = [traj.get_summary() for traj in eval_summary.trajectories]

    # Prepare report
    report = {
        "agent": config.agent.value,
        "benchmark": config.benchmark.value,
        "success_rate": eval_summary.success_rate,
        "average_score": eval_summary.average_score,
        "results": [asdict(result) for result in eval_summary.results],
        "num_tasks": len(eval_summary.results),
        "trajectory_summaries": trajectory_summaries,
    }

    # Save report
    report_path = output_dir / "report.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    logger.info(f"Results saved to {report_path}")
    logger.info(f"Success rate: {eval_summary.success_rate:.2%}")
    logger.info(f"Average score: {eval_summary.average_score:.2f}")


if __name__ == "__main__":
    config = EvalConfig.parse_from_command_line()
    main(config)
