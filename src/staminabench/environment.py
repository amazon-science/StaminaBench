from abc import ABC, abstractmethod
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, NamedTuple


class CommandOutput(NamedTuple):
    stdout: str
    stderr: str
    returncode: int
    error: Optional[str]

    def __str__(self):
        pass


class Environment(ABC):
    """Abstract base class for execution environments."""

    @abstractmethod
    def execute(self, command: str, timeout: Optional[int] = None) -> str:
        """Execute a command and return output."""
        pass

    @abstractmethod
    def read_file(self, path: str) -> str:
        """Read file contents."""
        pass

    @abstractmethod
    def write_file(self, path: str, content: str) -> None:
        """Write content to file."""
        pass


class LocalEnvironment(Environment):
    """Local shell environment in temporary directory."""

    def __init__(self):
        self.temp_dir = tempfile.mkdtemp()
        self.cwd = self.temp_dir

    def execute(self, command: str, timeout: Optional[int] = None) -> CommandOutput:
        """Execute shell command in temp directory."""
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=self.cwd,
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
            return CommandOutput(error="Command timed out")
        except Exception as e:
            return CommandOutput(erorr=str(e))

    def read_file(self, path: str) -> str:
        """Read file from temp directory."""
        full_path = Path(self.cwd) / path
        try:
            return full_path.read_text()
        except Exception as e:
            return f"Error reading file: {str(e)}"

    def write_file(self, path: str, content: str) -> None:
        """Write file to temp directory."""
        full_path = Path(self.cwd) / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content)
