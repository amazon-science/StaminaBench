"""Agent wrapper for Kimi Code CLI.

Kimi CLI uses an openai_legacy provider through an in-container litellm proxy
for Bedrock access. The Docker image entrypoint starts litellm before the
main command, but docker exec bypasses it — so we wait for litellm health
in _on_session_start.

Output format (--output-format=stream-json): newline-delimited JSON messages.
Each line has a "role" field: "assistant" or "tool".
Session ID is extracted from stderr resume hint.
"""

import json
import re
import os
import subprocess
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List

from staminabench.agents.cli_agent import CLIBasedAgent, CLIAgentConfig
from staminabench.trajectory_info import TrajectoryInfo

logging.basicConfig(
    level=logging.INFO,
    format="%(processName)s %(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Pattern to extract session ID from stderr resume hint
_SESSION_RE = re.compile(r"kimi -r (\S+)")


@dataclass
class KimiCLIAgentConfig(CLIAgentConfig):
    """Configuration for Kimi CLI agent."""
    kimi_command: str = "kimi"
    model: str = "kimi-k25"
    thinking: Optional[bool] = None  # None = model default, True = --thinking, False = --no-thinking
    extra_args: Optional[str] = None


class KimiCLIAgent(CLIBasedAgent):
    """Agent wrapper for Kimi Code CLI.

    Uses kimi CLI in print mode with stream-json output.

    Session resume is DISABLED because kimi-cli's session serialization
    double-escapes tool call arguments, which litellm's Bedrock converter
    can't parse. Each step starts a fresh session instead. The model still
    sees the working directory (files persist) and receives test feedback
    in the prompt.
    """

    def __init__(self, config: KimiCLIAgentConfig):
        super().__init__(config)
        self.config = config
        self.session_id = None

    def _on_session_start(self, working_dir: str):
        """Wait for the in-container litellm proxy to be healthy.

        The Docker entrypoint starts litellm before `sleep infinity`,
        but `docker exec` commands bypass it. We poll the health endpoint
        to ensure litellm is ready before the first kimi call.
        """
        if not self.use_docker or not self.docker_env:
            return

        for i in range(30):
            result = self.docker_env.execute(
                "curl -sf http://localhost:4000/health/readiness", timeout=5
            )
            if result.returncode == 0:
                logger.info("litellm proxy is healthy inside container")
                return
            time.sleep(1)

        logger.warning("litellm proxy may not be ready after 30s, continuing anyway")

    def _build_command(
        self, prompt: str, working_dir: str, resume_session: bool
    ) -> List[str]:
        """Construct Kimi CLI command.

        First call: kimi --print --model <model> --output-format=stream-json --yolo -p "prompt"
        Resume:     kimi --print --model <model> --output-format=stream-json --yolo -r <id> -p "prompt"
        """
        cmd_parts = [
            self.config.kimi_command,
            "--print",
            "--model", self.config.model,
            "--output-format=stream-json",
            "--yolo",
        ]

        if self.config.thinking is True:
            cmd_parts.append("--thinking")
        elif self.config.thinking is False:
            cmd_parts.append("--no-thinking")

        # Session resume disabled: litellm can't handle kimi-cli's
        # double-escaped tool call arguments in conversation history.
        # Each step starts fresh; the working directory retains state.

        if self.config.extra_args:
            cmd_parts += [s for s in self.config.extra_args.split() if s]

        cmd_parts.extend(["-p", prompt])
        return cmd_parts

    def _extract_session_id(self, stderr: str) -> Optional[str]:
        """Extract session ID from stderr resume hint.

        Kimi CLI prints: "To resume this session: kimi -r <session-id>"
        """
        match = _SESSION_RE.search(stderr)
        if match:
            return match.group(1)
        return None

    def _parse_response(self, result: subprocess.CompletedProcess) -> dict:
        """Parse JSONL output from Kimi CLI.

        Each line is a JSON object with role="assistant" or role="tool".
        The last assistant message is the final response.
        """
        # Extract session ID from stderr
        if result.stderr:
            new_session_id = self._extract_session_id(result.stderr)
            if new_session_id:
                if self.session_id and self.session_id != new_session_id:
                    logger.warning(
                        f"Session ID changed: {self.session_id} -> {new_session_id}"
                    )
                self.session_id = new_session_id
                logger.info(f"Session ID: {self.session_id}")

        # Parse JSONL lines
        assistant_contents = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            if msg.get("role") == "assistant":
                content = msg.get("content", "")
                if content:
                    assistant_contents.append(content)

        # Non-zero return code with no parsed JSON = error
        if result.returncode != 0 and not assistant_contents:
            error_msg = result.stdout.strip() or "Non-zero returncode"
            return {
                "error": error_msg,
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        if not assistant_contents:
            return {
                "error": "No assistant content in output",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        # Last assistant message is the final response
        content = assistant_contents[-1]

        return {
            "success": True,
            "content": content,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    def _should_retry(
        self, result: subprocess.CompletedProcess, response: dict
    ) -> bool:
        """Retry on non-zero return code or failed response.

        Exit code 75 = retryable (rate limit, server error).
        Exit code 1 = not retryable (config error, auth failure).
        """
        if result.returncode == 75:
            return True
        if result.returncode != 0:
            return True
        return not response.get("success", False)

    def _copy_kimi_state_from_docker(self, output_dir: str) -> None:
        """Copy ~/.kimi folder from Docker container to host."""
        if not self.use_docker or not self.docker_env:
            return

        destination_dir = os.path.join(output_dir, "kimi_session_data")
        self.docker_env.copy_from_container("~/.kimi", destination_dir)

    def _finalize_trajectory(self, trajectory_info: TrajectoryInfo, working_dir: str):
        """Add session_id to trajectory summary and copy state from Docker."""
        if self.session_id:
            trajectory_info.summary["session_id"] = self.session_id

        if trajectory_info.logging_path:
            output_dir = str(Path(trajectory_info.logging_path).parent)
            self._copy_kimi_state_from_docker(output_dir)

    def reset(self) -> None:
        """Reset agent state."""
        self.session_id = None
        logger.info("Agent reset, session ID cleared")
