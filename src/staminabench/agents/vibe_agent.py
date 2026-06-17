import json
import os
import subprocess
import logging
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


@dataclass
class VibeAgentConfig(CLIAgentConfig):
    """Configuration for Vibe (mistral-vibe) agent."""
    vibe_command: str = "vibe"
    model: Optional[str] = None  # Model alias, e.g. "devstral-2"
    max_turns: Optional[int] = None  # Max turns per invocation
    max_price: Optional[float] = None  # Max price per invocation in dollars


class VibeAgent(CLIBasedAgent):
    """Agent wrapper for mistral-vibe CLI.

    Uses vibe in programmatic mode with streaming JSON output.
    Each line of output is a JSON message object with role, content, tool_calls, etc.
    Token usage is retrieved from session metadata after each invocation.
    """

    def __init__(self, config: VibeAgentConfig):
        super().__init__(config)
        self.config = config
        self.session_id = None
        self._last_session_dir = None
        self._cumulative_input_tokens = 0
        self._cumulative_output_tokens = 0
        self._cumulative_cost = 0.0

    def _on_session_start(self, working_dir: str):
        """Start the in-container bedrock litellm proxy before first vibe call."""
        super()._on_session_start(working_dir)

        if not self.use_docker or not self.docker_env:
            return

        # Start proxy in background inside the container
        self.docker_env.execute(
            "nohup python3 /home/ubuntu/bedrock_proxy.py > /tmp/bedrock_proxy.log 2>&1 &"
        )
        # Give it a moment to bind
        import time
        time.sleep(2)
        result = self.docker_env.execute("curl -s http://127.0.0.1:9090/health")
        if "ok" in result.stdout:
            logger.info("Bedrock proxy started successfully inside container")
        else:
            logger.warning(f"Bedrock proxy may not be ready: {result.stdout}")

    def _build_command(
        self, prompt: str, working_dir: str, resume_session: bool
    ) -> List[str]:
        """Construct vibe CLI command in programmatic mode.

        First call: vibe -p "prompt" --output streaming
        Resume:     vibe -p "prompt" --output streaming --continue
        """
        cmd_parts = [
            self.config.vibe_command,
            "-p", prompt,
            "--output", "streaming",
        ]

        if self.config.max_turns is not None:
            cmd_parts.extend(["--max-turns", str(self.config.max_turns)])

        if self.config.max_price is not None:
            cmd_parts.extend(["--max-price", str(self.config.max_price)])

        if resume_session and self.session_id:
            cmd_parts.append("--continue")

        return cmd_parts

    def _parse_response(self, result: subprocess.CompletedProcess) -> dict:
        """Parse streaming JSON output from vibe.

        Each line is a JSON message object. We extract assistant messages
        and tool calls from the stream.
        """
        if result.returncode != 0 and not result.stdout.strip():
            return {
                "error": "Non-zero returncode",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        messages = []
        assistant_texts = []

        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue

            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue

            messages.append(msg)
            role = msg.get("role")

            if role == "assistant" and msg.get("content"):
                assistant_texts.append(msg["content"])

        content = "\n".join(assistant_texts) if assistant_texts else "No content"
        success = result.returncode == 0

        # Mark session as active for future --continue calls
        if success and messages:
            self.session_id = "active"

        # Extract token usage from session metadata
        token_usage = self._read_session_stats()

        response = {
            "success": success,
            "content": content,
            "token_usage": token_usage,
            "messages": messages,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

        if not success and result.stderr:
            response["error"] = result.stderr.strip()

        return response

    def _read_session_stats(self) -> dict:
        """Read token usage from the most recent vibe session metadata.

        Vibe saves session data to ~/.vibe/logs/session/session_<timestamp>_<id>/meta.json
        which includes AgentStats with token counts and cost.
        """
        if not self.use_docker or not self.docker_env:
            return self._read_local_session_stats()

        # Find the most recent session directory inside Docker
        try:
            result = self.docker_env.execute(
                "ls -td /home/ubuntu/.vibe/logs/session/session_* 2>/dev/null | head -1"
            )
            session_dir = result.stdout.strip()
            if not session_dir:
                logger.warning("No vibe session directory found")
                return {}

            self._last_session_dir = session_dir

            # Read meta.json from the session directory
            metadata_content = self.docker_env.read_file(f"{session_dir}/meta.json")
            if not metadata_content:
                logger.warning("No meta.json in session dir")
                return {}

            metadata = json.loads(metadata_content)
            return self._extract_stats_from_metadata(metadata)
        except Exception as e:
            logger.warning(f"Failed to read session stats: {e}")
            return {}

    def _read_local_session_stats(self) -> dict:
        """Read session stats when running locally (no Docker)."""
        vibe_home = os.environ.get("VIBE_HOME", os.path.expanduser("~/.vibe"))
        session_log_dir = Path(vibe_home) / "logs" / "session"

        if not session_log_dir.exists():
            return {}

        # Find most recent session directory
        session_dirs = sorted(session_log_dir.glob("session_*"), key=lambda p: p.name, reverse=True)
        if not session_dirs:
            return {}

        metadata_path = session_dirs[0] / "meta.json"
        if not metadata_path.exists():
            return {}

        metadata = json.loads(metadata_path.read_text())
        return self._extract_stats_from_metadata(metadata)

    def _extract_stats_from_metadata(self, metadata: dict) -> dict:
        """Extract token usage delta from vibe session metadata.

        Vibe reports cumulative session stats. We track the delta per step
        to avoid double-counting when CLIBasedAgent accumulates across steps.
        """
        stats = metadata.get("stats", {})
        if not stats:
            return {}

        cumulative_input = stats.get("session_prompt_tokens", 0)
        cumulative_output = stats.get("session_completion_tokens", 0)
        cumulative_cost = stats.get("session_cost", 0.0)

        # Compute delta since last read
        delta_input = cumulative_input - self._cumulative_input_tokens
        delta_output = cumulative_output - self._cumulative_output_tokens
        delta_cost = cumulative_cost - self._cumulative_cost

        # Update cumulative tracking
        self._cumulative_input_tokens = cumulative_input
        self._cumulative_output_tokens = cumulative_output
        self._cumulative_cost = cumulative_cost

        return {
            "input_tokens": delta_input,
            "output_tokens": delta_output,
            "total_tokens": delta_input + delta_output,
            "total_cost": delta_cost,
            "steps": stats.get("steps", 0),
            "context_tokens": stats.get("context_tokens", 0),
        }

    def _should_retry(
        self, result: subprocess.CompletedProcess, response: dict
    ) -> bool:
        """Retry on non-zero return code or failed response."""
        if result.returncode != 0:
            return True
        return not response.get("success", False)

    def _extract_token_usage(self, response: dict) -> dict:
        """Extract token usage from parsed response."""
        token_usage = response.get("token_usage", {})

        input_tokens = token_usage.get("input_tokens", 0)
        output_tokens = token_usage.get("output_tokens", 0)
        total_tokens = token_usage.get("total_tokens", 0)
        total_cost = token_usage.get("total_cost", 0.0)

        logger.info(
            f"Token usage: {input_tokens} input + {output_tokens} output = {total_tokens} total"
        )
        logger.info(f"Cost: ${total_cost:.6f}")

        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "total_cost": total_cost,
        }

    def _copy_vibe_state_from_docker(self, output_dir: str) -> None:
        """Copy ~/.vibe/ from Docker container to host.

        Contains session logs with token usage and conversation history.
        """
        if not self.use_docker or not self.docker_env:
            logger.info("Not using Docker, skipping vibe state copy")
            return

        destination_dir = os.path.join(output_dir, "vibe_session_data")
        self.docker_env.copy_from_container("/home/ubuntu/.vibe/logs", destination_dir)

    def _finalize_trajectory(self, trajectory_info: TrajectoryInfo, working_dir: str):
        """Copy vibe session state from Docker to host."""
        if trajectory_info.logging_path:
            output_dir = str(Path(trajectory_info.logging_path).parent)
            self._copy_vibe_state_from_docker(output_dir)

    def reset(self) -> None:
        """Reset agent state."""
        self.session_id = None
        self._last_session_dir = None
        self._cumulative_input_tokens = 0
        self._cumulative_output_tokens = 0
        self._cumulative_cost = 0.0
        logger.info("Agent reset, session state cleared")

    def add_agent_specific_prompt(self, prompt: str) -> str:
        """Add any agent-specific instructions to the prompt."""
        return prompt
