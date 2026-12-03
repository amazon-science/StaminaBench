"""`extract_cost_data` reads token counts as plain numbers or as per-model dicts.

Each agent's cache key names map to the same output fields. Missing counts read as zero.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from staminabench.results_analysis.results_processing_utils import extract_cost_data


def _cost_data(tmp_path: Path, cost: dict) -> dict:
    trajectory_file = tmp_path / "trajectory.json"
    trajectory_file.write_text(json.dumps({"summary": {"cost": cost}}))
    return extract_cost_data(trajectory_file)


EXPECTED = {
    "has_cost_data": True,
    "input_tokens": 1200,
    "output_tokens": 340,
    "cache_read_tokens": 9000,
    "cache_write_tokens": 10,
    "total_tokens": 10600,
    "total_cost": 0.012,
}


def test_opencode_counts_are_read(tmp_path):
    # OpenCodeAgent and QwenCodeAgent write these cache key names.
    cost = {
        "input_tokens": 1200,
        "output_tokens": 340,
        "reasoning_tokens": 50,
        "cache_read_tokens": 9000,
        "cache_write_tokens": 10,
        "total_tokens": 10600,
        "total_cost": 0.012,
    }
    assert _cost_data(tmp_path, cost) == EXPECTED


def test_mini_swe_agent_cache_names_are_read(tmp_path):
    cost = {
        "input_tokens": 1200,
        "output_tokens": 340,
        "cache_read_input_tokens": 9000,
        "cache_creation_input_tokens": 10,
        "total_tokens": 10600,
        "total_cost": 0.012,
    }
    assert _cost_data(tmp_path, cost) == EXPECTED


def test_per_model_counts_are_summed(tmp_path):
    cost = {
        "input_tokens": {"model-a": 1000, "model-b": 200},
        "output_tokens": {"model-a": 300, "model-b": 40},
        "cache_read_input_tokens": {"model-a": 9000},
        "cache_creation_input_tokens": {"model-a": 10},
        "total_tokens": {"model-a": 10310, "model-b": 290},
        "total_cost": 0.012,
    }
    assert _cost_data(tmp_path, cost) == EXPECTED


def test_missing_counts_read_as_zero(tmp_path):
    result = _cost_data(tmp_path, {"total_cost": 0.5})
    assert result["has_cost_data"] is True
    assert result["output_tokens"] == 0
    assert result["cache_read_tokens"] == 0
