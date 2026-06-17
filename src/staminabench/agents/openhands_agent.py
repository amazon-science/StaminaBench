import json
import os
import re
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from staminabench.agents.cli_agent import CLIBasedAgent, CLIAgentConfig
from staminabench.trajectory_info import TrajectoryInfo

logging.basicConfig(
    level=logging.INFO,
    format="%(processName)s %(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


WRAPPER_SCRIPT_PATH = Path(__file__).parent / "docker" / "openhands_wrapper.py"


@dataclass
class OpenHandsAgentConfig(CLIAgentConfig):
    """Configuration for OpenHands agent."""
    openhands_command: str = "openhands"
    model: Optional[str] = None  # e.g. "bedrock/zai.glm-5" — passed as LLM_MODEL env var
    max_output_tokens: Optional[int] = None  # caps litellm's max_output_tokens via wrapper


class OpenHandsAgent(CLIBasedAgent):
    """Agent wrapper for OpenHands CLI.

    Uses OpenHands CLI in headless mode with JSON output.
    Automatically resumes conversations across multiple steps.
    """

    def __init__(self, config: OpenHandsAgentConfig):
        super().__init__(config)
        self.config = config
        if config.max_output_tokens and config.use_docker:
            self.openhands_cli_path = "/opt/openhands_wrapper.py"
            self._use_wrapper = True
        else:
            # `openhands` is on PATH in agent-benchmarking:openhands (uv
            # tool install writes a shim to /usr/local/bin). Outside
            # Docker we trust the user has it on PATH.
            self.openhands_cli_path = self.config.openhands_command
            self._use_wrapper = False
        self.conversation_id = None

    def _build_command(
        self, prompt: str, working_dir: str, resume_session: bool
    ) -> List[str]:
        """Construct OpenHands CLI command.

        Args:
            prompt: Task description
            working_dir: Working directory
            resume_session: Whether to resume existing conversation

        Returns:
            Command parts list
        """
        if self._use_wrapper:
            cmd_parts = [
                "/home/ubuntu/.local/share/uv/tools/openhands/bin/python",
                self.openhands_cli_path,
            ]
        else:
            cmd_parts = [self.openhands_cli_path]

        cmd_parts.extend([
            "-t",
            prompt,
            "--headless",
            "--override-with-envs",
            "--always-approve",
            "--json",
        ])

        # Add resume flag if we have a conversation ID
        if resume_session and self.conversation_id:
            # Insert --resume before -t (after command/wrapper path)
            insert_pos = 2 if self._use_wrapper else 1
            cmd_parts.insert(insert_pos, "--resume")
            cmd_parts.insert(insert_pos + 1, self.conversation_id)

        return cmd_parts

    def _prepare_command(self, cmd_parts: List[str], working_dir: str) -> List[str]:
        """Dockerize command and inject LLM_MODEL env var if model is configured."""
        if self.use_docker and self.docker_env:
            docker_cmd = [
                "docker", "exec",
                *self.docker_env._exec_user_args(),
                *self.docker_env.exec_env_flags,
                "-w", self.docker_env.container_working_dir,
            ]
            if self.config.model:
                docker_cmd.extend(["-e", f"LLM_MODEL={self.config.model}"])
            # `openhands --override-with-envs` requires LLM_API_KEY to be
            # set even when authenticating via Bedrock (which doesn't use
            # an API key). Provide a placeholder so the CLI doesn't bail.
            docker_cmd.extend(["-e", "LLM_API_KEY=unused"])
            if self.config.max_output_tokens:
                docker_cmd.extend([
                    "-e", f"_OPENHANDS_MAX_OUTPUT_TOKENS={self.config.max_output_tokens}",
                ])
            docker_cmd.append(self.docker_env.container_id)
            return docker_cmd + cmd_parts
        return cmd_parts

    def _parse_response(self, result) -> dict:
        """Parse JSON output from OpenHands CLI.

        OpenHands outputs multiple JSON event blocks and a final metrics block:
        - --JSON Event-- blocks contain action/observation events
        - --JSON Metrics-- block contains usage metrics
        - Last line contains conversation ID

        Args:
            result: Subprocess result

        Returns:
            Dictionary with parsed response including:
            - success: bool
            - content: str (agent's final message)
            - metrics: dict (token usage)
            - conversation_id: str
        """
        if result.returncode != 0:
            return {
                "error": "Non-zero returncode",
                "success": False,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "returncode": result.returncode,
            }

        stdout = result.stdout

        # Extract conversation ID from last line
        conversation_id_match = re.search(
            r"Conversation ID:\s+([a-f0-9-]+)", stdout
        )
        if conversation_id_match:
            self.conversation_id = conversation_id_match.group(1)
            logger.info(f"Stored conversation ID: {self.conversation_id}")

        # Extract metrics JSON (last JSON block after --JSON Metrics--)
        metrics = {}
        metrics_match = re.search(
            r"--JSON Metrics--\s*\n(\{.*?\})\s*(?:Goodbye|Conversation ID)",
            stdout,
            re.DOTALL,
        )
        if metrics_match:
            try:
                metrics_json = json.loads(metrics_match.group(1))
                metrics = metrics_json.get("metrics", {})
                logger.info(f"Parsed metrics: {metrics}")
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse metrics JSON: {e}")

        # Extract all event JSONs to find agent's final message
        events = []
        for match in re.finditer(
            r"--JSON Event--\s*\n(\{.*?\})\s*(?=--JSON Event--|--JSON Metrics--|Agent finished|Goodbye)",
            stdout,
            re.DOTALL,
        ):
            try:
                event = json.loads(match.group(1))
                events.append(event)
            except json.JSONDecodeError:
                continue

        # Find last agent message
        content = "No content"
        for event in reversed(events):
            if event.get("kind") == "MessageEvent" and event.get("source") == "agent":
                llm_message = event.get("llm_message", {})
                message_content = llm_message.get("content", [])
                if message_content:
                    # Extract text from content array
                    text_parts = [
                        item.get("text", "")
                        for item in message_content
                        if item.get("type") == "text"
                    ]
                    if text_parts:
                        content = "\n".join(text_parts)
                        break

        return {
            "success": True,
            "content": content,
            "metrics": metrics,
            "conversation_id": self.conversation_id,
            "stdout": stdout,
            "stderr": result.stderr,
        }

    def _should_retry(self, result, response: dict) -> bool:
        """Retry if command failed.

        Args:
            result: Subprocess result
            response: Parsed response

        Returns:
            True to retry, False otherwise
        """
        # Retry on non-zero return code
        if result.returncode != 0:
            return True
        # Don't retry on success
        return not response.get("success", False)

    def _extract_token_usage(self, response: dict) -> dict:
        """Extract token usage from metrics.

        Args:
            response: Parsed response with metrics

        Returns:
            Dictionary with token counts and cost
        """
        metrics = response.get("metrics", {})

        input_tokens = metrics.get("input_tokens", 0)
        output_tokens = metrics.get("output_tokens", 0)
        cache_read_tokens = metrics.get("cache_read_tokens", 0)
        cache_write_tokens = metrics.get("cache_write_tokens", 0)
        total_tokens = input_tokens + output_tokens + cache_read_tokens
        cost_usd = metrics.get("cost_usd", 0)

        logger.info(
            f"Token usage: {input_tokens} input + {cache_read_tokens} cache_read + "
            f"{cache_write_tokens} cache_write + {output_tokens} output = {total_tokens} total"
        )
        logger.info(f"Cost: ${cost_usd:.6f}")

        return {
            "input_tokens": input_tokens,
            "cache_read_tokens": cache_read_tokens,
            "cache_write_tokens": cache_write_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "total_cost": cost_usd,
        }

    def _start_docker_container_if_needed(self, env, working_dir: str):
        """Start container, then copy wrapper if max_output_tokens is configured."""
        super()._start_docker_container_if_needed(env, working_dir)
        self._copy_wrapper_to_container()

    def _copy_wrapper_to_container(self) -> None:
        """Copy the openhands_wrapper.py into the Docker container."""
        if not self.use_docker or not self.docker_env or not self._use_wrapper:
            return
        if not WRAPPER_SCRIPT_PATH.exists():
            raise FileNotFoundError(f"OpenHands wrapper not found: {WRAPPER_SCRIPT_PATH}")
        import subprocess
        subprocess.run(
            ["docker", "cp", str(WRAPPER_SCRIPT_PATH),
             f"{self.docker_env.container_id}:/opt/openhands_wrapper.py"],
            check=True,
        )
        logger.info("Copied openhands_wrapper.py to container")

    def _copy_openhands_conversations_from_docker(self, output_dir: str) -> None:
        """Copy ~/.openhands/conversations folder from Docker container to host."""
        if not self.use_docker or not self.docker_env:
            logger.info("Not using Docker, skipping .openhands conversations copy")
            return

        destination_dir = os.path.join(output_dir, "openhands_session_data")
        self.docker_env.copy_from_container("~/.openhands/conversations", destination_dir)

    def _finalize_trajectory(self, trajectory_info: TrajectoryInfo, working_dir: str):
        """Add conversation_id to trajectory summary and copy conversation data."""
        if self.conversation_id:
            trajectory_info.summary["conversation_id"] = self.conversation_id

        # Copy .openhands/conversations from Docker to host
        if trajectory_info.logging_path:
            output_dir = str(Path(trajectory_info.logging_path).parent)
            self._copy_openhands_conversations_from_docker(output_dir)

    def reset(self) -> None:
        """Reset agent state."""
        self.conversation_id = None
        logger.info("Agent reset, conversation ID cleared")

    def add_agent_specific_prompt(self, prompt: str) -> str:
        """Add any agent-specific instructions to the prompt."""
        return prompt
