"""Shared utilities for processing benchmark results"""

import glob
import json
import os
import re
import yaml
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import Counter, defaultdict

from .error_checkers import check_all_errors, ScenarioErrors, ALL_CHECKERS, ErrorChecker


STATUS_DISPLAY = {
    "passed": "PASS",
    "tests_failed": "FAIL (tests)",
    "server_failed": "FAIL (server)",
    "no_run_script": "ERROR (no script)",
    "no_test_suite": "ERROR (no tests)",
    "no_code_found": "ERROR (no code)",
    "unknown": "UNKNOWN",
    "no_results": "ERROR (no results)",
    "incomplete_turns": "FAIL (incomplete turns)",
    "timeout": "FAIL (timeout)",
    "credential_expiry": "FAIL (credentials)",
    "fatal_error": "FAIL (fatal)",
}


def load_expected_turns(results_dir: Path) -> Optional[int]:
    """Load expected number of turns from config.yaml, falling back to trajectory.json"""
    config_file = results_dir / "config.yaml"
    if config_file.exists():
        try:
            with open(config_file, "r") as f:
                config = yaml.safe_load(f)

            if isinstance(config, dict):
                n_turns = config.get("restful_server_gen_iterative", {}).get("n_turns") or config.get("n_turns")
                if n_turns is not None:
                    return n_turns + 1
        except (yaml.YAMLError, IOError, KeyError):
            pass

    # Fallback: read total_turns from the first scenario's trajectory.json
    for scenario_dir in sorted(results_dir.iterdir()):
        trajectory_file = scenario_dir / "trajectory.json"
        if not trajectory_file.exists():
            continue
        try:
            with open(trajectory_file, "r") as f:
                trajectory = json.load(f)
            total_turns = trajectory.get("summary", {}).get("details", {}).get("total_turns")
            if total_turns is not None:
                return total_turns
        except (json.JSONDecodeError, IOError, KeyError):
            continue

    return None


def parse_turn_attempt_dir(dirname: str) -> Optional[Tuple[int, int]]:
    """Parse turn_{turn}_{attempt} directory name inside agent_code/"""
    match = re.match(r"turn_(\d+)_(\d+)", dirname)
    return (int(match.group(1)), int(match.group(2))) if match else None


def extract_scenario_number(scenario_name: str) -> int:
    """Extract scenario number from scenario name"""
    match = re.search(r"scenario_(\d+)", scenario_name)
    return int(match.group(1)) if match else -1


def find_all_turns_and_attempts(scenario_dir: Path) -> Dict[int, List[int]]:
    """Find all turns and their attempts"""
    turns_attempts = defaultdict(list)

    agent_code_dir = scenario_dir / "agent_code"
    if not agent_code_dir.exists():
        return {}

    for item in agent_code_dir.iterdir():
        if item.is_dir():
            parsed = parse_turn_attempt_dir(item.name)
            if parsed:
                turn, attempt = parsed
                turns_attempts[turn].append(attempt)

    # Sort attempts for each turn
    return {turn: sorted(attempts) for turn, attempts in turns_attempts.items()}


def count_lines_of_code(agent_code_dir: Path) -> int:
    """Count lines of code in all Python files"""
    if not agent_code_dir.exists():
        return 0

    try:
        return sum(
            len(py_file.read_text(encoding="utf-8", errors="ignore").splitlines())
            for py_file in agent_code_dir.rglob("*.py")
        )
    except Exception:
        return 0


def load_trajectory_data(scenario_dir: Path) -> Optional[List[Dict]]:
    """Load and parse trajectory.json file"""
    trajectory_file = scenario_dir / "trajectory.json"
    if not trajectory_file.exists():
        return None

    try:
        with open(trajectory_file, "r") as f:
            data = json.load(f)

        if isinstance(data, dict) and "trajectory" in data:
            return data["trajectory"]
        elif isinstance(data, list):
            return data

        return None

    except (json.JSONDecodeError, IOError):
        return None


def count_trajectory_messages(trajectory_entries: List[Dict]) -> Dict[str, int]:
    """Count messages by type from trajectory entries"""
    return Counter(
        entry["type"]
        for entry in trajectory_entries
        if isinstance(entry, dict) and "type" in entry
    )




def parse_test_results(test_output: str) -> Tuple[str, str]:
    """Parse test results from test output"""
    match = re.search(r"RESULTS: (\d+)/(\d+) tests passed", test_output)
    if not match:
        return "unknown", "Could not parse test results"

    passed, total = int(match.group(1)), int(match.group(2))

    # Extract failed test names
    failed_tests = [
        m.group(1)
        for line in test_output.split("\n")
        if (m := re.match(r"\s*✗ FAIL:\s+(.+)", line))
    ]

    status = "passed" if passed == total else "tests_failed"
    details = f"{passed}/{total} tests passed"
    if failed_tests:
        details += f", failed tests: {', '.join(failed_tests)}"

    return status, details


def extract_cost_data(trajectory_file: Path) -> Dict:
    """Extract cost and token usage data from trajectory.json

    Returns dict with keys: has_cost_data, input_tokens, output_tokens,
    cache_read_tokens, cache_write_tokens, total_tokens, total_cost
    """
    result = {
        "has_cost_data": False,
        "input_tokens": None,
        "output_tokens": None,
        "cache_read_tokens": None,
        "cache_write_tokens": None,
        "total_tokens": None,
        "total_cost": None,
    }

    if not trajectory_file.exists():
        return result

    try:
        with open(trajectory_file, "r") as f:
            full_data = json.load(f)

        summary = full_data.get("summary", {})

        cost_data = summary.get("cost", {})
        if cost_data and isinstance(cost_data, dict) and len(cost_data) > 0:
            result["has_cost_data"] = True
            result["input_tokens"] = 0
            result["output_tokens"] = 0
            result["cache_read_tokens"] = 0
            result["cache_write_tokens"] = 0
            result["total_tokens"] = 0
            result["total_cost"] = cost_data.get("total_cost", 0)

            # Aggregate across all models
            for token_type in ["input_tokens", "output_tokens", "cache_read_input_tokens",
                               "cache_creation_input_tokens", "total_tokens"]:
                token_dict = cost_data.get(token_type, {})
                if isinstance(token_dict, dict):
                    # Per-model breakdown - sum across models
                    token_sum = sum(token_dict.values())
                    if token_type == "input_tokens":
                        result["input_tokens"] = token_sum
                    elif token_type == "output_tokens":
                        result["output_tokens"] = token_sum
                    elif token_type == "cache_read_input_tokens":
                        result["cache_read_tokens"] = token_sum
                    elif token_type == "cache_creation_input_tokens":
                        result["cache_write_tokens"] = token_sum
                    elif token_type == "total_tokens":
                        result["total_tokens"] = token_sum
                elif isinstance(token_dict, (int, float)):
                    # Legacy format - single value
                    if token_type == "total_tokens":
                        result["total_tokens"] = token_dict

    except (json.JSONDecodeError, IOError):
        pass

    return result




def calculate_turns_before_first_test_failure(
    scenario_dir: Path,
    turns_attempts: Dict[int, List[int]],
    attempts_per_turn: Dict[int, int]
) -> int:
    """Calculate how many turns were completed before first test failure

    Only counts actual test failures (tests didn't pass), not server startup failures.
    Returns the turn number where first test failure occurred, or total turns if no failures.
    """
    for turn in sorted(attempts_per_turn.keys()):
        if attempts_per_turn[turn] > 1:
            # Check test_results files to see if any had test failures (not just server failures)
            for attempt in turns_attempts[turn]:
                test_results_file = scenario_dir / "test_results" / f"turn_{turn}_{attempt}.txt"
                if test_results_file.exists():
                    try:
                        content = test_results_file.read_text()
                        # Look for "RESULTS: X/Y tests passed" pattern
                        match = re.search(r"RESULTS: (\d+)/(\d+) tests passed", content)
                        if match:
                            passed = int(match.group(1))
                            total = int(match.group(2))
                            if passed < total:
                                # This attempt had test failures
                                return turn
                    except Exception:
                        pass

    # No test failures found (all turns succeeded or only had server failures)
    return len(attempts_per_turn)


def calculate_turn_times(scenario_dir: Path, turns_attempts: Dict[int, List[int]]) -> Dict[int, Optional[float]]:
    """Calculate wall time for each turn in seconds

    Time is measured from completion of previous turn to completion of current turn.
    Turn completion = modification time of last test_results/turn_{turn}_{attempt}.txt file.
    Turn 0 has no previous turn, so its time is None.
    """
    turn_times = {}
    prev_completion_time = None

    # Process turns in order
    for turn in sorted(turns_attempts.keys()):
        # Find all test result files for this turn
        turn_files = glob.glob(str(scenario_dir / "test_results" / f"turn_{turn}_*.txt"))

        if turn_files:
            # Sort by modification time (earliest to latest)
            sorted_files = sorted(turn_files, key=os.path.getmtime)
            # Last file = last attempt = turn completion time
            current_completion_time = os.path.getmtime(sorted_files[-1])

            # Calculate time for this turn
            if prev_completion_time is not None:
                turn_times[turn] = current_completion_time - prev_completion_time
            else:
                # For turn 0, we can't calculate time without a previous turn
                turn_times[turn] = None

            prev_completion_time = current_completion_time
        else:
            turn_times[turn] = None

    return turn_times


def analyze_scenario(
    scenario_dir: Path,
    expected_turns: Optional[int] = None,
    checkers: Optional[List[ErrorChecker]] = None,
) -> Dict:
    """Analyze a single scenario with attempt tracking and extensible error checking."""
    scenario_name = scenario_dir.name

    # Load trajectory data and analyze
    trajectory_entries = load_trajectory_data(scenario_dir)
    message_counts = count_trajectory_messages(trajectory_entries) if trajectory_entries else {}

    # Run all error checkers
    scenario_errors = check_all_errors(scenario_dir, checkers)

    # Backward-compatible boolean flags (only fatal occurrences count as failures)
    context_failure = scenario_errors.has_fatal_error("context_overflow")
    output_length_failure = scenario_errors.has_fatal_error("output_length_exceeded")
    timeout_failure = scenario_errors.has_fatal_error("timeout")
    credential_failure = scenario_errors.has_fatal_error("credential_expiry")

    # Extract cost and token usage data
    cost_data = extract_cost_data(scenario_dir / "trajectory.json")

    # Find all turns and attempts
    turns_attempts = find_all_turns_and_attempts(scenario_dir)

    # Handle case with no agent code
    if not turns_attempts:
        return _build_result(
            scenario_name=scenario_name,
            turns_completed=0,
            attempts_per_turn={},
            total_attempts=0,
            max_attempts=0,
            avg_attempts=0.0,
            last_turn_attempts=0,
            turns_before_first_failure=0,
            last_turn_status="no_code_found",
            details="No agent_code/turn_*_* directories found",
            message_counts=message_counts,
            lines_of_code=0,
            context_failure=context_failure,
            output_length_failure=output_length_failure,
            timeout_failure=timeout_failure,
            credential_failure=credential_failure,
            incomplete_turns=not (context_failure or output_length_failure or timeout_failure or credential_failure),
            expected_turns=expected_turns,
            cost_data=cost_data,
            turn_times={},
            total_time=None,
            avg_time_per_turn=None,
            errors=scenario_errors,
        )

    # Calculate attempt statistics
    max_turn = max(turns_attempts.keys())
    max_attempt = max(turns_attempts[max_turn])
    attempts_per_turn = {turn: len(attempts) for turn, attempts in turns_attempts.items()}
    total_attempts = sum(attempts_per_turn.values())
    turns_completed = max_turn + 1

    # Calculate turns before first test failure
    turns_before_first_failure = calculate_turns_before_first_test_failure(
        scenario_dir, turns_attempts, attempts_per_turn
    )

    # Calculate wall time per turn
    turn_times = calculate_turn_times(scenario_dir, turns_attempts)
    valid_times = [t for t in turn_times.values() if t is not None]
    total_time = sum(valid_times) if valid_times else None
    avg_time_per_turn = (total_time / len(valid_times)) if valid_times else None

    # Count lines of code in final attempt
    agent_code_dir = scenario_dir / "agent_code" / f"turn_{max_turn}_{max_attempt}"
    lines_of_code = count_lines_of_code(agent_code_dir)

    # Read and parse test results from final attempt
    test_results_file = scenario_dir / "test_results" / f"turn_{max_turn}_{max_attempt}.txt"
    if test_results_file.exists():
        status, details = parse_test_results(test_results_file.read_text())
    else:
        status, details = "no_results", "No test results file found"

    # Check for incomplete turns (didn't reach expected number)
    incomplete_turns = (
        expected_turns is not None
        and turns_completed != expected_turns
        and not context_failure
        and not output_length_failure
        and not timeout_failure
        and not credential_failure
    )

    # Override status for special failure cases (priority order)
    if credential_failure and scenario_errors.get("credential_expiry").fatal:
        status = "credential_expiry"
        details = f"AWS credentials expired (completed {turns_completed} turns)"
    elif timeout_failure:
        status = "timeout"
        details = f"Command timeout (completed {turns_completed} turns)"
    elif incomplete_turns and status == "passed":
        status = "incomplete_turns"
        details = f"{details} (completed {turns_completed}/{expected_turns} turns)"

    return _build_result(
        scenario_name=scenario_name,
        turns_completed=turns_completed,
        attempts_per_turn=attempts_per_turn,
        total_attempts=total_attempts,
        max_attempts=max(attempts_per_turn.values()),
        avg_attempts=total_attempts / len(attempts_per_turn),
        last_turn_attempts=attempts_per_turn[max_turn],
        turns_before_first_failure=turns_before_first_failure,
        last_turn_status=status,
        details=details,
        message_counts=message_counts,
        lines_of_code=lines_of_code,
        context_failure=context_failure,
        output_length_failure=output_length_failure,
        timeout_failure=timeout_failure,
        credential_failure=credential_failure,
        incomplete_turns=incomplete_turns,
        expected_turns=expected_turns,
        cost_data=cost_data,
        turn_times=turn_times,
        total_time=total_time,
        avg_time_per_turn=avg_time_per_turn,
        errors=scenario_errors,
    )


def _build_result(
    *,
    scenario_name: str,
    turns_completed: int,
    attempts_per_turn: Dict,
    total_attempts: int,
    max_attempts: int,
    avg_attempts: float,
    last_turn_attempts: int,
    turns_before_first_failure: int,
    last_turn_status: str,
    details: str,
    message_counts: Dict,
    lines_of_code: int,
    context_failure: bool,
    output_length_failure: bool,
    timeout_failure: bool,
    credential_failure: bool,
    incomplete_turns: bool,
    expected_turns: Optional[int],
    cost_data: Dict,
    turn_times: Dict,
    total_time: Optional[float],
    avg_time_per_turn: Optional[float],
    errors: ScenarioErrors,
) -> Dict:
    return {
        "scenario_name": scenario_name,
        "turns_completed": turns_completed,
        "attempts_per_turn": attempts_per_turn,
        "total_attempts": total_attempts,
        "max_attempts": max_attempts,
        "avg_attempts": avg_attempts,
        "last_turn_attempts": last_turn_attempts,
        "turns_before_first_failure": turns_before_first_failure,
        "last_turn_status": last_turn_status,
        "details": details,
        "message_counts": message_counts,
        "lines_of_code": lines_of_code,
        "context_failure": context_failure,
        "output_length_failure": output_length_failure,
        "timeout_failure": timeout_failure,
        "credential_failure": credential_failure,
        "incomplete_turns": incomplete_turns,
        "expected_turns": expected_turns,
        "has_cost_data": cost_data["has_cost_data"],
        "total_tokens": cost_data["total_tokens"],
        "total_cost": cost_data["total_cost"],
        "input_tokens": cost_data["input_tokens"],
        "output_tokens": cost_data["output_tokens"],
        "cache_read_tokens": cost_data["cache_read_tokens"],
        "cache_write_tokens": cost_data["cache_write_tokens"],
        "turn_times": turn_times,
        "total_time": total_time,
        "avg_time_per_turn": avg_time_per_turn,
        "errors": errors,
    }


def compute_summary(results: List[Dict]) -> dict:
    """Compute aggregate metrics from per-scenario results. Returns a structured dict.

    This is the canonical computation used by both the markdown report and JSON output.
    """
    if not results:
        return {
            "pass_count": 0,
            "pass_total": 0,
            "pass_rate": 0,
            "pass_rate_display": "0/0",
            "avg_turns_completed": 0,
            "avg_total_attempts": 0,
            "avg_attempts_per_turn": 0,
            "avg_turns_before_first_failure": 0,
            "max_attempts_any_scenario": 0,
            "avg_lines_of_code": 0,
            "categories": {},
            "cost": {"has_cost_data": False},
        }

    import pandas as pd

    categories = categorize_scenarios(results)
    df = pd.DataFrame(results)
    total_scenarios = len(results)
    passed_count = len(categories.get("passed", []))

    summary = {
        "pass_count": passed_count,
        "pass_total": total_scenarios,
        "pass_rate": passed_count / total_scenarios if total_scenarios else 0,
        "pass_rate_display": f"{passed_count}/{total_scenarios} ({passed_count / total_scenarios * 100:.1f}%)" if total_scenarios else "0/0",
        "avg_turns_completed": float(df["turns_completed"].mean()),
        "avg_total_attempts": float(df["total_attempts"].mean()),
        "avg_attempts_per_turn": float(df["avg_attempts"].mean()),
        "avg_turns_before_first_failure": float(df["turns_before_first_failure"].mean()),
        "max_attempts_any_scenario": int(df["max_attempts"].max()),
        "avg_assistant_steps": float(df["message_counts"].apply(lambda x: x.get("assistant", 0)).mean()),
        "avg_lines_of_code": float(df["lines_of_code"].mean()),
        "categories": {k: sorted(v) for k, v in categories.items()},
    }

    # Cost aggregation
    results_with_cost = [r for r in results if r.get("has_cost_data", False)]
    if results_with_cost:
        total_input_tokens = sum(r.get("input_tokens", 0) for r in results_with_cost)
        total_output_tokens = sum(r.get("output_tokens", 0) for r in results_with_cost)
        total_cache_read_tokens = sum(r.get("cache_read_tokens", 0) for r in results_with_cost)
        total_cache_write_tokens = sum(r.get("cache_write_tokens", 0) for r in results_with_cost)
        total_cost = sum(r.get("total_cost", 0) for r in results_with_cost)
        total_tokens = sum(r.get("total_tokens", 0) for r in results_with_cost)
        total_turns_with_cost = sum(r["turns_completed"] for r in results_with_cost if r["turns_completed"] > 0)

        avg_cost_per_turn = total_cost / total_turns_with_cost if total_turns_with_cost else 0

        # Time stats
        time_stats = {}
        results_with_time = [r for r in results if r.get("avg_time_per_turn") is not None]
        if results_with_time:
            all_turn_times = []
            for r in results_with_time:
                turn_times = r.get("turn_times", {})
                all_turn_times.extend([t for t in turn_times.values() if t is not None])
            if all_turn_times:
                sorted_times = sorted(all_turn_times)
                p95_idx = int(len(sorted_times) * 0.95)
                time_stats = {
                    "avg_time_per_turn": sum(all_turn_times) / len(all_turn_times),
                    "median_time_per_turn": sorted_times[len(sorted_times) // 2],
                    "p95_time_per_turn": sorted_times[p95_idx] if p95_idx < len(sorted_times) else sorted_times[-1],
                }
            total_time_all = sum(r.get("total_time", 0) for r in results_with_time if r.get("total_time") is not None)
            time_stats["total_time"] = total_time_all

        summary["cost"] = {
            "has_cost_data": True,
            "num_scenarios_with_cost": len(results_with_cost),
            "num_scenarios_without_cost": len(results) - len(results_with_cost),
            "avg_input_per_turn": total_input_tokens / total_turns_with_cost if total_turns_with_cost else 0,
            "avg_output_per_turn": total_output_tokens / total_turns_with_cost if total_turns_with_cost else 0,
            "avg_cache_read_per_turn": total_cache_read_tokens / total_turns_with_cost if total_turns_with_cost else 0,
            "avg_cache_write_per_turn": total_cache_write_tokens / total_turns_with_cost if total_turns_with_cost else 0,
            "avg_cost_per_turn": avg_cost_per_turn,
            "avg_cost_per_turn_display": f"${avg_cost_per_turn:.2f}",
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_cache_read_tokens": total_cache_read_tokens,
            "total_cache_write_tokens": total_cache_write_tokens,
            "total_tokens": total_tokens,
            "total_cost": total_cost,
            **time_stats,
        }
    else:
        # No cost data — still compute time stats if available
        time_stats = {}
        results_with_time = [r for r in results if r.get("avg_time_per_turn") is not None]
        if results_with_time:
            all_turn_times = []
            for r in results_with_time:
                turn_times = r.get("turn_times", {})
                all_turn_times.extend([t for t in turn_times.values() if t is not None])
            if all_turn_times:
                sorted_times = sorted(all_turn_times)
                p95_idx = int(len(sorted_times) * 0.95)
                time_stats = {
                    "avg_time_per_turn": sum(all_turn_times) / len(all_turn_times),
                    "median_time_per_turn": sorted_times[len(sorted_times) // 2],
                    "p95_time_per_turn": sorted_times[p95_idx] if p95_idx < len(sorted_times) else sorted_times[-1],
                }
            total_time_all = sum(r.get("total_time", 0) for r in results_with_time if r.get("total_time") is not None)
            time_stats["total_time"] = total_time_all

        summary["cost"] = {"has_cost_data": False, **time_stats}

    return summary


def sanitize_for_json(results: List[Dict]) -> List[Dict]:
    """Sanitize per-scenario results for JSON serialization."""
    sanitized = []
    for r in results:
        clean = {}
        for k, v in r.items():
            if k in ("turn_times", "attempts_per_turn") and isinstance(v, dict):
                clean[k] = {str(key): val for key, val in v.items()}
            elif k == "message_counts" and isinstance(v, (Counter, dict)):
                clean[k] = dict(v)
            elif isinstance(v, ScenarioErrors):
                clean[k] = v.to_dict()
            else:
                clean[k] = v
        sanitized.append(clean)
    return sanitized


def categorize_scenarios(results: List[Dict]) -> Dict[str, List[int]]:
    """Categorize scenarios by status and extract scenario numbers.

    Priority: credential > context > output_length > timeout > status-based.
    """
    categories = defaultdict(list)

    for r in results:
        scenario_num = extract_scenario_number(r["scenario_name"])

        if r.get("credential_failure"):
            categories["credential_failure"].append(scenario_num)
        elif r.get("context_failure"):
            categories["context_failure"].append(scenario_num)
        elif r.get("output_length_failure"):
            categories["output_length_failure"].append(scenario_num)
        elif r.get("timeout_failure"):
            categories["timeout_failure"].append(scenario_num)
        else:
            status = r["last_turn_status"]
            category_map = {
                "passed": "passed",
                "tests_failed": "test_failed",
                "server_failed": "server_failed",
                "incomplete_turns": "incomplete_turns",
                "credential_expiry": "credential_failure",
                "fatal_error": "fatal_error",
            }
            categories[category_map.get(status, "other_failures")].append(scenario_num)

    return categories


def format_status_display(result: Dict) -> str:
    """Format status for display"""
    if result.get("credential_failure"):
        return "FAIL (credentials)"
    if result.get("context_failure"):
        return "FAIL (context)"
    if result.get("output_length_failure"):
        return "FAIL (output length)"
    if result.get("timeout_failure"):
        return "FAIL (timeout)"

    return STATUS_DISPLAY.get(result["last_turn_status"], result["last_turn_status"].upper())


def get_scenario_dirs(results_dir: Path) -> List[Path]:
    """Get all scenario directories sorted by scenario number"""
    return sorted(
        [d for d in results_dir.iterdir() if d.is_dir() and d.name.startswith("scenario_")],
        key=lambda d: extract_scenario_number(d.name),
    )
