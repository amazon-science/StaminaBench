# Configuration Files

This directory contains example configuration files for evaluation scenarios.

## Available Configs

### `opencode_restful.yaml`
- **Agent**: OpenCode
- **Benchmark**: Iterative RESTful Server Generation

```bash
python -m staminabench.run_eval --configs configs/opencode_restful.yaml
```

## Creating Your Own Config

1. Copy an existing config file
2. Modify the parameters you need
3. Run with `python -m staminabench.run_eval --configs your_config.yaml`

## Overriding Config Values

```bash
python -m staminabench.run_eval --configs configs/opencode_restful.yaml --values restful_server_gen_iterative.n_scenarios=5
```

## Valid Enum Values

### Agent Types
- `MINI_SWE` — Mini-SWE
- `OPENCODE` — OpenCode CLI
- `QWEN_CODE` — Qwen Code CLI
- `KIMI_CLI` — Kimi Code CLI
- `VIBE` — Vibe CLI
- `MOCK` — Mock (for testing)

### Benchmark Types
- `RESTFUL_SERVER_GEN` — Single-turn RESTful server generation
- `RESTFUL_SERVER_GEN_ITERATIVE` — Multi-turn iterative server evolution
- `KERNEL_SIM_ITERATIVE`, `FACTORY_SIM_ITERATIVE`, `ELEVATOR_SIM_ITERATIVE`, `WAREHOUSE_SIM_ITERATIVE`, `ROUTER_SIM_ITERATIVE` — the simulator benchmarks
