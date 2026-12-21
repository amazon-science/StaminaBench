"""Prompts longer than one command-line argument allows (128 KiB on Linux).

OpenCode reads the prompt on stdin, so its length does not matter. The other CLI agents put the prompt in the command
as one argument, so they stop at once with a clear error instead of retrying a command that cannot start.
"""

import json
import subprocess
import sys

import pytest

from staminabench.agents.cli_agent import MAX_ARG_STRLEN
from staminabench.agents.kimi_cli_agent import KimiCLIAgent, KimiCLIAgentConfig
from staminabench.agents.mini_swe_agent import MiniSWEAgent, MiniSWEAgentConfig
from staminabench.agents.opencode_agent import OpenCodeAgent, OpenCodeAgentConfig
from staminabench.agents.qwen_code_agent import QwenCodeAgent, QwenCodeAgentConfig
from staminabench.agents.vibe_agent import VibeAgent, VibeAgentConfig
from staminabench.docker_environment import DockerEnvironment, DockerEnvironmentConfig

LONG_PROMPT = "Apply the following changes. × ≥ é\n" * 6000  # about 230 KB, over the 128 KiB limit
OPENCODE_STDOUT = json.dumps({"type": "text", "sessionID": "s", "part": {"text": "FINISHED"}})


@pytest.mark.skipif(sys.platform != "linux", reason="MAX_ARG_STRLEN is the limit of Linux")
def test_max_arg_strlen_is_the_limit_of_linux():
    subprocess.run(["true", "x" * (MAX_ARG_STRLEN - 1)], check=True)
    with pytest.raises(OSError, match="Argument list too long"):
        subprocess.run(["true", "x" * MAX_ARG_STRLEN])


def test_opencode_gets_a_long_prompt_on_stdin(tmp_path):
    """`opencode run` appends its stdin to the message, so the prompt goes there and not into the arguments."""
    got, args = tmp_path / "stdin.txt", tmp_path / "args.txt"
    stub = tmp_path / "opencode"
    stub.write_text(f"#!/bin/bash\ncat > {got}\necho \"$@\" > {args}\necho '{OPENCODE_STDOUT}'\n")
    stub.chmod(0o755)
    agent = OpenCodeAgent(OpenCodeAgentConfig(opencode_command=str(stub), use_docker=False, retries=1,
                                              health_check_interval_secs=1))

    response = agent._execute_command_with_retry(LONG_PROMPT, str(tmp_path))

    assert response["success"] and response["content"] == "FINISHED"
    assert got.read_text(encoding="utf-8") == LONG_PROMPT
    assert args.read_text() == "run --format json\n"


def test_docker_exec_passes_stdin_on_only_when_asked(monkeypatch, tmp_path):
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="fake-container-id\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    env = DockerEnvironment(config=DockerEnvironmentConfig(inherit_env_vars=False), working_dir=str(tmp_path))

    assert env.dockerize_command(["opencode", "run"], stdin=True)[:3] == ["docker", "exec", "-i"]
    assert "-i" not in env.dockerize_command(["opencode", "run"])
    env.container_id = None  # so that deleting `env` does not run a real `docker stop` on the fake container


def mini_swe_agent():
    agent = MiniSWEAgent(MiniSWEAgentConfig(use_docker=False, retries=1))
    agent.conversation_path = "conversation.json"
    return agent


@pytest.mark.parametrize("make_agent", [
    lambda: KimiCLIAgent(KimiCLIAgentConfig(use_docker=False, retries=1)),
    lambda: QwenCodeAgent(QwenCodeAgentConfig(use_docker=False, retries=1)),
    lambda: VibeAgent(VibeAgentConfig(use_docker=False, retries=1)),
    mini_swe_agent,
], ids=["kimi", "qwen", "vibe", "mini_swe"])
def test_agents_with_the_prompt_in_an_argument_stop_at_once_on_a_long_prompt(make_agent, tmp_path):
    with pytest.raises(ValueError, match=f"Linux allows at most {MAX_ARG_STRLEN - 1}"):
        make_agent()._execute_command_with_retry(LONG_PROMPT, str(tmp_path))
