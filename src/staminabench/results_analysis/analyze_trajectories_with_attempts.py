#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analyze iterative benchmark trajectories with attempt tracking and generate summary report"""

import argparse
import re
from pathlib import Path
from typing import Dict, List
from collections import Counter
import pandas as pd

from .results_processing_utils import (
    load_expected_turns,
    extract_scenario_number,
    analyze_scenario,
    categorize_scenarios,
    compute_summary,
    sanitize_for_json,
    format_status_display,
    get_scenario_dirs,
)
from .error_checkers import ScenarioErrors, build_checkers


def generate_markdown_table(results: List[Dict], include_details: bool = True) -> str:
    """Generate markdown table from analysis results using pandas"""
    # Collect all message types
    all_message_types = sorted(
        set(
            msg_type
            for result in results
            for msg_type in result.get("message_counts", {}).keys()
        )
    )

    # Build DataFrame
    table_data = []
    for result in results:
        message_counts = result.get("message_counts", {})

        # Handle cost data display
        if result.get("has_cost_data", False):
            total_tokens_display = f"{result.get('total_tokens', 0):,}"
            total_cost_display = f"${result.get('total_cost', 0):.2f}"
        else:
            total_tokens_display = "not found"
            total_cost_display = "not found"

        # Handle time display
        if result.get("total_time") is not None:
            total_time_display = f"{result.get('total_time', 0):.1f}s"
        else:
            total_time_display = "not found"

        # Build compact issues string from detected errors
        issues_parts = []
        errors: ScenarioErrors = result.get("errors")
        if errors:
            for r in errors.results:
                if r.detected:
                    label = r.error_type
                    if r.error_type == "fatal_error":
                        category = r.details.get("category", "unknown")
                        label = f"fatal:{category}"
                    elif r.error_type == "cli_retries_exhausted":
                        label = "cli_exhausted"
                    elif r.error_type == "last_action":
                        dangerous = r.details.get("dangerous_commands", [])
                        if dangerous:
                            label = f"dangerous:{','.join(dangerous)}"
                        else:
                            continue
                    elif r.error_type == "step_exit_codes":
                        steps = r.details.get("steps", [])
                        fatal_step = next((s for s in reversed(steps) if s["all_failed"]), None)
                        if fatal_step:
                            parts = [f"{code}x{cnt}" for code, cnt in sorted(fatal_step["code_counts"].items()) if code != 0]
                            label = f"exit({','.join(parts)})"
                        else:
                            label = f"exit_codes"
                    if r.count > 1:
                        label += f"({r.count})"
                    if r.fatal:
                        label += "!"
                    issues_parts.append(label)

        row = {
            "Scenario": result["scenario_name"],
            "Turns": result["turns_completed"],
            "Total Attempts": result["total_attempts"],
            "Max Attempts": result["max_attempts"],
            "Avg Att": f"{result['avg_attempts']:.1f}",
            "Last Attempts": result["last_turn_attempts"],
            "First Fail": result.get("turns_before_first_failure", "N/A"),
            "Total Tokens": total_tokens_display,
            "Cost": total_cost_display,
            "Time": total_time_display,
            "Status": format_status_display(result),
            "Issues": ", ".join(issues_parts) if issues_parts else "",
            **{msg_type.capitalize(): message_counts.get(msg_type, 0) for msg_type in all_message_types},
            "Lines of Code": result.get("lines_of_code", 0),
        }
        if include_details:
            row["Details"] = result["details"].replace("\n", " ")
        else:
            for col in ("Total Attempts", "Max Attempts", "Total Tokens", "Lines of Code"):
                row.pop(col)
        table_data.append(row)

    df = pd.DataFrame(table_data)
    return f"# Trajectory Analysis Report (With Attempts)\n\n{df.to_markdown(index=False)}"


def generate_summary_statistics(results: List[Dict]) -> str:
    """Generate summary statistics section"""
    if not results:
        return "## Summary Statistics\n\n- **Total Scenarios**: 0"

    df = pd.DataFrame(results)
    total_scenarios = len(results)
    categories = categorize_scenarios(results)

    lines = [
        "## Summary Statistics\n",
        f"- **Total Scenarios**: {total_scenarios}",
    ]

    # Passed scenarios
    passed_count = len(categories.get("passed", []))
    lines.append(f"- **Passed**: {passed_count} ({passed_count / total_scenarios * 100:.1f}%)")
    if categories.get("passed"):
        lines.append(f"  - Scenarios: {', '.join(map(str, sorted(categories['passed'])))}")

    # Failure categories
    for category_name, display_name in [
        ("test_failed", "Tests Failed"),
        ("server_failed", "Server Failed"),
        ("incomplete_turns", "Incomplete Turns"),
        ("credential_failure", "Credential Failures"),
        ("context_failure", "Context Length Failures"),
        ("output_length_failure", "Output Length Failures"),
        ("timeout_failure", "Timeout Failures"),
        ("fatal_error", "Fatal Errors"),
        ("other_failures", "Other Issues"),
    ]:
        scenario_list = categories.get(category_name, [])
        lines.append(f"- **{display_name}**: {len(scenario_list)}")
        if scenario_list:
            lines.append(f"  - Scenarios: {', '.join(map(str, sorted(scenario_list)))}")

    # Statistics using pandas
    lines.extend([
        f"\n- **Average Turns Completed**: {df['turns_completed'].mean():.1f}",
        f"- **Average Total Attempts**: {df['total_attempts'].mean():.1f}",
        f"- **Average Attempts Per Turn**: {df['avg_attempts'].mean():.2f}",
        f"- **Average Turns Before First Failure**: {df['turns_before_first_failure'].mean():.2f}",
    ])

    # Passed vs failed scenarios
    passed_mask = (
        (df["last_turn_status"] == "passed")
        & ~df["context_failure"]
        & ~df["output_length_failure"]
        & ~df["timeout_failure"]
        & ~df["credential_failure"]
        & ~df["incomplete_turns"]
    )

    if passed_mask.any():
        lines.append(f"  - **Passed scenarios**: {df.loc[passed_mask, 'avg_attempts'].mean():.2f}")
    else:
        lines.append("  - **Passed scenarios**: N/A")

    if (~passed_mask).any():
        lines.append(f"  - **Failed scenarios**: {df.loc[~passed_mask, 'avg_attempts'].mean():.2f}")
    else:
        lines.append("  - **Failed scenarios**: N/A")

    lines.extend([
        f"- **Max Attempts (any scenario)**: {df['max_attempts'].max()}",
        f"- **Average Assistant Steps**: {df['message_counts'].apply(lambda x: x.get('assistant', 0)).mean():.1f}",
        f"- **Average Lines of Code**: {df['lines_of_code'].mean():.1f}",
    ])

    return "\n".join(lines)


def generate_cost_statistics(results: List[Dict]) -> str:
    """Generate cost, token usage, and time statistics section"""
    # Filter to only include results with cost data
    results_with_cost = [r for r in results if r.get("has_cost_data", False)]

    lines = [
        "## Token Usage, Cost, and Time Statistics\n",
    ]

    if results_with_cost:
        # Aggregate only from scenarios with cost data
        total_input_tokens_all = sum(r.get("input_tokens", 0) for r in results_with_cost)
        total_output_tokens_all = sum(r.get("output_tokens", 0) for r in results_with_cost)
        total_cache_read_tokens_all = sum(r.get("cache_read_tokens", 0) for r in results_with_cost)
        total_cache_write_tokens_all = sum(r.get("cache_write_tokens", 0) for r in results_with_cost)
        total_cost_all = sum(r.get("total_cost", 0) for r in results_with_cost)
        total_tokens_all = sum(r.get("total_tokens", 0) for r in results_with_cost)

        # Calculate total turns across scenarios WITH cost data for per-turn averages
        total_turns_with_cost = sum(
            r["turns_completed"] for r in results_with_cost if r["turns_completed"] > 0
        )

        # Per-turn averages (only for scenarios with cost data)
        avg_input_per_turn = total_input_tokens_all / total_turns_with_cost if total_turns_with_cost > 0 else 0
        avg_output_per_turn = total_output_tokens_all / total_turns_with_cost if total_turns_with_cost > 0 else 0
        avg_cache_read_per_turn = total_cache_read_tokens_all / total_turns_with_cost if total_turns_with_cost > 0 else 0
        avg_cache_write_per_turn = total_cache_write_tokens_all / total_turns_with_cost if total_turns_with_cost > 0 else 0
        avg_cost_per_turn = total_cost_all / total_turns_with_cost if total_turns_with_cost > 0 else 0

        num_scenarios_with_cost = len(results_with_cost)
        num_scenarios_without_cost = len(results) - num_scenarios_with_cost

        lines.append(f"**Note:** Cost data available for {num_scenarios_with_cost}/{len(results)} scenarios.")
        if num_scenarios_without_cost > 0:
            lines.append(f"({num_scenarios_without_cost} scenarios marked as 'not found' are excluded from averages/totals)")
        lines.extend([
            "",
            "**Average Per Turn:**",
            f"- Avg Input Tokens: {avg_input_per_turn:,.1f}",
            f"- Avg Output Tokens: {avg_output_per_turn:,.1f}",
            f"- Avg Cache Read Tokens: {avg_cache_read_per_turn:,.1f}",
            f"- Avg Cache Write Tokens: {avg_cache_write_per_turn:,.1f}",
            f"- Avg Cost Per Turn: ${avg_cost_per_turn:.4f}",
        ])

        # Add time statistics
        results_with_time = [r for r in results if r.get("avg_time_per_turn") is not None]
        if results_with_time:
            # Calculate average time per turn across all scenarios
            all_turn_times = []
            for r in results_with_time:
                turn_times = r.get("turn_times", {})
                all_turn_times.extend([t for t in turn_times.values() if t is not None])

            if all_turn_times:
                avg_time_per_turn = sum(all_turn_times) / len(all_turn_times)
                median_time_per_turn = sorted(all_turn_times)[len(all_turn_times) // 2]
                p95_idx = int(len(all_turn_times) * 0.95)
                p95_time_per_turn = sorted(all_turn_times)[p95_idx] if p95_idx < len(all_turn_times) else all_turn_times[-1]

                lines.extend([
                    f"- Avg Time Per Turn: {avg_time_per_turn:.1f}s",
                    f"- Median Time Per Turn: {median_time_per_turn:.1f}s",
                    f"- P95 Time Per Turn: {p95_time_per_turn:.1f}s",
                ])

        lines.extend([
            "",
            "**Totals Across All Episodes:**",
            f"- Total Input Tokens: {total_input_tokens_all:,}",
            f"- Total Output Tokens: {total_output_tokens_all:,}",
            f"- Total Cache Read Tokens: {total_cache_read_tokens_all:,}",
            f"- Total Cache Write Tokens: {total_cache_write_tokens_all:,}",
            f"- Total Tokens: {total_tokens_all:,}",
            f"- Total Cost: ${total_cost_all:.4f}",
        ])

        # Add total time
        results_with_time = [r for r in results if r.get("total_time") is not None]
        if results_with_time:
            total_time_all = sum(r.get("total_time", 0) for r in results_with_time)
            lines.append(f"- Total Time: {total_time_all:.1f}s ({total_time_all / 60:.1f} min)")
    else:
        lines.append("**No cost data available for any scenarios.**")

    # Show time statistics even if no cost data
    if not results_with_cost:
        results_with_time = [r for r in results if r.get("avg_time_per_turn") is not None]
        if results_with_time:
            lines.extend(["", "**Time Statistics:**", ""])

            # Calculate average time per turn across all scenarios
            all_turn_times = []
            for r in results_with_time:
                turn_times = r.get("turn_times", {})
                all_turn_times.extend([t for t in turn_times.values() if t is not None])

            if all_turn_times:
                avg_time_per_turn = sum(all_turn_times) / len(all_turn_times)
                median_time_per_turn = sorted(all_turn_times)[len(all_turn_times) // 2]
                p95_idx = int(len(all_turn_times) * 0.95)
                p95_time_per_turn = sorted(all_turn_times)[p95_idx] if p95_idx < len(all_turn_times) else all_turn_times[-1]

                lines.extend([
                    "**Average Per Turn:**",
                    f"- Avg Time Per Turn: {avg_time_per_turn:.1f}s",
                    f"- Median Time Per Turn: {median_time_per_turn:.1f}s",
                    f"- P95 Time Per Turn: {p95_time_per_turn:.1f}s",
                    "",
                ])

            # Add total time
            total_time_all = sum(r.get("total_time", 0) for r in results_with_time)
            lines.extend([
                "**Totals Across All Episodes:**",
                f"- Total Time: {total_time_all:.1f}s ({total_time_all / 60:.1f} min)",
            ])

    return "\n".join(lines)


def generate_attempt_distribution(results: List[Dict]) -> str:
    """Generate attempt distribution section"""
    # Count attempts across all turns
    attempt_counts = Counter(
        num_attempts
        for result in results
        for num_attempts in result.get("attempts_per_turn", {}).values()
    )

    lines = [
        "## Attempt Distribution\n",
        "Distribution of attempts across all turns in all scenarios:",
    ]

    for num_attempts in sorted(attempt_counts.keys()):
        lines.append(f"- **{num_attempts} attempt(s)**: {attempt_counts[num_attempts]} turn(s)")

    return "\n".join(lines)


def parse_episodes(episodes_str: str) -> set:
    """Parse episodes specification into set of episode numbers

    Supports formats:
    - Ranges: "0-10" -> {0, 1, 2, ..., 10}
    - Individual: "1,2,3" -> {1, 2, 3}
    - Mixed: "1,2,4-8,20" -> {1, 2, 4, 5, 6, 7, 8, 20}
    """
    episodes = set()

    for part in episodes_str.split(','):
        part = part.strip()
        if '-' in part:
            # Parse range
            start_str, end_str = part.split('-', 1)
            start = int(start_str.strip())
            end = int(end_str.strip())
            episodes.update(range(start, end + 1))
        else:
            # Parse single number
            episodes.add(int(part))

    return episodes


def generate_error_summary(results: List[Dict]) -> str:
    """Generate error detection summary from all checkers."""
    # Aggregate: error_type -> list of (scenario_num, count, details)
    by_type: Dict[str, list] = {}
    for result in results:
        scenario_num = extract_scenario_number(result["scenario_name"])
        errors: ScenarioErrors = result.get("errors")
        if not errors:
            continue
        for r in errors.results:
            if not r.detected:
                continue
            by_type.setdefault(r.error_type, []).append({
                "scenario": scenario_num,
                "count": r.count,
                "fatal": r.fatal,
                "details": r.details,
            })

    if not by_type:
        return ""

    lines = ["## Detected Issues\n"]

    for error_type, occurrences in sorted(by_type.items()):
        total_count = sum(o["count"] for o in occurrences)
        scenario_nums = sorted(o["scenario"] for o in occurrences)
        fatal_count = sum(1 for o in occurrences if o["fatal"])

        header = f"- **{error_type}**: {len(occurrences)} scenario(s), {total_count} occurrence(s)"
        if fatal_count:
            header += f" ({fatal_count} fatal)"
        lines.append(header)
        lines.append(f"  - Scenarios: {', '.join(map(str, scenario_nums))}")

        # Type-specific detail summaries
        if error_type == "agent_stuck":
            all_types: Dict[str, int] = {}
            for o in occurrences:
                for k, v in o["details"].get("stuck_types", {}).items():
                    all_types[k] = all_types.get(k, 0) + v
            if all_types:
                parts = [f"{k}: {v}" for k, v in sorted(all_types.items(), key=lambda x: -x[1])]
                lines.append(f"  - Types: {', '.join(parts)}")

        elif error_type == "api_error":
            all_errors: Dict[str, int] = {}
            for o in occurrences:
                for k, v in o["details"].get("error_counts", {}).items():
                    all_errors[k] = all_errors.get(k, 0) + v
            if all_errors:
                parts = [f"{k}: {v}" for k, v in sorted(all_errors.items(), key=lambda x: -x[1])]
                lines.append(f"  - Breakdown: {', '.join(parts)}")

        elif error_type == "context_overflow":
            fatal_scenarios = [o["scenario"] for o in occurrences if o["fatal"]]
            recovered_scenarios = [o["scenario"] for o in occurrences if not o["fatal"]]
            if fatal_scenarios:
                lines.append(f"  - Fatal: {', '.join(map(str, fatal_scenarios))}")
            if recovered_scenarios:
                lines.append(f"  - Recovered: {', '.join(map(str, recovered_scenarios))}")

        elif error_type in ("disk_full", "arg_list_too_long"):
            for o in occurrences:
                first = o["details"].get("first_turn")
                turns = o["details"].get("affected_turns", [])
                if first is not None:
                    lines.append(f"  - Scenario {o['scenario']}: first hit at turn {first} ({len(turns)} turn(s) affected)")

        elif error_type == "exception_catch_error":
            totals: Dict[str, int] = {}
            for o in occurrences:
                for exc_type, cnt in o["details"].get("exception_types", {}).items():
                    totals[exc_type] = totals.get(exc_type, 0) + cnt
            for exc_type, cnt in sorted(totals.items(), key=lambda x: -x[1]):
                lines.append(f"  - {exc_type}: {cnt}")

        elif error_type == "miniswe_exit":
            totals: Dict[str, int] = {}
            for o in occurrences:
                for reason, cnt in o["details"].get("reason_counts", {}).items():
                    totals[reason] = totals.get(reason, 0) + cnt
            for reason, cnt in sorted(totals.items(), key=lambda x: -x[1]):
                lines.append(f"  - {reason}: {cnt}")

        elif error_type == "tool_call_during_summary":
            totals: Dict[str, int] = {}
            for o in occurrences:
                for tool, cnt in o["details"].get("tool_counts", {}).items():
                    totals[tool] = totals.get(tool, 0) + cnt
            for tool, cnt in sorted(totals.items(), key=lambda x: -x[1]):
                lines.append(f"  - {tool}: {cnt}")

        elif error_type in ("llm_backend_error", "llm_bad_request"):
            totals: Dict[str, int] = {}
            for o in occurrences:
                for reason, cnt in o["details"].get("reason_counts", {}).items():
                    totals[reason] = totals.get(reason, 0) + cnt
            for reason, cnt in sorted(totals.items(), key=lambda x: -x[1]):
                lines.append(f"  - {reason}: {cnt}")

        elif error_type == "fatal_error":
            categories: Dict[str, list] = {}
            for o in occurrences:
                cat = o["details"].get("category", "unknown")
                categories.setdefault(cat, []).append(o["scenario"])
            for cat, scenarios in sorted(categories.items()):
                lines.append(f"  - {cat}: scenarios {', '.join(map(str, scenarios))}")

        elif error_type == "step_exit_codes":
            code_totals: Dict[int, int] = {}
            all_failed_count = 0
            for o in occurrences:
                for s in o["details"].get("steps", []):
                    if s["all_failed"]:
                        all_failed_count += 1
                    for code_str, cnt in s["code_counts"].items():
                        code = int(code_str)
                        if code != 0:
                            code_totals[code] = code_totals.get(code, 0) + cnt
            parts = [f"{code}: {cnt}" for code, cnt in sorted(code_totals.items(), key=lambda x: -x[1])]
            lines.append(f"  - Codes: {', '.join(parts)}")
            if all_failed_count:
                lines.append(f"  - Steps with all retries failed: {all_failed_count}")

        elif error_type == "cli_retries_exhausted":
            all_errors: Dict[str, list] = {}
            for o in occurrences:
                for msg in o["details"].get("error_messages", []):
                    all_errors.setdefault(msg[:80], []).append(o["scenario"])
            for msg, scenarios in sorted(all_errors.items()):
                lines.append(f"  - `{msg}`: scenarios {', '.join(map(str, scenarios))}")

        elif error_type == "agent_error":
            all_tools: Dict[str, int] = {}
            for o in occurrences:
                for tool, cnt in o["details"].get("tool_counts", {}).items():
                    all_tools[tool] = all_tools.get(tool, 0) + cnt
            parts = [f"{k}: {v}" for k, v in sorted(all_tools.items(), key=lambda x: -x[1])]
            lines.append(f"  - Tools: {', '.join(parts)}")

        elif error_type == "conversation_error":
            all_codes: Dict[str, int] = {}
            for o in occurrences:
                for code, cnt in o["details"].get("code_counts", {}).items():
                    all_codes[code] = all_codes.get(code, 0) + cnt
            parts = [f"{k}: {v}" for k, v in sorted(all_codes.items(), key=lambda x: -x[1])]
            lines.append(f"  - Codes: {', '.join(parts)}")

        elif error_type == "last_action":
            action_kinds: Dict[str, int] = {}
            dangerous_counts: Dict[str, int] = {}
            for o in occurrences:
                ak = o["details"].get("action_kind", "unknown")
                action_kinds[ak] = action_kinds.get(ak, 0) + 1
                for d in o["details"].get("dangerous_commands", []):
                    dangerous_counts[d] = dangerous_counts.get(d, 0) + 1
            parts = [f"{k}: {v}" for k, v in sorted(action_kinds.items(), key=lambda x: -x[1])]
            lines.append(f"  - Action kinds: {', '.join(parts)}")
            if dangerous_counts:
                parts = [f"{k}: {v}" for k, v in sorted(dangerous_counts.items(), key=lambda x: -x[1])]
                lines.append(f"  - Dangerous commands: {', '.join(parts)}")

        elif error_type == "unparseable_test_results":
            all_turns: Dict[int, int] = {}
            for o in occurrences:
                for t, c in o["details"].get("per_turn", {}).items():
                    all_turns[t] = all_turns.get(t, 0) + c
            if all_turns:
                parts = [f"turn {t}" for t in sorted(all_turns.keys())[:10]]
                lines.append(f"  - Turns: {', '.join(parts)}")

    return "\n".join(lines)


def generate_per_scenario_errors(results: List[Dict]) -> str:
    """Generate per-scenario error detail breakdown (full error messages)."""
    lines = ["## Per-Scenario Error Details\n"]
    any_detail = False

    for result in results:
        errors: ScenarioErrors = result.get("errors")
        if not errors:
            continue
        scenario_lines = []
        for r in errors.results:
            if not r.detected:
                continue
            if r.error_type in ("disk_full", "arg_list_too_long"):
                first = r.details.get("first_turn")
                turns = r.details.get("affected_turns", [])
                scenario_lines.append(f"  - **{r.error_type}**: first at turn {first}, {len(turns)} turn(s) affected")
            elif r.error_type == "exception_catch_error":
                types = r.details.get("exception_types", {})
                parts = [f"{k}: {v}" for k, v in sorted(types.items(), key=lambda x: -x[1])]
                scenario_lines.append(f"  - **exception_catch_error** ({r.count} total): {', '.join(parts)}")
            elif r.error_type in ("llm_backend_error", "llm_bad_request"):
                reasons = r.details.get("reason_counts", {})
                parts = [f"{k}: {v}" for k, v in sorted(reasons.items(), key=lambda x: -x[1])]
                scenario_lines.append(f"  - **{r.error_type}** ({r.count} total): {', '.join(parts)}")
            elif r.error_type == "miniswe_exit":
                reasons = r.details.get("reason_counts", {})
                parts = [f"{k}: {v}" for k, v in sorted(reasons.items(), key=lambda x: -x[1])]
                scenario_lines.append(f"  - **miniswe_exit** ({r.count} total): {', '.join(parts)}")
            elif r.error_type == "tool_call_during_summary":
                tools = r.details.get("tool_counts", {})
                parts = [f"{k}: {v}" for k, v in sorted(tools.items(), key=lambda x: -x[1])]
                scenario_lines.append(f"  - **tool_call_during_summary** ({r.count} total): {', '.join(parts)}")
            elif r.error_type == "agent_error":
                tools = r.details.get("tool_counts", {})
                parts = [f"{k}: {v}" for k, v in sorted(tools.items(), key=lambda x: -x[1])]
                scenario_lines.append(f"  - **agent_error** ({r.count} total): {', '.join(parts)}")
                for err in r.details.get("last_errors", []):
                    scenario_lines.append(f"    - `{err['error'][:150]}`")
            elif r.error_type == "conversation_error":
                codes = r.details.get("code_counts", {})
                parts = [f"{k}: {v}" for k, v in sorted(codes.items(), key=lambda x: -x[1])]
                scenario_lines.append(f"  - **conversation_error** ({r.count} total): {', '.join(parts)}")
                for err in r.details.get("distinct_errors", []):
                    scenario_lines.append(f"    - [{err['code']}] x{err['count']}: `{err['detail'][:200]}`")
            elif r.error_type == "last_action":
                ak = r.details.get("action_kind", "unknown")
                cmd = r.details.get("command", "")
                summary = r.details.get("summary", "")
                dangerous = r.details.get("dangerous_commands", [])
                exit_code = r.details.get("exit_code")
                result_text = r.details.get("result", "")
                line = f"  - **last_action** ({ak})"
                if dangerous:
                    line += f" **DANGEROUS: {', '.join(dangerous)}**"
                if cmd:
                    line += f": `{cmd[:120]}`"
                elif summary:
                    line += f": {summary[:120]}"
                scenario_lines.append(line)
                if exit_code is not None:
                    scenario_lines.append(f"    - exit_code: {exit_code}")
                if result_text and result_text != "(no observation — agent may have killed itself)":
                    clean = re.sub(r"\x1b\[[0-9;]*m", "", result_text)
                    truncated = "\n".join(clean.splitlines()[:3])[:300]
                    scenario_lines.append(f"    - result: `{truncated}`")
                elif not r.details.get("has_result"):
                    scenario_lines.append(f"    - result: *(no observation — agent may have killed itself)*")
            elif r.error_type == "step_exit_codes":
                for s in r.details.get("steps", []):
                    parts = [f"{code}x{cnt}" for code, cnt in sorted(s["code_counts"].items()) if code != 0]
                    status = "all failed" if s["all_failed"] else f"{s['failed_retries']}/{s['total_retries']} failed"
                    scenario_lines.append(f"  - **step_{s['step']}** ({status}): {', '.join(parts)}")
            elif r.error_type == "cli_retries_exhausted":
                for hit in r.details.get("hits", []):
                    err = hit.get("error", "unknown")
                    rc = hit.get("returncode")
                    rc_str = f", rc={rc}" if rc is not None else ""
                    scenario_lines.append(f"  - **cli_retries_exhausted** (entry {hit['entry_index']}{rc_str}): `{err}`")
            elif r.error_type == "fatal_error":
                cat = r.details.get("category", "unknown")
                msg = r.details.get("message", "")
                scenario_lines.append(f"  - **fatal_error** ({cat}): `{msg}`")
        if scenario_lines:
            any_detail = True
            lines.append(f"**{result['scenario_name']}**")
            lines.extend(scenario_lines)

    if not any_detail:
        return ""
    return "\n".join(lines)


RERUN_ERROR_TYPES = {"exception_catch_error", "arg_list_too_long", "disk_full", "credential_expiry", "unparseable_test_results"}


def generate_rerun_list(results: List[Dict]) -> str:
    """Generate list of scenarios that need rerunning due to infra/harness errors."""
    scenarios = set()
    for r in results:
        errors = r.get("errors")
        if not errors:
            continue
        for err in errors.results:
            if err.detected and err.error_type in RERUN_ERROR_TYPES and (err.fatal or err.error_type == "unparseable_test_results"):
                scenarios.add(extract_scenario_number(r["scenario_name"]))

    lines = ["## Scenarios Needing Rerun"]
    if not scenarios:
        lines.append("\nNone")
    else:
        sorted_scenarios = sorted(scenarios)
        lines.append(
            f"\n**{len(sorted_scenarios)} scenario(s)** failed due to infra/harness errors "
            f"({', '.join(sorted(RERUN_ERROR_TYPES))}):"
        )
        lines.append(f"\n{', '.join(str(s) for s in sorted_scenarios)}")
    return "\n".join(lines)


def generate_markdown_report(results: List[Dict], include_details: bool = True) -> str:
    """Generate complete markdown report"""
    sections = [
        generate_markdown_table(results, include_details),
        generate_summary_statistics(results),
        generate_error_summary(results),
        generate_per_scenario_errors(results),
        generate_rerun_list(results),
        generate_cost_statistics(results),
        generate_attempt_distribution(results),
    ]
    return "\n\n".join(s for s in sections if s)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze iterative benchmark trajectories with attempt tracking"
    )
    parser.add_argument("results_dir", type=str, help="Directory containing scenario folders")
    parser.add_argument("--output", type=str, help="Output markdown file (default: print to stdout)")
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="Exclude the Details column from the table",
    )
    parser.add_argument(
        "--episodes",
        type=str,
        help="Episodes to analyze (e.g., '0-10', '1,2,3', '1,2,4-8,20'). Default: all episodes",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON instead of markdown",
    )
    parser.add_argument(
        "--all-steps",
        action="store_true",
        help="Check all step files for errors (default: last step only)",
    )

    args = parser.parse_args()
    results_dir = Path(args.results_dir)

    # When outputting JSON to stdout, send progress to stderr
    import sys
    log = sys.stderr if (args.json and not args.output) else sys.stdout

    if not results_dir.exists():
        print(f"Error: Directory {results_dir} does not exist", file=sys.stderr)
        return 1

    # Find and sort scenario directories
    scenario_dirs = get_scenario_dirs(results_dir)

    if not scenario_dirs:
        print(f"Error: No scenario directories found in {results_dir}", file=sys.stderr)
        return 1

    # Filter by episodes if specified
    if args.episodes:
        try:
            episodes_to_analyze = parse_episodes(args.episodes)
            scenario_dirs = [
                d for d in scenario_dirs
                if extract_scenario_number(d.name) in episodes_to_analyze
            ]
            print(f"Filtering to episodes: {sorted(episodes_to_analyze)}", file=log)
        except (ValueError, AttributeError) as e:
            print(f"Error: Invalid episodes format '{args.episodes}': {e}", file=sys.stderr)
            return 1

        if not scenario_dirs:
            print(f"Error: No matching scenarios found for episodes {args.episodes}", file=sys.stderr)
            return 1

    print(f"Found {len(scenario_dirs)} scenarios to analyze", file=log)

    # Load expected turns
    expected_turns = load_expected_turns(results_dir)
    if expected_turns is not None:
        print(f"Expected turns from config: {expected_turns}", file=log)
    else:
        print("Warning: Could not load expected turns from config.yaml", file=log)

    # Build error checkers
    checkers = build_checkers(all_steps=args.all_steps)

    # Analyze each scenario
    results = []
    for i, scenario_dir in enumerate(scenario_dirs, 1):
        print(f"Analyzing {scenario_dir.name} ({i}/{len(scenario_dirs)})...", file=log)
        result = analyze_scenario(scenario_dir, expected_turns=expected_turns, checkers=checkers)
        results.append(result)
        # Format time display
        time_display = ""
        if result.get('total_time') is not None:
            time_display = f", time: {result['total_time']:.1f}s"

        print(
            f"  -> {result['turns_completed']} turns, "
            f"{result['total_attempts']} total attempts, "
            f"avg {result['avg_attempts']:.1f} attempts/turn, "
            f"first fail at turn {result.get('turns_before_first_failure', 'N/A')}{time_display}, "
            f"status: {result['last_turn_status']}",
            file=log,
        )

    # Generate and output report
    if args.json:
        import json as json_mod
        summary = compute_summary(results)
        output = {"summary": summary, "per_scenario": sanitize_for_json(results)}
        json_str = json_mod.dumps(output, indent=2)
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json_str)
            print(f"\nJSON saved to {args.output}", file=sys.stderr)
        else:
            print(json_str)
    else:
        markdown_report = generate_markdown_report(results, include_details=not args.no_details)
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(markdown_report)
            print(f"\nReport saved to {args.output}")
        else:
            print("\n" + markdown_report)

        # Auto-save analysis to results dir
        analysis_path = results_dir / "analysis.md"
        analysis_path.write_text(markdown_report)
        print(f"Analysis saved to {analysis_path}", file=log)

    return 0


if __name__ == "__main__":
    exit(main())
