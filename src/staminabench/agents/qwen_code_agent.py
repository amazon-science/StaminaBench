"""Agent wrapper for Qwen Code CLI.

Qwen Code uses the OpenAI SDK through a litellm proxy for Bedrock access.
The Docker container must be started with the entrypoint.sh script that
launches the litellm proxy before the agent command.

Output format (-o json): a single JSON array on stdout. The last element
is always a result message with type="result".
"""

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
class QwenCodeAgentConfig(CLIAgentConfig):
    """Configuration for Qwen Code agent."""
    qwen_command: str = "qwen"
    model: str = "bedrock/qwen.qwen3-coder-next"
    compress_every_n_steps: int = 10000000
    extra_args: Optional[str] = None


class QwenCodeAgent(CLIBasedAgent):
    """Agent wrapper for Qwen Code CLI.

    Uses qwen CLI in non-interactive mode with JSON output.
    Session resume via -r <session_id>.
    Context compression via /compress slash command.
    """

    def __init__(self, config: QwenCodeAgentConfig):
        super().__init__(config)
        self.config = config
        self.session_id = None

    def _build_command(
        self, prompt: str, working_dir: str, resume_session: bool
    ) -> List[str]:
        """Construct Qwen Code CLI command.

        First call: qwen --auth-type openai -m <model> -o json -y -p "prompt"
        Resume:     qwen --auth-type openai -m <model> -o json -y -r <id> -p "prompt"
        """
        cmd_parts = [
            self.config.qwen_command,
            "--auth-type", "openai",
            "-m", self.config.model,
            "-o", "json",
            "-y",
        ]

        if resume_session and self.session_id:
            cmd_parts.extend(["-r", self.session_id])

        if self.config.extra_args:
            cmd_parts += [s for s in self.config.extra_args.split() if s]

        cmd_parts.extend(["-p", prompt])
        return cmd_parts

    def _try_parse_json_output(self, stdout: str) -> Optional[list]:
        """Try to parse JSON array from stdout.

        Qwen outputs a JSON array but may have non-JSON lines mixed in
        (e.g. litellm proxy output). Try the whole stdout first, then
        search line by line.
        """
        stdout_stripped = stdout.strip()
        if stdout_stripped:
            try:
                obj = json.loads(stdout_stripped)
                if isinstance(obj, list):
                    return obj
            except json.JSONDecodeError:
                pass

        # Fallback: find a JSON array line
        for line in stdout.splitlines():
            line = line.strip()
            if not line or not line.startswith("["):
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, list):
                    return obj
            except json.JSONDecodeError:
                continue

        return None

    def _parse_response(self, result: subprocess.CompletedProcess) -> dict:
        """Parse JSON array output from Qwen Code.

        The output is a JSON array where the last element is always the
        result message with type="result".
        """
        if result.returncode != 0 and not result.stdout.strip():
            return {
                "error": "Non-zero returncode",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        messages = self._try_parse_json_output(result.stdout)
        if messages is None:
            logger.warning("Failed to parse JSON array from stdout")
            logger.warning(f"Raw stdout: {result.stdout[:1000]}")
            return {
                "error": "Failed to parse JSON output",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        if not messages:
            logger.warning("Empty JSON array from stdout")
            return {
                "error": "Empty JSON array",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }

        # Last element is always the result message
        result_msg = messages[-1]

        # Extract session ID
        if "session_id" in result_msg:
            new_session_id = result_msg["session_id"]
            if self.session_id is not None and self.session_id != new_session_id:
                logger.error(
                    f"Session ID changed unexpectedly: {self.session_id} -> {new_session_id}"
                )
            self.session_id = new_session_id
            logger.info(f"Session ID: {self.session_id}")

        # Check for error
        if result_msg.get("is_error"):
            error_info = result_msg.get("error", {})
            error_msg = (
                error_info.get("message", "Unknown error")
                if isinstance(error_info, dict)
                else str(error_info)
            )
            return {
                "error": error_msg,
                "success": False,
                "result_msg": result_msg,
                "stdout": result.stdout,
                "stderr": result.stderr,
            }

        return {
            "success": True,
            "content": result_msg.get("result", "No content"),
            "result_msg": result_msg,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    def _should_retry(
        self, result: subprocess.CompletedProcess, response: dict
    ) -> bool:
        """Retry on non-zero return code or failed response."""
        if result.returncode != 0:
            return True
        return not response.get("success", False)

    def _extract_token_usage(self, response: dict) -> dict:
        """Extract token usage from the result message.

        Qwen Code provides aggregate usage in result.usage and detailed
        per-model/per-tool stats in result.stats.
        """
        result_msg = response.get("result_msg", {})
        usage = result_msg.get("usage", {})

        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        cache_read_tokens = usage.get("cache_read_input_tokens", 0)
        cache_write_tokens = usage.get("cache_creation_input_tokens", 0)
        total_tokens = usage.get("total_tokens", 0)

        logger.info(
            f"Token usage: {input_tokens} input + {output_tokens} output + "
            f"{cache_read_tokens} cache_read + {cache_write_tokens} cache_write "
            f"= {total_tokens} total"
        )

        # Include per-model stats if available
        stats = result_msg.get("stats", {})
        model_stats = stats.get("models", {})
        for model_name, model_data in model_stats.items():
            api = model_data.get("api", {})
            tokens = model_data.get("tokens", {})
            logger.info(
                f"  {model_name}: {api.get('totalRequests', 0)} requests, "
                f"{tokens.get('total', 0)} tokens, "
                f"{api.get('totalLatencyMs', 0)}ms latency"
            )

        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_tokens": cache_read_tokens,
            "cache_write_tokens": cache_write_tokens,
            "total_tokens": total_tokens,
        }

    def _on_step_start(self, step_count: int, prompt: str):
        """Compress context every N steps."""
        if step_count > 0 and step_count % self.config.compress_every_n_steps == 0:
            self.compress()

    def compress(self, timeout: int = 3600) -> None:
        """Compress the session context to reduce token usage.

        Sends /compress command to the current session via -r.
        """
        if not self.session_id:
            logger.info("No session ID, skipping compress")
            return

        try:
            cmd_parts = [
                self.config.qwen_command,
                "--auth-type", "openai",
                "-m", self.config.model,
                "-o", "json",
                "-r", self.session_id,
                "-p", "/compress",
            ]

            if self.use_docker and self.docker_env:
                cmd_parts = self.docker_env.dockerize_command(cmd_parts)

            logger.info("Running context compression")
            result = subprocess.run(
                cmd_parts,
                cwd=os.getcwd(),
                text=True,
                capture_output=True,
                check=True,
                timeout=timeout,
            )
            logger.info(f"Compression stdout: {result.stdout[:500]}")
            logger.info(f"Compression stderr: {result.stderr[:500]}")

        except subprocess.TimeoutExpired:
            logger.error(f"Compression timed out after {timeout}s")
        except subprocess.CalledProcessError as e:
            logger.error(f"Compression failed: {e.stdout}, {e.stderr}")

    def _copy_qwen_state_from_docker(self, output_dir: str) -> None:
        """Copy ~/.qwen folder from Docker container to host."""
        if not self.use_docker or not self.docker_env:
            logger.info("Not using Docker, skipping qwen state copy")
            return

        destination_dir = os.path.join(output_dir, "qwen_session_data")
        self.docker_env.copy_from_container("~/.qwen", destination_dir)

    def _finalize_trajectory(self, trajectory_info: TrajectoryInfo, working_dir: str):
        """Add session_id to trajectory summary and copy state from Docker."""
        if self.session_id:
            trajectory_info.summary["session_id"] = self.session_id

        if trajectory_info.logging_path:
            output_dir = str(Path(trajectory_info.logging_path).parent)
            self._copy_qwen_state_from_docker(output_dir)

    def reset(self) -> None:
        """Reset agent state."""
        self.session_id = None
        logger.info("Agent reset, session ID cleared")
