"""The logs and the step files show docker commands with the values of their environment variables hidden.

These values include the AWS credentials of the host. The commands themselves still get the real values.
"""

import logging
import subprocess

import pytest

from staminabench.agents.cli_agent import CLIAgentConfig, CLIBasedAgent
from staminabench.docker_environment import DockerEnvironment, DockerEnvironmentConfig, redact_env_values

SECRET = "not-a-real-secret-wJalrXUtnFEMI"


def test_redact_env_values_hides_the_value_of_every_env_flag():
    cmd = ["docker", "run", "-d", "-e", f"AWS_SECRET_ACCESS_KEY={SECRET}", "--env", f"TOKEN={SECRET}",
           f"--env=OTHER={SECRET}", "-e", f"PADDED={SECRET}==", "-e", "EMPTY=", "-e", "HOME",
           "-w", "/workspace", "image", "sleep", "infinity"]
    assert redact_env_values(cmd) == [
        "docker", "run", "-d", "-e", "AWS_SECRET_ACCESS_KEY=<redacted>", "--env", "TOKEN=<redacted>",
        "--env=OTHER=<redacted>", "-e", "PADDED=<redacted>", "-e", "EMPTY=<redacted>", "-e", "HOME",
        "-w", "/workspace", "image", "sleep", "infinity"]


def test_redact_env_values_leaves_its_argument_unchanged():
    cmd = ["docker", "exec", "-e", f"KEY={SECRET}", "container", "ls"]
    redact_env_values(cmd)
    assert cmd == ["docker", "exec", "-e", f"KEY={SECRET}", "container", "ls"]


@pytest.fixture
def environment(monkeypatch, tmp_path, caplog):
    """A DockerEnvironment with a credential in `env_vars` and one in `extra_docker_args`, and the list of the
    commands that it gave to subprocess.run, which records them instead of running them. `caplog` holds the INFO
    logs of the start of the container in its setup phase."""
    caplog.set_level(logging.INFO)
    ran = []

    def fake_run(cmd, **kwargs):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="fake-container-id\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    config = DockerEnvironmentConfig(env_vars={"AWS_SECRET_ACCESS_KEY": SECRET}, inherit_env_vars=False,
                                     extra_docker_args=f"-e API_KEY={SECRET}")
    env = DockerEnvironment(config=config, working_dir=str(tmp_path))
    yield env, ran
    env.container_id = None  # so that deleting `env` does not run a real `docker stop` on the fake container


def test_container_start_log_hides_env_values(environment, caplog):
    _, ran = environment
    assert ran[0][:2] == ["docker", "run"]
    assert f"AWS_SECRET_ACCESS_KEY={SECRET}" in ran[0] and f"API_KEY={SECRET}" in ran[0]
    # The fixture started the container, so its logs are in the setup phase.
    logs = "\n".join(record.getMessage() for record in caplog.get_records("setup"))
    assert "Starting container: docker run" in logs
    assert "AWS_SECRET_ACCESS_KEY=<redacted>" in logs and "API_KEY=<redacted>" in logs
    assert SECRET not in logs


class RecordingAgent(CLIBasedAgent):
    """A CLI agent that records the command that it would run instead of running it."""

    def __init__(self, docker_env):
        super().__init__(CLIAgentConfig(retries=1))
        self.docker_env = docker_env
        self.ran = []

    def _build_command(self, prompt, working_dir, resume_session):
        return ["agent-cli", "-p", prompt]

    def _parse_response(self, result):
        return {"content": result.stdout, "success": True}

    def _should_retry(self, result, response):
        return False

    def _run_with_health_monitoring(self, cmd_parts, working_dir, stdin_text=None):
        self.ran.append(cmd_parts)
        return subprocess.CompletedProcess(cmd_parts, 0, stdout="done", stderr="")


def test_agent_command_log_and_step_file_hide_env_values(environment, tmp_path, caplog):
    env, _ = environment
    agent = RecordingAgent(env)
    step_file = tmp_path / "step_0.txt"

    agent._execute_command_with_retry("hello", str(tmp_path), output_file=str(step_file))

    assert agent.ran[0][:2] == ["docker", "exec"] and f"API_KEY={SECRET}" in agent.ran[0]
    assert "Executing: docker exec" in caplog.text and "API_KEY=<redacted>" in caplog.text
    assert SECRET not in caplog.text
    assert "Command: docker exec" in step_file.read_text() and "API_KEY=<redacted>" in step_file.read_text()
    assert SECRET not in step_file.read_text()
