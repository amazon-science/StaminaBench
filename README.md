# StaminaBench: Stress-Testing Coding Agents over 100 Interaction Turns

[paper](https://arxiv.org/abs/2606.19613v1) | [data](https://github.com/amazon-science/StaminaBench/releases/tag/v0.1.0)

StaminaBench is a framework for evaluating LLM-powered coding agents on iterative software engineering tasks.
Its main benchmark, **Iterative REST Server Generation**, asks an agent to implement a REST API from a natural-language specification. The benchmark runs a test suite against the agent's server and feeds the failures back to the agent. After each turn the schema changes, for example with new entities, renamed fields or new guard conditions. The agent must then update its server to match the new spec.
Five more benchmarks ask the agent to build a simulator, such as the process scheduler of an operating system or a router, from a specification that changes every turn. The section [More Domains](#more-domains) describes them.

## The Framework

The framework has three parts.

1. **Scenario data.** A scenario starts from a schema with entities, fields, actions and analytics. Every turn has a natural-language spec, a test suite and a ground-truth Flask server. The data is generated either programmatically, offline and without an LLM, or with an LLM on Bedrock, which gives richer domains. The scenarios used in the paper are in the GitHub release [v0.1.0](https://github.com/amazon-science/StaminaBench/releases/tag/v0.1.0) of this repository. They are also on [Harvard Dataverse](https://doi.org/10.7910/DVN/TODQGH). The section [Pre-generated data used in the paper](#pre-generated-data-used-in-the-paper) explains how to evaluate an agent on them.
2. **Agent harness.** Each agent has a thin Python wrapper around its CLI, such as Mini-SWE or OpenCode. The wrapper runs the CLI inside a Docker container, parses its output and records the trajectory.
3. **Evaluation loop.** In each turn the agent gets the spec in a working directory and writes a server. The loop runs the test suite against that server and feeds the failures back to the agent. The agent can retry a failed turn up to `attempt_limit` times. A turn that still fails ends the scenario. Otherwise the next turn starts with a changed schema. A scenario has `n_turns + 1` turns, since turn 0 is the initial spec.

The score of a scenario is the fraction of its turns that passed. The overall score is the mean over scenarios. The [Scoring](#scoring) section has the details.

## Supported Agent Harnesses

| Agent | Module | Docker image | Dockerfile |
|---|---|---|---|
| Mini-SWE | `staminabench/agents/mini_swe_agent.py` | `agent-benchmarking:mini` | `staminabench/agents/docker/Dockerfile.mini` |
| OpenCode | `staminabench/agents/opencode_agent.py` | `agent-benchmarking:opencode` | `staminabench/agents/docker/Dockerfile.opencode` |
| Qwen Code | `staminabench/agents/qwen_code_agent.py` | user-supplied | — |
| Kimi CLI | `staminabench/agents/kimi_cli_agent.py` | user-supplied | — |
| Vibe | `staminabench/agents/vibe_agent.py` | user-supplied | — |
| Mock (testing) | `staminabench/agents/mock_agent.py` | — | — |

Mini-SWE runs only the first turn of a scenario with the `mini-swe-agent` from PyPI. On later turns the wrapper resumes the previous session with `--resume`, an option that upstream `mini-swe-agent` does not have.

All CLI agents share the template-method runner in `staminabench/agents/cli_agent.py`. To add a new agent, subclass `CLIBasedAgent` and implement `_build_command`, `_parse_response` and `_should_retry`.

## Setup

### 1. Python environment

The project is managed with [uv](https://docs.astral.sh/uv/). Install uv with `curl -LsSf https://astral.sh/uv/install.sh | sh`. Then run this from the repo root:

```bash
uv sync --extra dev
```

This creates a `.venv/` with the versions pinned in `uv.lock`. Run commands through `uv run`:

```bash
uv run python -m staminabench.run_eval ...
uv run pytest tests/
```

### 2. AWS / Bedrock

The default model backend is Bedrock. You need:

- an AWS profile with Bedrock access, set up with `aws configure` or in `~/.aws/credentials`, **or** an EC2 instance role with Bedrock permissions;
- access to the models you plan to use, enabled in the AWS console under **Bedrock → Model access**.
  - The agent examples in this README use `zai.glm-5`, which is Z.ai GLM-5 on Bedrock.
  - The LLM scenario sampler uses Claude Haiku 4.5 by default.
  - The default region is `us-east-1`. Set `AWS_REGION` to change it.

The **programmatic** scenario generator runs offline and does not need Bedrock. The agent under test still needs access to its model.

### 3. Docker images

Each CLI agent runs in its own container. The Dockerfiles install the CLIs from PyPI and npm. The build context is `src/staminabench/agents/docker/` and needs no files from outside the repository.

Run the build from the repo root:

```bash
bash src/staminabench/agents/docker/build.sh                     # build both images
bash src/staminabench/agents/docker/build.sh opencode            # or build just one
bash src/staminabench/agents/docker/test.sh                      # smoke-test all built images
```

The build produces these images, each about 1.6 to 2.1 GB:

| Tag | CLI | Source |
|---|---|---|
| `agent-benchmarking:mini` | `mini` | `mini-swe-agent` on PyPI |
| `agent-benchmarking:opencode` | `opencode` | `opencode-ai` 1.19.5 on npm |

Pass the tag to `staminabench.run_eval` as `docker.image_name`, for example `docker.image_name=agent-benchmarking:opencode`.

The repository has no Dockerfiles for Qwen Code, Kimi CLI and Vibe. To run them, build your own image with the CLI installed.

#### Env vars forwarded into the container

The harness forwards these AWS variables from the host into the container, which lets Bedrock calls work inside it: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_BEARER_TOKEN_BEDROCK`, `AWS_REGION`, `AWS_PROFILE`. Add any other variable with `docker.env_vars` or `docker.extra_docker_args`.

#### Host UID mismatch

The container runs as the host user, with `-u $(id -u):$(id -g)`. Files that the agent writes into the mounted workspace are therefore owned by that user. The host UID is often missing from the image's `/etc/passwd`, for example on shared machines or EC2 hosts with custom UIDs. Tools in the container then have no home directory and cannot write their config. OpenCode, for example, fails on `~/.local`.

To work around this, run as root inside the container by passing extra Docker arguments:

```
docker.extra_docker_args="-u 0:0 -e HOME=/root -e XDG_CONFIG_HOME=/root/.config -e XDG_DATA_HOME=/root/.local/share"
```

## Running an Evaluation

The run is configured with OmegaConf. Settings come from YAML files passed with `--configs` and from dotlist overrides passed with `--values`.

### Quick smoke test (mock agent)

```bash
uv run python -m staminabench.run_eval --values \
    agent=MOCK \
    benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
    output_dir=/tmp/smoke \
    quick_debug=true
```

`quick_debug=true` reduces the iterative benchmark to 2 scenarios with 2 turns each. Without it the run uses the defaults from `staminabench/framework/config.py`.

### Real run

```bash
uv run python -m staminabench.run_eval --values \
    agent=OPENCODE \
    benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
    output_dir=/path/to/results \
    restful_server_gen_iterative.n_scenarios=20 \
    restful_server_gen_iterative.n_turns=100 \
    restful_server_gen_iterative.attempt_limit=10 \
    restful_server_gen_iterative.base_seed=42 \
    opencode.model="amazon-bedrock/zai.glm-5" \
    docker.image_name=agent-benchmarking:opencode \
    batch_size=5 \
    use_docker=true
```

### Rough timing

| Phase | Approx. wall time |
|---|---|
| Programmatic scenario gen | ~30 s per scenario per 10 turns |
| LLM-sampled scenario gen | ~30 s per scenario per turn (depends heavily on `num_changes_per_turn`) |
| Agent eval per turn (real CLI on Bedrock) | 1–10 min, dominated by the agent and its retries |

`batch_size=N` runs N scenarios in parallel with a `ThreadPoolExecutor`. The practical limit is the number of Docker containers that the host can run at once.

### Key config fields

The top-level fields are in `EvalConfig` in `staminabench/run_eval.py`:

| Field | Purpose |
|---|---|
| `agent` | One of `MINI_SWE`, `OPENCODE`, `QWEN_CODE`, `KIMI_CLI`, `VIBE`, `MOCK` |
| `benchmark` | `RESTFUL_SERVER_GEN` (single-turn), `RESTFUL_SERVER_GEN_ITERATIVE` (multi-turn), or one of the five benchmarks in [More Domains](#more-domains), such as `KERNEL_SIM_ITERATIVE` |
| `output_dir` | Where trajectories, logs and reports are written |
| `use_docker` | Run the agent inside a container. Set it to `false` for the mock agent |
| `batch_size` | Number of scenarios run in parallel (1 = sequential) |
| `quick_debug` | Reduce the run to 2 scenarios × 2 turns for smoke testing |
| `scenarios_dir` | Load pre-generated scenarios instead of generating them on the fly |

The fields of the iterative benchmark are under `restful_server_gen_iterative.*`. The main ones are:

| Field | Default | Meaning |
|---|---|---|
| `n_scenarios` | 10 | Number of independent scenarios |
| `n_turns` | 3 | Schema-evolution turns per scenario |
| `num_changes_per_turn` | 5 | Schema changes between turn N and turn N+1 |
| `attempt_limit` | 10 | Max retries within a turn before the scenario ends |
| `base_seed` | 42 | Root seed for scenario sampling |
| `enable_feedback` | True | Show test-failure details to the agent on retry |
| `test_fail_feedback_type` | `DETAILED` | One of `DETAILED`, `MEDIUM`, `MINIMAL` |
| `use_llm_sampler` | `False` | `True` samples the schemas and changes with Bedrock. `False` samples them programmatically without AWS |
| `llm_sampler_model_id` | `us.anthropic.claude-haiku-4-5-20251001-v1:0` | Bedrock model for the sampler when `use_llm_sampler=True` |
| `paper_readme_template` | `False` | `True` gives the agent the README template from the paper's experiments |
| `execute_episodes` | `None` | Indices of the scenarios to run, starting at 0, for example `"1,5,10"` |

## Output

After the run finishes, `output_dir/` contains:

```
output_dir/
├── config.yaml              # Snapshot of the resolved config
├── report.json              # Top-level summary (success_rate, average_score, per-scenario results)
├── scenario_0/
│   ├── trajectory.json      # Full agent transcript + per-step token/cost data
│   ├── agent_code/          # Snapshots of the agent's working dir per turn/attempt
│   ├── ground_truth/        # Reference Flask servers, one per turn
│   ├── test_suites/         # Generated test suites, one per turn
│   ├── schemas/             # IR YAMLs per turn
│   ├── server_logs/         # stdout/stderr from the agent's running server
│   ├── test_results/        # Raw test output per attempt
│   ├── agent_logs/step_N.txt  # Verbatim CLI step logs
│   └── changes/             # Natural-language change descriptions per turn
├── scenario_1/
└── …
```

`report.json` looks roughly like this:

```json
{
  "agent": "opencode",
  "benchmark": "restful_server_gen_iterative",
  "success_rate": 0.85,
  "average_score": 0.92,
  "num_tasks": 20,
  "results": [...],
  "trajectory_summaries": [...]
}
```

The analysis script gives per-attempt timing, an error classification and a markdown report:

```bash
uv run python -m staminabench.results_analysis.analyze_trajectories_with_attempts /path/to/results
```

## Pre-Generating Scenarios

For a sweep over several agents, generate the scenarios once and reuse them. There are two generators.

### Programmatic (no LLM calls, fast)

`RESTSpecSampler` samples the schemas. The changes come from the weighted random generator in `schema_gen/changes/generator.py`. The schemas, specs and change descriptions depend only on `base_seed`. The input values inside the generated test suites are not seeded. Two runs with the same seed therefore give the same tests with different input values.

```bash
uv run python -m staminabench.generate_scenarios --values \
    benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
    output_dir=/path/to/scenarios \
    restful_server_gen_iterative.use_llm_sampler=false \
    restful_server_gen_iterative.n_scenarios=20 \
    restful_server_gen_iterative.n_turns=100 \
    restful_server_gen_iterative.base_seed=42
```

### LLM-sampled

Each schema starts from a domain topic in `domain_topics.txt`. The LLM then names the entities, fields and actions to fit the topic. The change sampler picks the type of each change programmatically and asks the LLM to fill in the details. The default sampler model is Claude Haiku 4.5, which also generated the paper's LLM data.

```bash
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN  # use instance role

uv run python -m staminabench.generate_scenarios --values \
    benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
    output_dir=/path/to/scenarios \
    restful_server_gen_iterative.use_llm_sampler=true \
    restful_server_gen_iterative.n_scenarios=20 \
    restful_server_gen_iterative.n_turns=100 \
    restful_server_gen_iterative.num_changes_per_turn=5 \
    restful_server_gen_iterative.base_seed=42
```

To evaluate on these scenarios, pass the directory as `scenarios_dir`. The run uses the first `n_scenarios` scenarios and the first `n_turns` turns of each. The defaults are 10 and 3. Set both to match the generated data:

```bash
uv run python -m staminabench.run_eval --values \
    agent=OPENCODE \
    benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
    scenarios_dir=/path/to/scenarios \
    output_dir=/path/to/results \
    restful_server_gen_iterative.n_scenarios=20 \
    restful_server_gen_iterative.n_turns=100 \
    docker.image_name=agent-benchmarking:opencode \
    use_docker=true
```

### Pre-generated data used in the paper

The scenario datasets used for the paper's experiments are attached to the GitHub release [v0.1.0](https://github.com/amazon-science/StaminaBench/releases/tag/v0.1.0). The archives are also on Harvard Dataverse at [doi:10.7910/DVN/TODQGH](https://doi.org/10.7910/DVN/TODQGH). Download them into `data/`:

```bash
curl -L -o data/programmatic.zip https://github.com/amazon-science/StaminaBench/releases/download/v0.1.0/programmatic.zip
curl -L -o data/llm.zip https://github.com/amazon-science/StaminaBench/releases/download/v0.1.0/llm.zip
```

| File | Sampler | Scenarios × turns | Notes |
|---|---|---|---|
| `data/programmatic.zip` | Programmatic (no LLM) | 20 × 100 | `base_seed=0` |
| `data/llm.zip` | LLM-sampled | 20 × 100 | `base_seed=42`, model `us.anthropic.claude-haiku-4-5-20251001-v1:0` |

Each archive holds the schemas, specs, change descriptions and test suites of all turns. The ground-truth servers are not included. The generation config of each archive is in `data/generation_config_*.yaml`. Each archive also keeps a copy as `generation_config.yaml`.

The archives were generated in April 2026 with a pre-release version of the generator.

To compare an agent with the results in the paper, evaluate it on the archives. If you generate the scenarios yourself, they will not have the issues listed in [Known issues](#known-issues).

The README that the agent gets in its working directory describes the new behavior. To give the agent the README from the paper's experiments instead, set `restful_server_gen_iterative.paper_readme_template=true`. The example below does that.

If you read the schema files with your own code, use `load_schema_yaml` from `schema_gen/schemagen/yaml_load.py`. Some schema files in `programmatic.zip` store numbers as numpy YAML tags, which `yaml.safe_load` rejects.

Each archive unpacks into one directory, `programmatic/` or `llm/`. Point `scenarios_dir` at that directory:

```bash
unzip data/programmatic.zip -d /path/to/scenarios
uv run python -m staminabench.run_eval --values \
    agent=OPENCODE \
    benchmark=RESTFUL_SERVER_GEN_ITERATIVE \
    scenarios_dir=/path/to/scenarios/programmatic \
    output_dir=/path/to/results \
    restful_server_gen_iterative.n_scenarios=20 \
    restful_server_gen_iterative.n_turns=100 \
    restful_server_gen_iterative.attempt_limit=10 \
    restful_server_gen_iterative.paper_readme_template=true \
    opencode.model="amazon-bedrock/zai.glm-5" \
    docker.image_name=agent-benchmarking:opencode \
    use_docker=true
```

### Known issues

`llm.zip` has two issues with generated tests that unfairly fail agents' code:

- In 2 scenarios, a test sends a float such as `2000.0` to an int field. This happens when a bound of the field is a float.
- In 1 scenario, an enum field has a minimum or maximum.

We believe these issues do not change the scores significantly. The generator is now fixed, so scenarios that you generate yourself do not have them.

## More Domains

Five more iterative benchmarks ask the agent to build a simulator from a specification that changes every turn. They share the evaluation loop, the agents and the scoring with the REST benchmark.

| Benchmark | `benchmark` value | The agent simulates |
|---|---|---|
| `kernel_sim` | `KERNEL_SIM_ITERATIVE` | the process scheduler of a small operating system |
| `factory_sim` | `FACTORY_SIM_ITERATIVE` | the stations and machines of a factory |
| `elevator_sim` | `ELEVATOR_SIM_ITERATIVE` | the elevator group of a building |
| `warehouse_sim` | `WAREHOUSE_SIM_ITERATIVE` | a warehouse that receives stock, allocates it to orders and ships them |
| `router_sim` | `ROUTER_SIM_ITERATIVE` | a router that queues packets on its ports and sends them |

In turn 0 the agent finds `initial_specification.md` and a `README.md` in its working directory. It writes the simulator and a script `run_sim.sh`, which the tests call as `bash run_sim.sh <workload_file>`. A workload file lists timed commands, such as the arrival of a process or of a packet. The simulator runs the workload tick by tick and writes an event log and an end-of-run report to stdout. A test passes when this output matches the output of the turn's reference simulator on the same workload.

### Configuration and language

The fields of each benchmark are under its own key: `kernel_sim_iterative`, `factory_sim_iterative`, `elevator_sim_iterative`, `warehouse_sim_iterative` and `router_sim_iterative`. These keys have the general fields of the iterative benchmark from the table in [Key config fields](#key-config-fields), such as `n_turns`, `num_changes_per_turn` and `attempt_limit`. The fields `use_llm_sampler`, `llm_sampler_model_id` and `paper_readme_template` belong to the REST benchmark only. Each simulator benchmark has one more field, `language`.

`language` is the language that the agent must write the simulator in. The default is `C`, and `kernel_sim_iterative.language=python` asks for Python. The tests only run `run_sim.sh` and compare its output, so they work with any language. The language changes only the README and the turn messages that the agent gets. `C` and `python` have their own text in `staminabench/benchmarks/sim_languages.py`. Any other name, such as `Rust` or `Go`, gets general text, which tells the agent to build the simulator before it finishes a turn if the language needs a build. To give a language its own text, add an entry to `LANGUAGES` in that file.

The toolchain of the language must be installed in the agent's image. The two images of this repository have Python 3 and gcc. For another language, install its toolchain in the Dockerfile.

### Generating the scenarios

Each benchmark has its own generator. It writes the scenarios and then runs the suite of every turn against the ground truth of that turn, which must pass every test. The result of that check is in `validation.txt` in the output directory.

```bash
uv run python -m staminabench.benchmarks.kernel_sim.generate_dataset \
    --output-dir /path/to/kernel_sim \
    --n-scenarios 10 --n-turns 100 --num-changes-per-turn 10 --base-seed 42 --jobs 10
```

The other four generators are `factory_sim.generate_dataset`, `elevator_sim.generate_dataset`, `warehouse_sim.generate_dataset` and `router_sim.generate_dataset` under `staminabench.benchmarks`. Scenario `i` uses the seed `base_seed + i`, as in a run that generates its scenarios on the fly. `--jobs` sets the number of scenarios that are generated in parallel. The generator writes the same files for the same arguments, whatever the value of `--jobs`. Without the flags above, the generator makes 3 changes per turn and uses `base_seed` 0.

The table gives the size and the generation time of 10 scenarios of 100 turns with 10 changes per turn. The five generators ran at once on a machine with 48 cores, each with `--jobs 10`. Most of the size is in the test suites, which hold the expected output of every workload.

| Benchmark | Size | Generation time |
|---|---|---|
| `kernel_sim` | 3.5 GB | 1 h 51 min |
| `factory_sim` | 5.2 GB | 2 h 41 min |
| `elevator_sim` | 3.0 GB | 2 h 4 min |
| `warehouse_sim` | 4.1 GB | 2 h 13 min |
| `router_sim` | 6.7 GB | 1 h 53 min |

To evaluate an agent on the generated scenarios, pass the directory as `scenarios_dir`:

```bash
uv run python -m staminabench.run_eval --values \
    agent=OPENCODE \
    benchmark=KERNEL_SIM_ITERATIVE \
    scenarios_dir=/path/to/kernel_sim \
    output_dir=/path/to/results \
    kernel_sim_iterative.n_scenarios=10 \
    kernel_sim_iterative.n_turns=100 \
    kernel_sim_iterative.attempt_limit=1 \
    opencode.model="amazon-bedrock/zai.glm-5" \
    docker.image_name=agent-benchmarking:opencode \
    batch_size=5 \
    use_docker=true
```

Without `scenarios_dir`, the run generates its scenarios itself, with `kernel_sim_iterative.num_changes_per_turn` changes per turn. For a sweep over several agents, generate the scenarios once with the generator and reuse them.

## Layout

```
.
├── pyproject.toml                        # Packaging (src layout, name = staminabench)
├── configs/                              # Example YAML configs
├── tests/                                # Unit + integration tests
└── src/staminabench/                     # Importable package
    ├── run_eval.py                       # Entry point (python -m staminabench.run_eval)
    ├── generate_scenarios.py             # Pre-generate scenario data
    ├── configs.py, agent.py, benchmark.py, environment.py, user.py, utils.py
    ├── docker_environment.py             # Docker-based environment
    ├── data_structures.py, trajectory_info.py
    │
    ├── agents/                           # Agent CLI wrappers
    │   └── docker/                       # Dockerfiles and build scripts
    │
    ├── framework/                        # Benchmark orchestration
    │   ├── interfaces.py                 # SpecSampler, ChangeSampler, etc.
    │   ├── iterative_benchmark.py        # Multi-turn loop, turn evaluator
    │   ├── scenario.py                   # ScenarioStaticData, BenchmarkGenerator
    │   └── config.py                     # IterativeBenchmarkConfig
    │
    ├── benchmarks/
    │   ├── sim_languages.py              # Language rules of the simulator benchmarks
    │   ├── kernel_sim/, factory_sim/, elevator_sim/, warehouse_sim/, router_sim/
    │   │                                 # Simulator benchmarks: spec, changes, engine, test gen
    │   └── restful_server_generation/
    │       ├── iterative_benchmark.py    # Main benchmark (multi-turn)
    │       ├── benchmark.py              # Single-turn benchmark
    │       ├── rest_benchmark.py         # REST samplers, test runner, prompts
    │       ├── llm_samplers.py           # LLM-driven spec + change sampling
    │       ├── schema_gen/               # IR, change types, codegen, test gen
    │       └── templates/                # Agent README and prompt templates
    │
    └── results_analysis/                 # Scripts for analysing trajectories
```

## Tests

```bash
# Fast unit tests (no Docker)
uv run pytest tests/ --ignore=tests/test_docker_environment.py

# Full suite (requires Docker images)
uv run pytest tests/
```

## Scoring

The framework computes the scores in `staminabench/framework/iterative_benchmark.py` and `staminabench/benchmark.py`.

- A turn passes when its last attempt passes every test of the turn's suite.
- The score of a scenario is the number of passed turns divided by `n_turns + 1`. A failed turn ends the scenario. The turns after it count as not passed.
- `average_score` in `report.json` is the mean of the scenario scores.
- `success_rate` is the fraction of scenarios in which every turn passed.

`staminabench/results_analysis/analyze_trajectories_with_attempts.py` reports more statistics, such as the number of attempts per turn and the number of turns before the first failure.

---

This code is being released solely for academic and scientific reproducibility purposes, in support of the methods and findings described in the associated publication.

The code has changed since the paper. To reproduce the paper's setup, evaluate on the Dataverse archives with `paper_readme_template=true`, as described in [Pre-generated data used in the paper](#pre-generated-data-used-in-the-paper).
