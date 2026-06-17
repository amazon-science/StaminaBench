import json
import os
import subprocess
import logging
import re
from typing import Optional, List
from dataclasses import dataclass

from staminabench.agents.cli_agent import CLIBasedAgent, CLIAgentConfig

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@dataclass
class MiniSWEAgentConfig(CLIAgentConfig):
    model_id: str = "bedrock/zai.glm-5"
    # LiteLLM/custom provider settings (passed as -c flags to mini CLI)
    api_base: Optional[str] = None  # e.g. "http://host:8010/v1"
    api_key: Optional[str] = None
    custom_llm_provider: Optional[str] = None  # e.g. "openai"
    cost_tracking: Optional[str] = None  # e.g. "ignore_errors" for unknown models
    ensure_alternating_roles: bool = False
    temperature: Optional[float] = None


class MiniSWEAgent(CLIBasedAgent):
    """Agent wrapper for Mini SWE CLI."""

    def __init__(self, config: MiniSWEAgentConfig):
        super().__init__(config)
        self.config = config
        # `mini` is on PATH in agent-benchmarking:mini (uv tool install
        # writes a shim into /usr/local/bin). When running outside Docker
        # the user is expected to have `mini` on PATH too.
        #
        # We always pass `-c mini.yaml` first so the bundled defaults
        # (system_template, action_template, etc.) load before any
        # key=value overrides — passing `-c key=value` alone trips a
        # ValidationError because the default config is then suppressed.
        self.cli_prefix = [
            "mini",
            "-c", "mini.yaml",
            "-c", f"model.model_name={self.config.model_id}",
            *self._build_model_kwargs_flags(),
        ]
        self.conversation_path = None  # Track conversation file for resume

    def _build_model_kwargs_flags(self) -> List[str]:
        """Build extra -c flags for model_kwargs (api_base, api_key, etc.)."""
        flags = []
        if self.config.api_base:
            flags.extend(["-c", f"model.model_kwargs.api_base={self.config.api_base}"])
        if self.config.api_key:
            flags.extend(["-c", f"model.model_kwargs.api_key={self.config.api_key}"])
        if self.config.custom_llm_provider:
            flags.extend(["-c", f"model.model_kwargs.custom_llm_provider={self.config.custom_llm_provider}"])
        if self.config.cost_tracking:
            flags.extend(["-c", f"model.cost_tracking={self.config.cost_tracking}"])
        if self.config.temperature is not None:
            flags.extend(["-c", f"model.model_kwargs.temperature={self.config.temperature}"])
        if self.config.ensure_alternating_roles:
            # Must use lowercase "true" so mini-swe's json.loads() parses it as a boolean
            flags.extend(["-c", "model.model_kwargs.ensure_alternating_roles=true"])
            # Override assistant_continue_message from string to dict — litellm's
            # ensure_alternating_roles inserts this into the message list, and
            # downstream code expects dicts with a "role" key, not bare strings.
            flags.extend(["-c", 'model.model_kwargs.assistant_continue_message={"role":"assistant","content":"continue"}'])
        return flags

    def _build_command(
        self,
        prompt: str,
        working_dir: str,
        resume_session: bool
    ) -> List[str]:
        """Construct Mini SWE CLI command."""
        cmd_parts = [
            *self.cli_prefix,
            "--task",
            prompt,
            "--exit-immediately",
            "--yolo",
            "--output",
            self.conversation_path,
        ]

        # Add resume flag if resuming
        if resume_session and self.conversation_path:
            cmd_parts += ["--resume", self.conversation_path]

        return cmd_parts

    def _parse_response(self, result: subprocess.CompletedProcess) -> dict:
        """Parse plain text response from Mini SWE."""
        if result.returncode == 0 and result.stdout:
            # Mini returns plain text output, not JSON
            content = result.stdout.strip()

            # Try to extract token usage if available in stderr or stdout
            token_info = self._extract_token_usage_from_text(result.stdout, result.stderr)

            return {
                "content": content,
                "success": True,
                **token_info,
            }
        else:
            logger.warning(
                f"Non-zero return code or empty stdout: {result.returncode}"
            )
            logger.warning(f"out: {result.stdout}")
            logger.warning(f"err: {result.stderr}")
            return {
                "error": "Command failed or returned empty output",
                "success": False,
                "stderr": result.stderr,
                "stdout": result.stdout,
                "returncode": result.returncode,
            }

    def _should_retry(self, result: subprocess.CompletedProcess, response: dict) -> bool:
        """Retry if command returned non-zero exit code."""
        return result.returncode != 0

    def _extract_token_usage(self, response: dict) -> dict:
        """Extract token usage from response, including cost, cache tokens, and api_calls."""
        return {
            "input_tokens": response.get("input_tokens", 0),
            "output_tokens": response.get("output_tokens", 0),
            "total_tokens": response.get("total_tokens", 0),
            "cache_read_input_tokens": response.get("cache_read_input_tokens", 0),
            "cache_creation_input_tokens": response.get("cache_creation_input_tokens", 0),
            "total_cost": response.get("total_cost", 0),
            "api_calls": response.get("api_calls", 0),
        }

    def _extract_token_usage_from_text(self, stdout: str, stderr: str) -> dict:
        """Extract token usage from mini output.

        Looks for a JSON line with usage data, e.g.:
        {"usage": {"prompt_tokens": 282385, "completion_tokens": 8924, "total_tokens": 291309}, "cost": 0.29, "api_calls": 27}

        Args:
            stdout: Standard output from mini command
            stderr: Standard error from mini command

        Returns:
            Dictionary with token usage information
        """
        combined_output = stdout + "\n" + stderr

        # Search for JSON line containing "usage" key
        for line in reversed(combined_output.splitlines()):
            line = line.strip()
            if not line.startswith("{") or '"usage"' not in line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue

            if "usage" not in data:
                continue

            usage = data["usage"]
            token_info = {
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
                "cache_read_input_tokens": usage.get("cache_read_input_tokens", 0),
                "cache_creation_input_tokens": usage.get("cache_creation_input_tokens", 0),
                "total_cost": data.get("cost", 0),
                "api_calls": data.get("api_calls", 0),
            }
            logger.info(f"Token usage: {token_info}")
            return token_info

        logger.warning("No usage JSON found in output")
        return {}

    def _on_session_start(self, working_dir: str):
        """Set conversation path at session start."""
        super()._on_session_start(working_dir)
        self.conversation_path = "./mini_conversation.json"

    def reset(self) -> None:
        """Reset the agent state."""
        self.conversation_path = None
        logger.info("Agent reset, conversation path cleared")

    def add_agent_specific_prompt(self, prompt: str) -> str:
        return (
            prompt
            + """
Reminder:
- Make sure to validate incoming data.
- Ensure run_server.sh takes care of loading any dependencies if there are any.
"""
        )
