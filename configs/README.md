# Configuration Files

This directory contains example configuration files for evaluation scenarios.

## Available Configs

### `openhands_restful.yaml`
- **Agent**: OpenHands
- **Benchmark**: RESTful Server Generation

```bash
python -m staminabench.run_eval --configs configs/openhands_restful.yaml
```

## Creating Your Own Config

1. Copy an existing config file
2. Modify the parameters you need
3. Run with `python -m staminabench.run_eval --configs your_config.yaml`

## Overriding Config Values

```bash
python -m staminabench.run_eval --configs configs/openhands_restful.yaml --values n_scenarios=20
```

## Valid Enum Values

### Agent Types
- `MINI_SWE` — Mini-SWE
- `OPENHANDS` — OpenHands CLI
- `OPENCODE` — OpenCode CLI
- `QWEN_CODE` — Qwen Code CLI
- `KIMI_CLI` — Kimi Code CLI
- `VIBE` — Vibe CLI
- `MOCK` — Mock (for testing)

### Benchmark Types
- `RESTFUL_SERVER_GEN` — Single-turn RESTful server generation
- `RESTFUL_SERVER_GEN_ITERATIVE` — Multi-turn iterative server evolution
