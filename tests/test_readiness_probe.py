"""The RESTTestRunner /reset probe waits for a slow server and reports a never-ready one.

Unparseable test output with connection errors gets server-log feedback. DockerEnvironment
waits for the port's LISTEN socket to clear and raises when it never does.
"""

import http.server
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from staminabench.benchmarks.restful_server_generation.rest_benchmark import RESTTestRunner


def _make_env(port):
    env = MagicMock()
    env.host_port = port
    env.container_port = port
    env.free_up_exposed_port.return_value = None
    env.dockerize_command.side_effect = lambda cmd: cmd
    return env


def _make_env_holder(port):
    holder = MagicMock()
    holder.env = _make_env(port)
    return holder


def _setup_scenario(tmp):
    """Create the minimal directory structure validate_turn expects."""
    agent_dir = tmp / "agent_working_dir"
    agent_dir.mkdir()
    (agent_dir / "run_server.sh").write_text("#!/bin/bash\nsleep 999\n")
    os.chmod(agent_dir / "run_server.sh", 0o755)

    (tmp / "server_logs").mkdir()
    (tmp / "test_results").mkdir()

    test_dir = tmp / "test_suites" / "turn_0"
    test_dir.mkdir(parents=True)
    # validate_turn sizes its timeout from this suite, even when subprocess.run is mocked.
    (test_dir / "run_all_tests.py").write_text(
        "class APITester:\n    def test_placeholder(self):\n        return (True, None)\n"
    )

    return agent_dir, test_dir


class DelayedResetHandler(http.server.BaseHTTPRequestHandler):
    """HTTP handler that rejects /reset for the first `ready_after` seconds."""
    ready_after = 8
    _start_time = None

    def do_POST(self):
        if self.path == "/reset":
            elapsed = time.monotonic() - self.__class__._start_time
            if elapsed < self.__class__.ready_after:
                self.connection.close()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


class NeverReadyHandler(http.server.BaseHTTPRequestHandler):
    """HTTP handler that closes every POST connection without a response."""
    def do_POST(self):
        self.connection.close()

    def log_message(self, format, *args):
        pass


def _find_free_port():
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


class TestReadinessProbeWaitsForSlowServer:
    """Verify that the probe retries /reset until the app responds."""

    def test_slow_reset_succeeds(self, tmp_path):
        port = _find_free_port()
        handler = type("H", (DelayedResetHandler,), {"ready_after": 8, "_start_time": time.monotonic()})
        server = http.server.ThreadingHTTPServer(("", port), handler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        agent_dir, test_dir = _setup_scenario(tmp_path)
        holder = _make_env_holder(port)
        runner = RESTTestRunner(holder)

        mock_proc = MagicMock()
        mock_proc.poll.return_value = None

        test_stdout = (
            "RESULTS: 5/5 tests passed\n"
            "Feedback messages:\nAll good\nFeedback messages end.\n"
        )

        with patch("subprocess.Popen", return_value=mock_proc), \
             patch("subprocess.run") as mock_run:
            mock_test_result = MagicMock()
            mock_test_result.stdout = test_stdout
            mock_test_result.stderr = ""
            mock_run.return_value = mock_test_result

            start = time.monotonic()
            result = runner.validate_turn(
                turn=0, attempt=0,
                agent_working_dir=agent_dir,
                test_suite_dir=test_dir,
                scenario_dir=tmp_path,
            )
            elapsed = time.monotonic() - start

        server.shutdown()

        assert result.success is True
        assert result.score == 1.0
        assert elapsed >= 7, f"Probe returned too fast ({elapsed:.1f}s), didn't wait for /reset"

    def test_never_ready_gives_feedback(self, tmp_path):
        """An open port that never answers /reset gets 'Server not reachable' feedback."""
        port = _find_free_port()
        server = http.server.HTTPServer(("", port), NeverReadyHandler)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        agent_dir, test_dir = _setup_scenario(tmp_path)
        holder = _make_env_holder(port)
        runner = RESTTestRunner(holder)

        mock_proc = MagicMock()
        mock_proc.poll.return_value = None

        # A patched module clock skips the 60s deadline.
        with patch("subprocess.Popen", return_value=mock_proc), \
             patch("staminabench.benchmarks.restful_server_generation.rest_benchmark.time") as mock_time:
            # monotonic returns real time for 6 calls and then jumps 120s ahead
            real_time = time.monotonic
            call_count = [0]
            def fast_monotonic():
                call_count[0] += 1
                real = real_time()
                if call_count[0] > 6:
                    return real + 120
                return real
            mock_time.monotonic = fast_monotonic
            mock_time.sleep = time.sleep

            result = runner.validate_turn(
                turn=0, attempt=0,
                agent_working_dir=agent_dir,
                test_suite_dir=test_dir,
                scenario_dir=tmp_path,
            )

        server.shutdown()

        assert result.success is False
        assert result.details["error"] == "Server not reachable"
        assert "feedback_messages" in result.details
        assert "Server process started but is not reachable" in result.details["feedback_messages"]


class TestUnparseableServerDown:
    """Verify that unparseable output with connection errors gets server-log feedback."""

    def test_connection_refused_in_output(self, tmp_path):
        port = _find_free_port()
        agent_dir, test_dir = _setup_scenario(tmp_path)

        (tmp_path / "server_logs" / "turn_5_0.txt").write_text("Traceback: bind error\n")

        holder = _make_env_holder(port)
        runner = RESTTestRunner(holder)

        mock_proc = MagicMock()
        mock_proc.poll.return_value = None

        # The test output has no RESULTS line but has a connection error.
        bad_test_output = (
            "FAIL: Cannot connect to server at localhost:9999\n"
            "ConnectionRefusedError: [Errno 111] Connection refused\n"
        )
        mock_test_result = MagicMock()
        mock_test_result.stdout = bad_test_output
        mock_test_result.stderr = ""

        # The /reset probe succeeds. Only the test run fails.
        import requests as req
        with patch("subprocess.Popen", return_value=mock_proc), \
             patch("subprocess.run") as mock_run, \
             patch("requests.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=200)
            mock_run.return_value = mock_test_result

            result = runner.validate_turn(
                turn=5, attempt=0,
                agent_working_dir=agent_dir,
                test_suite_dir=test_dir,
                scenario_dir=tmp_path,
            )

        assert result.success is False
        assert result.details["error"] == "Server not reachable"
        assert "feedback_messages" in result.details
        assert "server crashed" in result.details["feedback_messages"].lower()

    def test_genuine_unparseable_still_works(self, tmp_path):
        """Malformed output without connection errors gets the 'Could not parse' error."""
        port = _find_free_port()
        agent_dir, test_dir = _setup_scenario(tmp_path)
        holder = _make_env_holder(port)
        runner = RESTTestRunner(holder)

        mock_proc = MagicMock()
        mock_proc.poll.return_value = None

        mock_test_result = MagicMock()
        mock_test_result.stdout = "some garbage output with no results line\n"
        mock_test_result.stderr = ""

        with patch("subprocess.Popen", return_value=mock_proc), \
             patch("subprocess.run") as mock_run, \
             patch("requests.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=200)
            mock_run.return_value = mock_test_result

            result = runner.validate_turn(
                turn=5, attempt=0,
                agent_working_dir=agent_dir,
                test_suite_dir=test_dir,
                scenario_dir=tmp_path,
            )

        assert result.success is False
        assert result.details["error"] == "Could not parse test results"


class TestAwaitPortReleased:
    """`_await_port_released` confirms the LISTEN socket is gone, since kill -9 is async."""

    def _bare_env(self, port):
        from staminabench.docker_environment import DockerEnvironment
        env = DockerEnvironment.__new__(DockerEnvironment)
        env.container_port = port
        env.container_id = "fake"
        return env

    def _grep_result(self, listen_count):
        r = MagicMock()
        r.returncode = 0
        r.stdout = f"{listen_count}\n"
        return r

    def test_returns_once_port_clears(self):
        from staminabench.docker_environment import DockerEnvironment
        env = self._bare_env(9999)
        # The first poll still sees a listener (1). The second poll sees the port cleared (0).
        env.execute = MagicMock(side_effect=[self._grep_result(1), self._grep_result(0)])
        with patch("staminabench.docker_environment.time.sleep"):
            env._await_port_released(timeout=5)
        assert env.execute.call_count == 2

    def test_raises_if_port_never_clears(self):
        env = self._bare_env(9999)
        env.execute = MagicMock(return_value=self._grep_result(1))  # The port always listens.
        # monotonic passes the deadline on the fourth call.
        seq = iter([0.0, 0.1, 0.2, 100.0])
        with patch("staminabench.docker_environment.time.sleep"), \
             patch("staminabench.docker_environment.time.monotonic", side_effect=lambda: next(seq)):
            with pytest.raises(RuntimeError, match="still has a LISTEN socket"):
                env._await_port_released(timeout=5)

    def test_free_up_exposed_port_propagates_the_error(self):
        env = self._bare_env(9999)

        def execute(command):
            if command.startswith("lsof"):
                return MagicMock(returncode=0, stdout="123\n")
            if command.startswith("kill"):
                return MagicMock(returncode=0, stdout="", stderr="")
            return self._grep_result(1)  # The port always listens.

        env.execute = MagicMock(side_effect=execute)
        seq = iter([0.0, 0.1, 0.2, 100.0])
        with patch("staminabench.docker_environment.time.sleep"), \
             patch("staminabench.docker_environment.time.monotonic", side_effect=lambda: next(seq)):
            with pytest.raises(RuntimeError, match="still has a LISTEN socket"):
                env.free_up_exposed_port()
