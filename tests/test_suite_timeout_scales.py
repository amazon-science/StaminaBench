"""The per-turn test budget scales with the suite size and never drops below 600 s.

A flat ceiling would put an unadvertised speed requirement on the agent's server.
"""

from pathlib import Path

from staminabench.benchmarks.restful_server_generation.rest_benchmark import (
    SECS_PER_TEST_BUDGET,
    count_suite_tests,
)


def _write_suite(tmp_path: Path, n_tests: int) -> Path:
    """Write a file shaped like a generated suite with one class and n_tests methods."""
    body = "\n".join(
        f"    def test_case_{i}(self):\n        return (True, None)" for i in range(n_tests)
    )
    suite = tmp_path / "run_all_tests.py"
    suite.write_text(
        "class APITester:\n"
        "    def helper_not_a_test(self):\n"
        "        pass\n"
        f"{body}\n"
    )
    return suite


def test_counts_only_test_methods(tmp_path):
    suite = _write_suite(tmp_path, 42)
    assert count_suite_tests(suite) == 42


def test_budget_grows_past_the_old_flat_ceiling(tmp_path):
    """A late-turn suite gets more than 600 s."""
    late = _write_suite(tmp_path, 900)
    budget = max(600, int(count_suite_tests(late) * SECS_PER_TEST_BUDGET))
    assert budget > 600, "late-turn suite still capped at the old flat ceiling"


def test_small_suites_keep_the_floor(tmp_path):
    """An early-turn suite keeps the 600 s floor."""
    early = _write_suite(tmp_path, 30)
    budget = max(600, int(count_suite_tests(early) * SECS_PER_TEST_BUDGET))
    assert budget == 600
