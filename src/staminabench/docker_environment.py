"""Docker-based execution environment for running agents in containers.

This module provides a Docker environment that implements the Environment interface,
spinning up a Docker container from an image and managing its lifecycle.
"""

import os
import subprocess
import logging
import socket
import time
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Tuple
from pathlib import Path
from staminabench.configs import ConfigBase

from staminabench.environment import Environment, CommandOutput

logger = logging.getLogger(__name__)


def find_free_port() -> int:
    """Find a free port on the system"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        s.listen(1)
        port = s.getsockname()[1]
    return port


def redact_env_values(cmd: List[str]) -> List[str]:
    """A copy of the docker command `cmd` in which the value of every `-e`/`--env` flag is `<redacted>`.

    These values include the AWS credentials of the host, so every docker command goes through this before it is
    logged.
    """
    shown = list(cmd)
    for i, token in enumerate(cmd):
        if token.startswith("--env="):
            shown[i] = "--env=" + _redact_assignment(token[len("--env="):])
        elif i > 0 and cmd[i - 1] in ("-e", "--env"):
            shown[i] = _redact_assignment(token)
    return shown


def _redact_assignment(assignment: str) -> str:
    """`KEY=<redacted>` for `KEY=VALUE`; a bare `KEY`, which docker reads from the host, stays as it is."""
    key, equals, _ = assignment.partition("=")
    return f"{key}=<redacted>" if equals else key


@dataclass
class DockerEnvironmentConfig(ConfigBase):
    image_name: str = "agent-benchmarking:mini"
    env_vars: Optional[Dict[str, str]] = None
    container_name: Optional[str] = None
    inherit_env_vars: bool = True
    extra_docker_args: str = ""


class DockerEnvironment(Environment):
    """Execution environment inside a Docker container.

    This environment starts a Docker container from an image, runs commands,
    reads files, and writes files inside the container.

    Args:
        image_name: Docker image to use (e.g., 'agent-benchmarking:mini')
        working_dir: Host directory to mount as workspace (default: temp directory)
        timeout: Default timeout in seconds for commands (default: 300)
        env_vars: Environment variables to pass to container (optional)
        container_name: Optional name for the container (auto-generated if None)

    Example:
        env = DockerEnvironment(image_name='agent-benchmarking:mini',
                                working_dir='/tmp/workspace')
        result = env.execute('ls -la')
        content = env.read_file('server.py')
        env.write_file('test.py', 'print("hello")')
        env.cleanup()  # Stop and remove container
    """

    def __init__(
        self,
        config: DockerEnvironmentConfig,
        working_dir: str,
    ):
        self.config = config
        self.host_working_dir = os.path.abspath(working_dir)
        self.container_working_dir = "/workspace"
        self.extra_docker_args = self.config.extra_docker_args.split() if self.config.extra_docker_args else []

        # If the user overrode -u or added -e flags via extra_docker_args, those
        # need to flow into every `docker exec` call too — not just `docker run`.
        # Parse them out once here so exec() and dockerize_command() can reuse them.
        self.exec_user_flag, self.exec_env_flags = self._extract_exec_overrides(
            self.extra_docker_args
        )

        # Start the container
        self.host_port = None
        self.container_port = 9999

        self.container_id = self._start_container(
            self.config.env_vars, self.config.container_name
        )
        logger.info(f"Started Docker environment with container {self.container_id}")

    def _start_container(
        self,
        env_vars: Optional[Dict[str, str]] = None,
        container_name: Optional[str] = None,
    ) -> str:
        """Start a long-running Docker container.

        Returns:
            Container ID
        """
        # Build docker run command
        self.host_port = find_free_port()
        cmd = [
            "docker",
            "run",
            "-p",
            f"{self.host_port}:{self.container_port}",  # connect the port
            "-u",
            f"{os.getuid()}:{os.getgid()}",  # permissions pain
            "-d",  # Detached mode (background)
            *self.extra_docker_args,
            "--rm",  # Auto-remove when stopped
        ]

        # Add container name if provided
        if container_name:
            cmd.extend(["--name", container_name])
        else:
            # Generate unique name
            cmd.extend(["--name", self._generate_container_name()])

        # Add environment variables (include AWS credentials by default)
        if self.config.inherit_env_vars:
            all_env_vars = self._get_aws_env_vars()
        else:
            all_env_vars = {}

        if env_vars:
            all_env_vars.update(env_vars)

        # Prevent Python from writing .pyc files that can cause stale cache issues
        all_env_vars.setdefault("PYTHONDONTWRITEBYTECODE", "1")

        for key, value in all_env_vars.items():
            if value is not None:
                cmd.extend(["-e", f"{key}={value}"])

        # Mount working directory
        cmd.extend(
            [
                "-v",
                f"{self.host_working_dir}:{self.container_working_dir}:rw",
                "-w",
                self.container_working_dir,
            ]
        )

        # Specify image and command to keep container alive
        cmd.extend(
            [
                self.config.image_name,
                "sleep",
                "infinity",
            ]
        )

        logger.info(f"Starting container: {' '.join(redact_env_values(cmd))}")

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
            )
            container_id = result.stdout.strip()
            logger.info(f"Started container: {container_id}")
            return container_id

        except subprocess.CalledProcessError as e:
            logger.error(f"Failed to start container: {e.stderr}")
            raise RuntimeError(f"Failed to start Docker container: {e.stderr}")

    def _generate_container_name(self) -> str:
        """Generate a unique container name."""
        pid = os.getpid()
        timestamp = int(time.time())
        return f"agent-env-{pid}-{timestamp}"

    @staticmethod
    def _extract_exec_overrides(args: List[str]) -> Tuple[List[str], List[str]]:
        """Pull -u <uid:gid> and -e <KEY=VAL> flags out of extra_docker_args.

        These need to apply to every `docker exec` call (not just `docker run`),
        otherwise workarounds like `-u 0:0 -e HOME=/root` documented in the
        README would silently fail at exec time.

        Returns:
            (user_flag, env_flags) where user_flag is e.g. ["-u", "0:0"] (or
            empty if -u wasn't overridden — exec will then default to the host
            UID/GID), and env_flags is a list like ["-e", "HOME=/root", ...].
        """
        user_flag: List[str] = []
        env_flags: List[str] = []
        i = 0
        while i < len(args):
            tok = args[i]
            if tok == "-u" and i + 1 < len(args):
                user_flag = ["-u", args[i + 1]]
                i += 2
            elif tok == "-e" and i + 1 < len(args):
                env_flags.extend(["-e", args[i + 1]])
                i += 2
            else:
                i += 1
        return user_flag, env_flags

    def _exec_user_args(self) -> List[str]:
        """Return the -u flags for `docker exec`. Honors extra_docker_args override."""
        if self.exec_user_flag:
            return self.exec_user_flag
        return ["-u", f"{os.getuid()}:{os.getgid()}"]

    @property
    def working_dir(self) -> str:
        """Get the working directory inside the container."""
        return self.container_working_dir

    def execute(
        self, command: str, timeout: Optional[int] = None, stdin: Optional[str] = None
    ) -> CommandOutput:
        """Execute a command inside the Docker container.

        Args:
            command: Shell command to execute
            timeout: Optional timeout in seconds
            stdin: Optional string piped to the command's stdin. Large payloads belong
                here instead of in `command`, which is limited by ARG_MAX.

        Returns:
            CommandOutput with stdout, stderr, returncode, and error
        """
        # `-i` keeps stdin open so piped input reaches the command inside the container.
        interactive = ["-i"] if stdin is not None else []
        cmd = [
            "docker",
            "exec",
            *interactive,
            *self._exec_user_args(),
            *self.exec_env_flags,
            "-w",
            self.container_working_dir,
            self.container_id,
            "bash",
            "-c",
            command,
        ]

        logger.info(f"Executing in container {self.container_id}: {command}")

        try:
            result = subprocess.run(
                cmd,
                input=stdin,
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            return CommandOutput(
                stdout=result.stdout,
                stderr=result.stderr,
                returncode=result.returncode,
                error=None,
            )

        except subprocess.TimeoutExpired:
            logger.error(f"Command timed out after {timeout}s: {command}")
            return CommandOutput(
                stdout="",
                stderr="",
                returncode=-1,
                error=f"Command timed out after {timeout} seconds",
            )
        except Exception as e:
            logger.error(f"Error executing command: {e}")
            return CommandOutput(
                stdout="",
                stderr="",
                returncode=-1,
                error=str(e),
            )

    def read_file(self, path: str) -> str:
        """Read a file from inside the Docker container.

        Args:
            path: Path to file (relative to working_dir or absolute)

        Returns:
            File contents as string, or error message if read fails
        """
        # Make path absolute if relative
        if not path.startswith("/"):
            path = os.path.join(self.container_working_dir, path)

        logger.info(f"Reading file from container: {path}")

        result = self.execute(f"cat '{path}'")

        if result.returncode != 0:
            error_msg = f"Error reading file {path}: {result.stderr}"
            logger.error(error_msg)
            return error_msg

        return result.stdout

    def write_file(self, path: str, content: str) -> None:
        """Write content to a file inside the Docker container.

        Args:
            path: Path to file (relative to working_dir or absolute)
            content: Content to write to the file
        """
        # Make path absolute if relative
        if not path.startswith("/"):
            path = os.path.join(self.container_working_dir, path)

        logger.info(f"Writing file to container: {path}")

        # Create parent directory if needed
        parent_dir = os.path.dirname(path)
        if parent_dir:
            self.execute(f"mkdir -p '{parent_dir}'")

        # The content goes through stdin. A large file in the command would overflow ARG_MAX.
        result = self.execute(f"cat > '{path}'", stdin=content)

        if result.returncode != 0:
            logger.error(f"Error writing file {path}: {result.stderr}")
            raise IOError(f"Failed to write file {path}: {result.stderr}")

    def cleanup(self) -> None:
        """Stop and remove the Docker container."""
        if not hasattr(self, "container_id") or not self.container_id:
            return

        logger.info(f"Stopping container {self.container_id}")

        try:
            # Docker will auto-remove due to --rm flag, we just need to stop it
            subprocess.run(
                ["docker", "stop", "-t", "30", self.container_id],
                capture_output=True,
                text=True,
                check=True,
            )
            logger.info(f"Stopped container {self.container_id}")

        except subprocess.CalledProcessError as e:
            logger.warning(f"Failed to stop container {self.container_id}: {e.stderr}")
            # Try force kill if graceful stop fails
            try:
                subprocess.run(
                    ["docker", "kill", self.container_id],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                logger.info(f"Force killed container {self.container_id}")
            except Exception as kill_error:
                logger.error(f"Failed to force kill container: {kill_error}")

    def __del__(self):
        """Cleanup container when object is deleted."""
        try:
            # Only cleanup if Python is not shutting down
            import sys

            if sys.meta_path is not None:
                self.cleanup()
        except Exception:
            # Ignore all errors during cleanup in destructor
            pass

    def _get_aws_env_vars(self) -> Dict[str, str]:
        """Get AWS credentials from environment variables or EC2 instance metadata.

        Falls back to IMDS (Instance Metadata Service) when env vars are not set,
        which is the case on EC2 instances using IAM roles.

        Returns:
            Dictionary with AWS credentials
        """
        access_key = os.getenv("AWS_ACCESS_KEY_ID")
        secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        session_token = os.getenv("AWS_SESSION_TOKEN")

        if not access_key or not secret_key:
            imds_creds = self._get_credentials_from_imds()
            if imds_creds:
                access_key = imds_creds["AccessKeyId"]
                secret_key = imds_creds["SecretAccessKey"]
                session_token = imds_creds["Token"]

        region = os.getenv("AWS_REGION", "us-east-1")
        env = {
            "AWS_ACCESS_KEY_ID": access_key,
            "AWS_SECRET_ACCESS_KEY": secret_key,
            "AWS_SESSION_TOKEN": session_token,
            "AWS_BEARER_TOKEN_BEDROCK": os.getenv("AWS_BEARER_TOKEN_BEDROCK"),
            "AWS_REGION": region,
            "AWS_REGION_NAME": region,
        }
        # Only forward AWS_PROFILE if explicitly set on the host. Hard-coding
        # "default" inside the container is misleading because no
        # ~/.aws/credentials is mounted in by default — the container would
        # try to look up a profile that doesn't exist there.
        if os.getenv("AWS_PROFILE"):
            env["AWS_PROFILE"] = os.environ["AWS_PROFILE"]
        return env

    def _get_credentials_from_imds(self) -> Optional[Dict[str, str]]:
        """Fetch temporary credentials from EC2 Instance Metadata Service (IMDSv2)."""
        import urllib.request

        try:
            # Get IMDSv2 token
            token_req = urllib.request.Request(
                "http://169.254.169.254/latest/api/token",
                method="PUT",
                headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"},
            )
            token = urllib.request.urlopen(token_req, timeout=2).read().decode()

            # Get IAM role name
            role_req = urllib.request.Request(
                "http://169.254.169.254/latest/meta-data/iam/security-credentials/",
                headers={"X-aws-ec2-metadata-token": token},
            )
            role = urllib.request.urlopen(role_req, timeout=2).read().decode().strip()

            # Get credentials for the role
            creds_req = urllib.request.Request(
                f"http://169.254.169.254/latest/meta-data/iam/security-credentials/{role}",
                headers={"X-aws-ec2-metadata-token": token},
            )
            import json
            creds = json.loads(urllib.request.urlopen(creds_req, timeout=2).read().decode())

            logger.info(f"Fetched AWS credentials from IMDS (role: {role})")
            return creds
        except Exception as e:
            logger.warning(f"Failed to get credentials from IMDS: {e}")
            return None

    def copy_from_container(self, container_path: str, host_destination: str) -> bool:
        """Copy a file or directory from the container to the host.

        Resolves paths starting with '~/' against the container's $HOME.

        Args:
            container_path: Path inside the container (supports ~/... for home-relative)
            host_destination: Destination path on the host

        Returns:
            True if copy succeeded, False otherwise
        """
        # Resolve ~ to actual home directory inside container
        if container_path.startswith("~/"):
            result = subprocess.run(
                ["docker", "exec", self.container_id, "bash", "-c", "echo $HOME"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            home_dir = result.stdout.strip()
            container_path = f"{home_dir}/{container_path[2:]}"

        # Check if path exists in container
        check_result = subprocess.run(
            ["docker", "exec", self.container_id, "test", "-e", container_path],
            capture_output=True,
            timeout=10,
        )

        if check_result.returncode != 0:
            logger.info(f"Path not found in container: {container_path}")
            return False

        os.makedirs(host_destination, exist_ok=True)

        logger.info(f"Copying {container_path} from container to {host_destination}")
        copy_result = subprocess.run(
            ["docker", "cp", f"{self.container_id}:{container_path}", host_destination],
            capture_output=True,
            text=True,
            timeout=60,
        )

        if copy_result.returncode == 0:
            logger.info(f"Successfully copied {container_path} to {host_destination}")
            return True
        else:
            logger.error(f"Failed to copy {container_path}: {copy_result.stderr}")
            return False

    def dockerize_command(self, command: List[str], stdin: bool = False) -> List[str]:
        """Prefix a command with docker exec to run it inside this container.

        Takes a command that would normally run on the host and converts it
        to run inside the Docker container using docker exec.

        Args:
            command: Command and arguments as a list (e.g., ['python', 'server.py'])
            stdin: Whether the command reads its stdin, which docker exec then passes on (`-i`)

        Returns:
            New command list with docker exec prefix

        Example:
            # Original command
            cmd = ['mini', '-p', 'Hello']

            # Dockerize it
            docker_cmd = env.dockerize_command(cmd)
            # Result: ['docker', 'exec', '-w', '/home/agentuser/workspace',
            #          'container_id', 'mini', '-p', 'Hello']

            # Run it
            subprocess.run(docker_cmd)
        """
        return [
            "docker",
            "exec",
            *(["-i"] if stdin else []),
            *self._exec_user_args(),
            *self.exec_env_flags,
            "-w",
            self.container_working_dir,
            self.container_id,
        ] + command

    def free_up_exposed_port(self):
        """Checks if any process inside the container is using the container port, and if it is, kills it.

        This method finds and kills any processes inside the container that are
        listening on the container port (9999). Useful for cleanup when a previous
        process (like a server) didn't shut down cleanly inside the container.

        Returns:
            bool: True if a process was found and killed, False otherwise

        Raises:
            RuntimeError: If the port is still in use after the kill.
        """
        if not hasattr(self, "container_port") or self.container_port is None:
            logger.warning("No container_port set, nothing to free up")
            return False

        logger.info(
            f"Checking for processes inside container using port {self.container_port}"
        )

        # Try multiple methods to find and kill processes using the port

        # Method 1: Try lsof (most reliable if available)
        result = self.execute(
            f"lsof -ti :{self.container_port} -sTCP:LISTEN 2>/dev/null"
        )

        if result.returncode == 0 and result.stdout.strip():
            # Found processes using the port with lsof
            pids = [
                p.strip() for p in result.stdout.strip().split("\n") if p.strip()
            ]
            logger.info(
                f"Found {len(pids)} process(es) using port {self.container_port} (lsof): {pids}"
            )

            killed = self._kill_pids(pids)
            self._await_port_released()
            return killed

        # Method 2: Try fuser
        fuser_result = self.execute(f"fuser {self.container_port}/tcp 2>/dev/null")

        if fuser_result.returncode == 0 and fuser_result.stdout.strip():
            # fuser outputs PIDs with trailing characters, extract just the numbers
            pids = [
                p.strip()
                for p in fuser_result.stdout.strip().split()
                if p.strip().isdigit()
            ]
            if pids:
                logger.info(
                    f"Found {len(pids)} process(es) using port {self.container_port} (fuser): {pids}"
                )
                killed = self._kill_pids(pids)
                self._await_port_released()
                return killed

        # Method 3: Parse /proc/net/tcp (works without any tools)
        # Convert port to hex (network byte order)
        port_hex = f"{self.container_port:04X}"

        # Get all listening sockets on this port
        tcp_result = self.execute(
            f"grep ':{port_hex} ' /proc/net/tcp | grep ' 0A ' | awk '{{print $10}}' | sort -u"
        )

        if tcp_result.returncode == 0 and tcp_result.stdout.strip():
            # Found inodes, now find PIDs
            inodes = [
                i.strip()
                for i in tcp_result.stdout.strip().split("\n")
                if i.strip()
            ]
            pids = []

            for inode in inodes:
                # Find which process owns this inode
                pid_result = self.execute(
                    f"find /proc/*/fd -lname 'socket:\\[{inode}\\]' 2>/dev/null | "
                    f"head -1 | cut -d/ -f3"
                )
                if pid_result.returncode == 0 and pid_result.stdout.strip():
                    pid = pid_result.stdout.strip()
                    if pid.isdigit():
                        pids.append(pid)

            if pids:
                logger.info(
                    f"Found {len(pids)} process(es) using port {self.container_port} (/proc): {pids}"
                )
                killed = self._kill_pids(pids)
                self._await_port_released()
                return killed

        logger.info(
            f"No processes found inside container using port {self.container_port}"
        )
        return False

    def _kill_pids(self, pids: List[str]) -> bool:
        """Kill a list of PIDs inside the container.

        Args:
            pids: List of process IDs to kill

        Returns:
            bool: True if at least one process was killed successfully
        """
        killed_count = 0
        for pid in pids:
            if not pid or not pid.strip():
                continue

            pid = pid.strip()
            try:
                logger.info(f"Killing process {pid} inside container")
                kill_result = self.execute(f"kill -9 {pid}")
                if kill_result.returncode == 0:
                    killed_count += 1
                    logger.info(f"Successfully killed process {pid}")
                else:
                    logger.warning(
                        f"Failed to kill process {pid}: {kill_result.stderr}"
                    )
            except Exception as e:
                logger.warning(f"Error killing process {pid}: {e}")

        return killed_count > 0

    def _await_port_released(self, timeout: float = 10.0) -> None:
        """Block until the container port has no LISTEN socket, or raise RuntimeError.

        The kernel frees the socket some time after `kill -9`. Until then the old server
        would answer the next turn's tests.
        """
        port_hex = f"{self.container_port:04X}"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            check = self.execute(
                f"grep ':{port_hex} ' /proc/net/tcp 2>/dev/null | grep -c ' 0A '"
            )
            count = check.stdout.strip() if check.returncode == 0 else ""
            if count in ("", "0"):
                return
            time.sleep(0.5)
        raise RuntimeError(
            f"Container port {self.container_port} still has a LISTEN socket "
            f"{timeout}s after kill; refusing to start a new server over a stale one."
        )
