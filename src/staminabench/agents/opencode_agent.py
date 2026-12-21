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
class OpenCodeAgentConfig(CLIAgentConfig):
    """Configuration for OpenCode agent."""
    opencode_command: str = "opencode"
    model: Optional[str] = None  # e.g. "amazon-bedrock/zai.glm-5"


class OpenCodeAgent(CLIBasedAgent):
    """Agent wrapper for OpenCode CLI.

    Uses OpenCode CLI in headless mode with JSON event streaming.
    Output is newline-delimited JSON objects, each with a `type` field.
    Event types: step_start, text, tool_use, step_finish, error.
    """

    # `opencode run` appends its stdin to the message when stdin is not a terminal, so prompts can be longer than
    # one command-line argument allows (128 KiB on Linux).
    PROMPT_ON_STDIN = True

    def __init__(self, config: OpenCodeAgentConfig):
        super().__init__(config)
        self.config = config
        self.session_id = None

    def _build_command(
        self, prompt: str, working_dir: str, resume_session: bool
    ) -> List[str]:
        """Construct OpenCode CLI command. The prompt goes on stdin (PROMPT_ON_STDIN).

        First call: opencode run --format json
        Resume:     opencode run --format json --session <id>
        """
        cmd_parts = [
            self.config.opencode_command,
            "run",
            "--format", "json",
        ]

        if self.config.model:
            cmd_parts.extend(["-m", self.config.model])

        if resume_session and self.session_id:
            cmd_parts.extend(["--session", self.session_id])

        return cmd_parts

    def _parse_response(self, result: subprocess.CompletedProcess) -> dict:
        """Parse newline-delimited JSON event stream from OpenCode.

        Each line is a JSON object with a `type` field. Non-JSON lines
        (e.g. DB migration messages) are skipped.

        Returns dict with: success, content, token_usage, cost,
        session_id, stdout, stderr.
        """
        if result.returncode != 0 and not result.stdout.strip():
            return {
                "error": "Non-zero returncode",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        text_parts = []
        step_finish_events = []
        session_id = None
        error_messages = []

        for line in result.stdout.splitlines():
            line = line.strip()
            if not line:
                continue

            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                # Skip non-JSON lines (e.g. DB migration messages)
                continue

            event_type = event.get("type")

            # Extract session ID from first event that has it
            if session_id is None and "sessionID" in event:
                session_id = event["sessionID"]
                logger.info(f"Extracted session ID: {session_id}")

            if event_type == "text":
                part = event.get("part", {})
                text = part.get("text", "")
                if text:
                    text_parts.append(text)

            elif event_type == "step_finish":
                step_finish_events.append(event)

            elif event_type == "error":
                error_data = event.get("error", {})
                error_name = error_data.get("name", "UnknownError")
                error_msg = error_data.get("data", {}).get("message", str(error_data))
                error_messages.append(f"{error_name}: {error_msg}")
                logger.warning(f"OpenCode error event: {error_name}: {error_msg}")

        # Update session ID for future resume calls
        if session_id:
            self.session_id = session_id

        # Build content from all text events
        content = "\n".join(text_parts) if text_parts else "No content"

        # Sum token usage across all step_finish events
        token_usage = self._sum_step_finish_tokens(step_finish_events)

        # Determine success
        success = result.returncode == 0 and len(error_messages) == 0

        response = {
            "success": success,
            "content": content,
            "token_usage": token_usage,
            "session_id": session_id,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

        if error_messages:
            response["error"] = "; ".join(error_messages)

        return response

    def _sum_step_finish_tokens(self, step_finish_events: list) -> dict:
        """Sum token counts and cost across all step_finish events.

        Each step_finish has:
            part.tokens.{input, output, reasoning, cache.read, cache.write, total}
            part.cost (per-step, not cumulative)
        """
        total_input = 0
        total_output = 0
        total_reasoning = 0
        total_cache_read = 0
        total_cache_write = 0
        total_tokens = 0
        total_cost = 0.0

        for event in step_finish_events:
            part = event.get("part", {})
            tokens = part.get("tokens", {})
            cache = tokens.get("cache", {})

            total_input += tokens.get("input", 0)
            total_output += tokens.get("output", 0)
            total_reasoning += tokens.get("reasoning", 0)
            total_cache_read += cache.get("read", 0)
            total_cache_write += cache.get("write", 0)
            total_tokens += tokens.get("total", 0)
            total_cost += part.get("cost", 0.0)

        return {
            "input_tokens": total_input,
            "output_tokens": total_output,
            "reasoning_tokens": total_reasoning,
            "cache_read_tokens": total_cache_read,
            "cache_write_tokens": total_cache_write,
            "total_tokens": total_tokens,
            "total_cost": total_cost,
        }

    def _should_retry(
        self, result: subprocess.CompletedProcess, response: dict
    ) -> bool:
        """Retry on non-zero return code or failed response."""
        if result.returncode != 0:
            return True
        return not response.get("success", False)

    def _extract_token_usage(self, response: dict) -> dict:
        """Extract token usage from parsed response.

        The token_usage dict is already computed in _parse_response
        via _sum_step_finish_tokens.
        """
        token_usage = response.get("token_usage", {})

        input_tokens = token_usage.get("input_tokens", 0)
        output_tokens = token_usage.get("output_tokens", 0)
        reasoning_tokens = token_usage.get("reasoning_tokens", 0)
        cache_read_tokens = token_usage.get("cache_read_tokens", 0)
        cache_write_tokens = token_usage.get("cache_write_tokens", 0)
        total_tokens = token_usage.get("total_tokens", 0)
        total_cost = token_usage.get("total_cost", 0.0)

        logger.info(
            f"Token usage: {input_tokens} input + {output_tokens} output + "
            f"{reasoning_tokens} reasoning + {cache_read_tokens} cache_read + "
            f"{cache_write_tokens} cache_write = {total_tokens} total"
        )
        logger.info(f"Cost: ${total_cost:.6f}")

        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "reasoning_tokens": reasoning_tokens,
            "cache_read_tokens": cache_read_tokens,
            "cache_write_tokens": cache_write_tokens,
            "total_tokens": total_tokens,
            "total_cost": total_cost,
        }

    def _copy_opencode_state_from_docker(self, output_dir: str) -> None:
        """Copy ~/.local/share/opencode/ from Docker container to host.

        Contains SQLite DB, logs, and session diffs.
        """
        if not self.use_docker or not self.docker_env:
            logger.info("Not using Docker, skipping opencode state copy")
            return

        destination_dir = os.path.join(output_dir, "opencode_session_data")
        self.docker_env.copy_from_container("~/.local/share/opencode", destination_dir)

    def _finalize_trajectory(self, trajectory_info: TrajectoryInfo, working_dir: str):
        """Add session_id to trajectory summary and copy state from Docker."""
        if self.session_id:
            trajectory_info.summary["session_id"] = self.session_id

        # Copy opencode state from Docker to host
        if trajectory_info.logging_path:
            output_dir = str(Path(trajectory_info.logging_path).parent)
            self._copy_opencode_state_from_docker(output_dir)

    def reset(self) -> None:
        """Reset agent state."""
        self.session_id = None
        logger.info("Agent reset, session ID cleared")

    def add_agent_specific_prompt(self, prompt: str) -> str:
        """Add any agent-specific instructions to the prompt."""
        return prompt
