"""Base class for CLI-based agents with common retry logic and execution patterns."""

import os
import subprocess
import logging
import tempfile
import time
from abc import abstractmethod
from dataclasses import dataclass, field
from typing import Optional, List

from pathlib import Path

from staminabench.agent import Agent
from staminabench.docker_environment import DockerEnvironment, redact_env_values
from staminabench.user import User
from staminabench.environment import Environment
from staminabench.trajectory_info import TrajectoryInfo
from staminabench.configs import ConfigBase

VLLM_PROXY_SCRIPT = Path(__file__).parent / "docker" / "vllm_litellm_proxy.py"

# Linux limits one command-line argument to 128 KiB, the null byte at its end included (MAX_ARG_STRLEN).
MAX_ARG_STRLEN = 128 * 1024

logging.basicConfig(
    level=logging.INFO,
    format="%(processName)s %(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@dataclass
class LiteLLMProxyConfig(ConfigBase):
    """Config for an in-container litellm proxy that fixes role ordering issues."""
    enabled: bool = False
    backend_type: str = "vllm"  # "vllm" or "bedrock"
    vllm_base_url: str = ""
    vllm_model: str = ""
    bedrock_model: str = ""
    aws_region: str = "us-east-1"
    port: int = 4000
    python_bin: str = "python3"


@dataclass
class CLIAgentConfig(ConfigBase):
    """Base configuration for CLI-based agents."""

    max_steps: int = 1000
    timeout_mins: int = 120
    use_docker: bool = True
    retries: int = 10
    retry_timeout: bool = True  # Whether to retry on timeout
    max_backoff_seconds: int = 3600  # Cap exponential backoff (1 hour)
    health_check_interval_secs: int = 30  # How often to check agent liveness
    health_check_grace_secs: int = 120  # Wait before starting liveness checks
    litellm_proxy: LiteLLMProxyConfig = field(default_factory=LiteLLMProxyConfig)


class CLIBasedAgent(Agent):
    """Base class for agents that wrap CLI tools.

    Provides common functionality:
    - Retry logic with exponential backoff
    - Docker integration
    - Trajectory tracking
    - Token usage accumulation
    - Standard run loop

    Subclasses must implement:
    - _build_command(): Construct CLI command
    - _parse_response(): Parse subprocess result
    - _should_retry(): Decide if command should be retried
    """

    # Whether the command reads the prompt on stdin. Otherwise _build_command puts it in the command, as one
    # argument, which Linux limits to 128 KiB (MAX_ARG_STRLEN).
    PROMPT_ON_STDIN = False

    def __init__(self, config: CLIAgentConfig):
        self.config = config
        self.use_docker = config.use_docker
        self.docker_env = None
        self.env = None

    @abstractmethod
    def _build_command(
        self, prompt: str, working_dir: str, resume_session: bool
    ) -> List[str]:
        """Construct CLI command parts.

        Args:
            prompt: User prompt/message
            working_dir: Working directory for command
            resume_session: Whether resuming existing session

        Returns:
            List of command parts (e.g., ['mini', '-p', prompt, ...])
        """
        pass

    @abstractmethod
    def _parse_response(self, result: subprocess.CompletedProcess) -> dict:
        """Parse subprocess result into standardized response.

        Args:
            result: Completed subprocess result

        Returns:
            Dictionary with keys:
            - 'content': str - Main response text
            - 'success': bool - True if command succeeded
            - 'error': str - Error message (if failed)
            - Additional fields like token info (optional)
        """
        pass

    @abstractmethod
    def _should_retry(
        self, result: subprocess.CompletedProcess, response: dict
    ) -> bool:
        """Decide if failed command should be retried.

        Args:
            result: Subprocess result
            response: Parsed response dict

        Returns:
            True to retry, False to fail immediately
        """
        pass

    def _extract_token_usage(self, response: dict) -> dict:
        """Extract token usage into standardized format.

        Default implementation: Simple aggregation (int values).
        Override for custom behavior (e.g., per-model breakdown).

        Args:
            response: Parsed response dict

        Returns:
            Dictionary with token counts
        """
        return {
            "input_tokens": response.get("input_tokens", 0),
            "output_tokens": response.get("output_tokens", 0),
            "total_tokens": response.get("total_tokens", 0),
        }

    def _on_step_start(self, step_count: int, prompt: str):
        """Called before each step. Override for custom behavior.

        Args:
            step_count: Current step number
            prompt: User prompt for this step
        """
        pass

    def _on_session_start(self, working_dir: str):
        """Called once at run start. Override for initialization.

        Args:
            working_dir: Working directory path
        """
        self._start_litellm_proxy_if_configured()

    def _start_litellm_proxy_if_configured(self):
        """Start an in-container litellm proxy if configured.

        Copies vllm_litellm_proxy.py into the container and starts it as a
        background process. The proxy applies litellm.modify_params=True to
        fix role ordering issues that vLLM strictly rejects.
        """
        proxy_cfg = self.config.litellm_proxy
        if not proxy_cfg.enabled or not self.docker_env:
            return

        if not VLLM_PROXY_SCRIPT.exists():
            raise FileNotFoundError(f"vLLM proxy script not found: {VLLM_PROXY_SCRIPT}")

        subprocess.run(
            ["docker", "cp", str(VLLM_PROXY_SCRIPT),
             f"{self.docker_env.container_id}:/opt/vllm_litellm_proxy.py"],
            check=True,
        )

        env_vars = f"BACKEND_TYPE={proxy_cfg.backend_type} PROXY_PORT={proxy_cfg.port} "
        if proxy_cfg.backend_type == "vllm":
            env_vars += f"VLLM_BASE_URL={proxy_cfg.vllm_base_url} VLLM_MODEL={proxy_cfg.vllm_model} "
        elif proxy_cfg.backend_type == "bedrock":
            env_vars += f"BEDROCK_MODEL={proxy_cfg.bedrock_model} AWS_REGION={proxy_cfg.aws_region} "

        start_cmd = (
            f"{env_vars}"
            f"nohup {proxy_cfg.python_bin} /opt/vllm_litellm_proxy.py "
            f"> /tmp/litellm_proxy.log 2>&1 &"
        )
        self.docker_env.execute(start_cmd)

        time.sleep(2)
        result = self.docker_env.execute(f"curl -s http://127.0.0.1:{proxy_cfg.port}/health")
        if "ok" in result.stdout:
            logger.info(f"LiteLLM proxy started on container port {proxy_cfg.port}")
        else:
            logger.warning(f"LiteLLM proxy may not be ready: {result.stdout}")

    def _prepare_command(self, cmd_parts: List[str], working_dir: str) -> List[str]:
        """Hook to modify command before execution (e.g., dockerize).

        Args:
            cmd_parts: Command parts from _build_command()
            working_dir: Working directory

        Returns:
            Modified command parts
        """
        if self.use_docker and self.docker_env:
            return self.docker_env.dockerize_command(cmd_parts, stdin=self.PROMPT_ON_STDIN)
        return cmd_parts

    def _get_log_filename(self, output_dir: str, step_count: int) -> str:
        """Get log filename for this step.

        Args:
            output_dir: Output directory
            step_count: Current step number

        Returns:
            Full path to log file
        """
        agent_logs_dir = os.path.join(output_dir, "agent_logs")
        os.makedirs(agent_logs_dir, exist_ok=True)
        return os.path.join(agent_logs_dir, f"step_{step_count}.txt")

    def _finalize_trajectory(self, trajectory_info: "TrajectoryInfo", working_dir: str):
        """Called after run completes to add final data to trajectory summary.

        Override this method to add agent-specific data to the trajectory summary
        (e.g., session IDs, final cost calculations from external tools).

        Args:
            trajectory_info: TrajectoryInfo object to modify
            working_dir: Working directory path
        """
        pass

    def _log_command_output(
        self,
        output_file: str,
        cmd_parts: List[str],
        result: subprocess.CompletedProcess,
        attempt: int,
    ):
        """Log command execution to file.

        Args:
            output_file: Path to log file
            cmd_parts: Command parts
            result: Subprocess result
            attempt: Retry attempt number (0-indexed)
        """
        with open(output_file, "a") as f:
            f.write(f"\n{'=' * 60}\n")
            f.write(f"Command: {' '.join(redact_env_values(cmd_parts))}\n")
            if attempt > 0:
                f.write(f"Retry: {attempt + 1}/{self.config.retries}\n")
            f.write(f"{'=' * 60}\n")
            f.write(f"STDOUT:\n{result.stdout}\n")
            f.write(f"STDERR:\n{result.stderr}\n")
            f.write(f"Return code: {result.returncode}\n")

    _PID_FILE = "/tmp/.agent_cmd_pid"

    def _wrap_command_with_pid_tracking(self, cmd_parts: List[str]) -> List[str]:
        """Wrap a command so it records its PID inside the container.

        Replaces the in-container command with a bash wrapper that writes $$
        to a known file, then exec's into the original command (keeping the
        same PID). This lets us kill the exact process on timeout.
        """
        return [
            "bash", "-c",
            f'echo $$ > {self._PID_FILE}; exec "$@"',
            "_",  # placeholder for $0
        ] + cmd_parts

    def _kill_orphaned_container_process(self) -> None:
        """Kill the tracked in-container process and its children after a timeout.

        Reads the PID recorded by _wrap_command_with_pid_tracking and sends
        SIGKILL to it and its child processes.
        """
        if not self.use_docker or not self.docker_env:
            return

        result = self.docker_env.execute(f"cat {self._PID_FILE}", timeout=5)
        pid = result.stdout.strip()
        if not pid or not pid.isdigit():
            logger.warning(f"Could not read agent PID from container: '{result.stdout}'")
            return

        logger.info(f"Killing timed-out process (PID {pid}) and its children inside container")
        # Kill children first, then the process itself
        self.docker_env.execute(f"pkill -9 -P {pid} || true", timeout=5)
        self.docker_env.execute(f"kill -9 {pid} || true", timeout=5)

    def _is_agent_process_alive(self) -> bool:
        """Check if the tracked agent process is still alive inside the container.

        Reads the PID written by _wrap_command_with_pid_tracking and sends
        signal 0 to check existence. Returns True if alive or if the check
        is inconclusive (e.g. docker exec itself times out).
        """
        if not self.docker_env:
            return True

        result = self.docker_env.execute(
            f"kill -0 $(cat {self._PID_FILE} 2>/dev/null) 2>/dev/null",
            timeout=10,
        )
        # If the health check itself failed (e.g. docker exec hung), assume alive
        # to avoid false positives — the hard timeout handles that case.
        if result.error:
            logger.warning(f"Health check inconclusive: {result.error}")
            return True
        return result.returncode == 0

    def _run_with_health_monitoring(
        self, cmd_parts: List[str], working_dir: str, stdin_text: Optional[str] = None
    ) -> subprocess.CompletedProcess:
        """Run subprocess with periodic health checks for the in-container agent.

        Uses Popen + poll loop instead of subprocess.run() so we can detect
        dead agent processes in ~30s instead of waiting for the full hard timeout.

        Output is captured via temp files to avoid pipe-buffer deadlocks. stdin_text, if given, is fed from a temp
        file for the same reason.

        Raises:
            subprocess.TimeoutExpired: On hard timeout or dead agent detection.
        """
        stdout_path = tempfile.mktemp(prefix="agent_stdout_")
        stderr_path = tempfile.mktemp(prefix="agent_stderr_")

        try:
            with (
                open(stdout_path, "w") as stdout_f,
                open(stderr_path, "w") as stderr_f,
                tempfile.TemporaryFile("w+", encoding="utf-8") as stdin_f,
            ):
                if stdin_text is not None:
                    stdin_f.write(stdin_text)
                    stdin_f.seek(0)
                process = subprocess.Popen(
                    cmd_parts,
                    cwd=working_dir,
                    stdin=stdin_f if stdin_text is not None else None,
                    stdout=stdout_f,
                    stderr=stderr_f,
                    text=True,
                )

                start_time = time.time()

                while process.poll() is None:
                    elapsed = time.time() - start_time

                    # Hard timeout
                    if elapsed > self.config.timeout_mins * 60:
                        logger.error(
                            f"Hard timeout after {elapsed:.0f}s "
                            f"(limit: {self.config.timeout_mins}min)"
                        )
                        process.kill()
                        process.wait()
                        raise subprocess.TimeoutExpired(
                            cmd_parts, self.config.timeout_mins * 60
                        )

                    # Agent liveness check (after grace period)
                    if (
                        self.use_docker
                        and self.docker_env
                        and elapsed > self.config.health_check_grace_secs
                        and not self._is_agent_process_alive()
                    ):
                        logger.error(
                            f"Agent process died inside container after {elapsed:.0f}s"
                        )
                        process.kill()
                        process.wait()
                        raise subprocess.TimeoutExpired(cmd_parts, elapsed)

                    time.sleep(self.config.health_check_interval_secs)

            with open(stdout_path, "r", errors="replace") as f:
                stdout = f.read()
            with open(stderr_path, "r", errors="replace") as f:
                stderr = f.read()

            return subprocess.CompletedProcess(
                args=cmd_parts,
                returncode=process.returncode,
                stdout=stdout,
                stderr=stderr,
            )
        finally:
            for path in (stdout_path, stderr_path):
                if os.path.exists(path):
                    os.unlink(path)

    def _execute_command_with_retry(
        self,
        prompt: str,
        working_dir: str,
        resume_session: bool = False,
        output_file: Optional[str] = None,
    ) -> dict:
        """Execute CLI command with exponential backoff retry logic.

        Args:
            prompt: User prompt/message
            working_dir: Working directory
            resume_session: Whether to resume existing session
            output_file: Optional log file path

        Returns:
            Parsed response dictionary
        """
        # Build command using template method
        cmd_parts = self._build_command(prompt, working_dir, resume_session)

        # Wrap with PID tracking before dockerizing so the wrapper runs
        # inside the container and records the in-container PID
        if self.use_docker:
            cmd_parts = self._wrap_command_with_pid_tracking(cmd_parts)

        # Prepare command (dockerize if needed) using hook
        cmd_parts = self._prepare_command(cmd_parts, working_dir)

        # Without this check, Popen fails with "Argument list too long" on every retry.
        longest = max(len(part.encode()) for part in cmd_parts)
        if longest >= MAX_ARG_STRLEN:
            raise ValueError(
                f"{type(self).__name__} puts the prompt in the command as one argument. This argument is "
                f"{longest} bytes, and Linux allows at most {MAX_ARG_STRLEN - 1}."
            )

        logger.info(f"Executing: {' '.join(redact_env_values(cmd_parts))}")
        stdin_text = prompt if self.PROMPT_ON_STDIN else None
        if stdin_text is not None:
            logger.info(f"Prompt on stdin ({len(stdin_text.encode())} bytes): {stdin_text}")

        last_error = None

        for attempt in range(self.config.retries):
            if attempt > 0:
                wait_time = min(2**attempt, self.config.max_backoff_seconds)
                logger.info(
                    f"Retry {attempt + 1}/{self.config.retries} after {wait_time}s"
                )
                time.sleep(wait_time)

            result = None

            try:
                result = self._run_with_health_monitoring(cmd_parts, working_dir, stdin_text)

                # Log if requested
                if output_file:
                    self._log_command_output(output_file, cmd_parts, result, attempt)

                # Parse using template method
                response = self._parse_response(result)

                # Check retry using template method
                if not response.get("success") and self._should_retry(result, response):
                    logger.warning("Agent command failed")
                    logger.warning(f"stdout\n{result.stdout}")
                    logger.warning(f"stderr:\n{result.stderr}")
                    logger.warning(f"returncode: {result.returncode}")
                    last_error = response
                else:
                    return response

            except subprocess.TimeoutExpired:
                logger.error(f"Timeout after {self.config.timeout_mins} minutes")
                self._kill_orphaned_container_process()
                if not self.config.retry_timeout:
                    return {
                        "error": "Command timeout",
                        "timeout_mins": self.config.timeout_mins,
                    }
                last_error = {"error": "Timeout"}
                continue

            except Exception as e:
                import traceback

                description = traceback.format_exc()

                logger.error(f"Error: {description}")
                last_error = {"error": str(description)}
                if result is not None:
                    if hasattr(result, "stdout"):
                        logger.error(f"stdout: {result.stdout}")
                    if hasattr(result, "stderr"):
                        logger.error(f"stderr: {result.stderr}")
                    if hasattr(result, "returncode"):
                        logger.error(f"returncode: {result.stderr}")
                continue

        # All retries exhausted
        logger.error(f"All {self.config.retries} retries failed")
        if last_error:
            last_error["retries_exhausted"] = True
        return last_error or {"error": "All retries exhausted"}

    def _start_docker_container_if_needed(self, env: Environment, working_dir: str):
        """Setup docker environment if needed.

        Args:
            env: Environment instance
            working_dir: Working directory
        """
        if self.use_docker:
            if isinstance(env, DockerEnvironment):
                logger.info("Using DockerEnvironment")
                self.docker_env = env
            else:
                raise RuntimeError("Docker environment not provided")
        else:
            self.docker_env = None

    def run(
        self,
        env: Environment,
        user: User,
        prompt: str,
        working_dir: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> TrajectoryInfo:
        """Standard run loop for CLI agents.

        Args:
            env: Environment instance
            user: User interface
            prompt: Initial prompt/task
            working_dir: Working directory (optional)
            output_dir: Output directory for logs (optional)

        Returns:
            TrajectoryInfo with execution details
        """
        logger.info(f"Starting {self.__class__.__name__}")

        self.reset()
        self.env = env

        # Initialize trajectory
        trajectory_info = TrajectoryInfo(
            None if not output_dir else os.path.join(output_dir, "trajectory.json")
        )

        # Setup working directory
        if working_dir:
            os.makedirs(working_dir, exist_ok=True)
        else:
            working_dir = os.getcwd()
        os.chmod(working_dir, 0o777)

        self._start_docker_container_if_needed(env, working_dir)
        self._on_session_start(working_dir)

        trajectory_info.log_prompt(prompt)

        # Main loop
        step_count = 0
        cost_dict = {}
        current_prompt = prompt
        is_first_message = True

        try:
            while step_count < self.config.max_steps:
                step_count += 1
                logger.info(f"Step {step_count}/{self.config.max_steps}")

                self.pretty_print_user(step_count, current_prompt)
                self._on_step_start(step_count, current_prompt)

                log_file = (
                    self._get_log_filename(output_dir, step_count)
                    if output_dir
                    else None
                )

                # Execute command with retry
                response = self._execute_command_with_retry(
                    prompt=current_prompt,
                    working_dir=working_dir,
                    resume_session=not is_first_message,
                    output_file=log_file,
                )

                is_first_message = False

                # Handle errors
                if "error" in response:
                    logger.error(f"Error: {response['error']}")
                    self.pretty_print_error(f"Error: {response['error']}")
                    trajectory_info.add_entry(entry_type="error", content=response)
                    break

                content = response.get("content", "No content")
                self.pretty_print_assistant(step_count, content)

                # Extract and accumulate tokens
                token_info = self._extract_token_usage(response)
                cost_dict = self._add_cost_dicts(cost_dict, token_info)

                # Add to trajectory
                trajectory_info.add_entry(
                    entry_type="assistant",
                    content=content,
                    input_tokens=token_info.get("input_tokens"),
                    output_tokens=token_info.get("output_tokens"),
                    total_tokens=token_info.get("total_tokens"),
                )

                # User interaction
                user.send_message(content)
                next_message = user.get_message()
                if next_message is None:
                    logger.info("No further input, ending session")
                    break

                current_prompt = next_message
                trajectory_info.log_user_input(next_message)

                # Update summary
                trajectory_info.update_summary(
                    n_steps=step_count,
                    completed=(step_count < self.config.max_steps),
                    cost=cost_dict,
                )
                trajectory_info.save_to_json()

        except Exception as e:
            logger.exception(f"Error during run: {e}")
            trajectory_info.add_entry(entry_type="error", content=str(e))
        finally:
            # Always attempt to save trajectory and finalize, even on KeyboardInterrupt
            try:
                self._finalize_trajectory(trajectory_info, working_dir)
            except Exception:
                logger.warning("Failed to finalize trajectory", exc_info=True)
            try:
                trajectory_info.save_to_json()
            except Exception:
                logger.warning("Failed to save trajectory", exc_info=True)

        self.env = None
        return trajectory_info

    def _add_cost_dicts(self, dict1: dict, dict2: dict) -> dict:
        """Add two cost dictionaries, handling nested dicts and numeric values.

        Keys missing in one dict are treated as 0 for numbers, or copied for nested dicts.

        Args:
            dict1: First dictionary
            dict2: Second dictionary

        Returns:
            Combined dictionary
        """
        all_keys = set(dict1.keys()) | set(dict2.keys())
        result = {}

        for key in all_keys:
            has_key1 = key in dict1
            has_key2 = key in dict2

            if not has_key1:
                # Only in dict2
                val2 = dict2[key]
                result[key] = (
                    self._deep_copy_dict(val2) if isinstance(val2, dict) else val2
                )
            elif not has_key2:
                # Only in dict1
                val1 = dict1[key]
                result[key] = (
                    self._deep_copy_dict(val1) if isinstance(val1, dict) else val1
                )
            else:
                # Both have key
                val1, val2 = dict1[key], dict2[key]
                if isinstance(val1, dict) and isinstance(val2, dict):
                    result[key] = self._add_cost_dicts(val1, val2)
                elif isinstance(val1, (int, float)) and isinstance(val2, (int, float)):
                    result[key] = val1 + val2
                elif type(val1) == type(val2):
                    result[key] = val2
                else:
                    raise ValueError(f"Cannot add different types for key '{key}'")

        return result

    def _deep_copy_dict(self, d: dict) -> dict:
        """Deep copy a dictionary.

        Args:
            d: Dictionary to copy

        Returns:
            Deep copy of dictionary
        """
        result = {}
        for key, val in d.items():
            result[key] = self._deep_copy_dict(val) if isinstance(val, dict) else val
        return result
