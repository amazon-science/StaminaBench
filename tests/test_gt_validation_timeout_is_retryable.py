"""`_run_gt_turn_once` returns a timed-out GT suite as a retryable reason.

The timeout budget scales with the suite size. A genuine partial failure is still a real result.
"""

import subprocess

import pytest

from staminabench import generate_scenarios
from staminabench.generate_scenarios import _run_gt_turn_once


@pytest.fixture
def scenario(tmp_path):
    """A GT dir and a test dir shaped like a generated turn, with a 900-test suite."""
    gt_dir = tmp_path / "ground_truth" / "turn_90"
    gt_dir.mkdir(parents=True)
    (gt_dir / "serve.py").write_text("")

    test_dir = tmp_path / "test_suites" / "turn_90"
    test_dir.mkdir(parents=True)
    body = "\n".join(
        f"    def test_case_{i}(self):\n        return (True, None)" for i in range(900)
    )
    (test_dir / "run_all_tests.py").write_text(f"class APITester:\n{body}\n")

    return gt_dir, test_dir


def _stub_server(monkeypatch):
    """Make the GT server look started and ready without running one."""

    class _Proc:
        returncode = 0

        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: _Proc())
    monkeypatch.setattr(generate_scenarios, "_wait_for_server", lambda port, timeout=30: True)


def test_timeout_is_returned_as_a_retryable_reason(monkeypatch, scenario):
    gt_dir, test_dir = scenario
    _stub_server(monkeypatch)

    def _timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="run_all_tests.py", timeout=kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", _timeout)

    passed, total, failed, reason = _run_gt_turn_once(gt_dir, test_dir, port=19999)

    assert passed is None, "a timeout must not be reported as a real GT result"
    assert total is None
    assert failed is None
    assert "timed out" in reason


def test_budget_scales_with_the_suite(monkeypatch, scenario):
    """A 900-test suite gets more than 600 s."""
    gt_dir, test_dir = scenario
    _stub_server(monkeypatch)

    seen = {}

    def _record(*args, **kwargs):
        seen["timeout"] = kwargs["timeout"]
        return subprocess.CompletedProcess(args=args, returncode=0,
                                           stdout="RESULTS: 900/900 tests passed", stderr="")

    monkeypatch.setattr(subprocess, "run", _record)

    passed, total, _, _ = _run_gt_turn_once(gt_dir, test_dir, port=19999)

    assert (passed, total) == (900, 900)
    assert seen["timeout"] > 600, "late-turn suite still capped at the old flat ceiling"


def test_a_real_gt_failure_is_still_a_real_result(monkeypatch, scenario):
    """The retry path must not swallow a genuine partial failure."""
    gt_dir, test_dir = scenario
    _stub_server(monkeypatch)

    monkeypatch.setattr(
        subprocess, "run",
        lambda *a, **k: subprocess.CompletedProcess(
            args=a, returncode=1,
            stdout="✗ FAIL: test_case_7\nRESULTS: 899/900 tests passed", stderr="",
        ),
    )

    passed, total, failed, _ = _run_gt_turn_once(gt_dir, test_dir, port=19999)

    assert (passed, total) == (899, 900)
    assert failed == ["test_case_7"]
