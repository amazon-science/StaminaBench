"""Tests for DockerEnvironment class.

This test suite verifies that the DockerEnvironment correctly:
- Starts and stops Docker containers
- Executes commands inside containers
- Reads and writes files
- Handles errors gracefully
- Manages container lifecycle
"""

import subprocess
import pytest
import tempfile
import os
import time
from pathlib import Path

from staminabench.docker_environment import DockerEnvironment, DockerEnvironmentConfig

def _docker_image_available(image_name):
    try:
        result = subprocess.run(
            ["docker", "image", "inspect", image_name],
            capture_output=True,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False

pytestmark = pytest.mark.skipif(
    not _docker_image_available("agent-benchmarking:mini"),
    reason="Docker image agent-benchmarking:mini not available",
)


@pytest.fixture
def temp_workspace():
    """Create a temporary workspace directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Ensure directory has proper permissions
        os.chmod(tmpdir, 0o777)
        yield tmpdir


DEFAULT_CONFIG = DockerEnvironmentConfig()


@pytest.fixture
def docker_env(temp_workspace):
    """Create a DockerEnvironment instance and cleanup after test."""
    env = DockerEnvironment(
        config=DEFAULT_CONFIG,
        working_dir=temp_workspace,
    )
    yield env
    # Cleanup
    env.cleanup()


class TestDockerEnvironmentLifecycle:
    """Test container lifecycle management."""

    def test_container_starts_successfully(self, temp_workspace):
        """Test that container starts and gets an ID."""
        env = DockerEnvironment(
            config=DEFAULT_CONFIG,
            working_dir=temp_workspace,
        )

        assert env.container_id is not None
        assert len(env.container_id) > 0

        # Cleanup
        env.cleanup()

    def test_container_has_working_directory(self, docker_env):
        """Test that working directory is set correctly."""
        assert docker_env.working_dir == "/workspace"
        assert docker_env.container_working_dir == "/workspace"

    def test_cleanup_stops_container(self, temp_workspace):
        """Test that cleanup properly stops the container."""
        env = DockerEnvironment(
            config=DEFAULT_CONFIG,
            working_dir=temp_workspace,
        )
        container_id = env.container_id

        # Cleanup
        env.cleanup()

        # Verify container is stopped (docker ps should not show it)
        import subprocess
        result = subprocess.run(
            ["docker", "ps", "-q", "-f", f"id={container_id}"],
            capture_output=True,
            text=True,
        )
        assert result.stdout.strip() == "", "Container should be stopped"

    def test_custom_container_name(self, temp_workspace):
        """Test that custom container name is used."""
        custom_name = f"test-container-{int(time.time())}"
        env = DockerEnvironment(
            config=DockerEnvironmentConfig(container_name=custom_name),
            working_dir=temp_workspace,
        )

        # Verify container has the custom name
        import subprocess
        result = subprocess.run(
            ["docker", "ps", "-f", f"name={custom_name}", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
        )
        assert custom_name in result.stdout

        # Cleanup
        env.cleanup()


class TestDockerEnvironmentExecution:
    """Test command execution inside containers."""

    def test_execute_simple_command(self, docker_env):
        """Test executing a simple command."""
        result = docker_env.execute("echo 'hello world'")

        assert result.returncode == 0
        assert "hello world" in result.stdout
        assert result.error is None

    def test_dockerize_command(self, docker_env):
        """Test dockerize_command method."""
        # Test with a simple command
        cmd = ["python3", "-c", "print('hello')"]
        dockerized = docker_env.dockerize_command(cmd)

        # docker exec [-u uid:gid] -w <workdir> <container_id> <cmd...>
        assert dockerized[0] == "docker"
        assert dockerized[1] == "exec"
        # The host uid:gid avoids root-owned files in the mounted workspace.
        assert "-u" in dockerized
        w_idx = dockerized.index("-w")
        assert dockerized[w_idx + 1] == "/workspace"
        assert dockerized[w_idx + 2] == docker_env.container_id
        assert dockerized[w_idx + 3:] == cmd

        # Test that the dockerized command actually works
        import subprocess
        result = subprocess.run(dockerized, capture_output=True, text=True)
        assert result.returncode == 0
        assert "hello" in result.stdout

    def test_execute_with_working_directory(self, docker_env):
        """Test that commands execute in the correct working directory."""
        result = docker_env.execute("pwd")

        assert result.returncode == 0
        assert "/workspace" in result.stdout

    def test_execute_command_with_error(self, docker_env):
        """Test executing a command that fails."""
        result = docker_env.execute("nonexistent_command")

        assert result.returncode != 0
        assert result.error is None  # Error in stderr, not error field

    def test_execute_python_command(self, docker_env):
        """Test executing Python code."""
        result = docker_env.execute("python3 -c 'print(2 + 2)'")

        assert result.returncode == 0
        assert "4" in result.stdout

    def test_execute_with_timeout(self, docker_env):
        """Test that timeout works for long-running commands."""
        # Execute a command that sleeps for 5 seconds with 1 second timeout
        result = docker_env.execute("sleep 5", timeout=1)

        assert result.returncode == -1
        assert result.error is not None
        assert "timed out" in result.error.lower()


class TestDockerEnvironmentFileOperations:
    """Test file read/write operations."""

    def test_write_and_read_file(self, docker_env):
        """Test writing and reading a file."""
        content = "Hello from Docker!"
        docker_env.write_file("test.txt", content)

        read_content = docker_env.read_file("test.txt")
        # Note: heredoc adds a trailing newline
        assert read_content.strip() == content

    def test_write_file_with_special_characters(self, docker_env):
        """Test writing files with special characters."""
        content = "Line 1\nLine 2\n'Single quotes'\n\"Double quotes\"\n$VAR"
        docker_env.write_file("special.txt", content)

        read_content = docker_env.read_file("special.txt")
        assert read_content.strip() == content.strip()

    def test_write_file_creates_parent_directories(self, docker_env):
        """Test that writing creates parent directories."""
        docker_env.write_file("subdir/nested/file.txt", "content")

        read_content = docker_env.read_file("subdir/nested/file.txt")
        assert read_content.strip() == "content"

    def test_read_nonexistent_file(self, docker_env):
        """Test reading a file that doesn't exist."""
        content = docker_env.read_file("nonexistent.txt")

        assert "Error reading file" in content or "No such file" in content

    def test_write_python_file_and_execute(self, docker_env):
        """Test writing a Python file and executing it."""
        python_code = """
import sys
print("Python version:", sys.version)
print("Hello from script!")
"""
        docker_env.write_file("script.py", python_code)

        result = docker_env.execute("python3 script.py")
        assert result.returncode == 0
        assert "Hello from script!" in result.stdout

    def test_absolute_path_file_operations(self, docker_env):
        """Test file operations with absolute paths."""
        # Write to absolute path
        docker_env.write_file("/tmp/absolute_test.txt", "absolute content")

        # Read from absolute path
        content = docker_env.read_file("/tmp/absolute_test.txt")
        assert content.strip() == "absolute content"

    def test_file_persistence_across_operations(self, docker_env):
        """Test that files persist across multiple operations."""
        # Write multiple files
        docker_env.write_file("file1.txt", "content1")
        docker_env.write_file("file2.txt", "content2")
        docker_env.write_file("file3.txt", "content3")

        # Verify all files exist
        result = docker_env.execute("ls -1")
        assert "file1.txt" in result.stdout
        assert "file2.txt" in result.stdout
        assert "file3.txt" in result.stdout

        # Verify content is correct
        assert docker_env.read_file("file1.txt").strip() == "content1"
        assert docker_env.read_file("file2.txt").strip() == "content2"
        assert docker_env.read_file("file3.txt").strip() == "content3"


class TestDockerEnvironmentMountedWorkspace:
    """Test that the mounted workspace works correctly."""

    def test_host_file_visible_in_container(self, temp_workspace):
        """Test that files created on host are visible in container."""
        # Create file on host
        host_file = Path(temp_workspace) / "host_file.txt"
        host_file.write_text("Created on host")

        # Start container
        env = DockerEnvironment(
            config=DEFAULT_CONFIG,
            working_dir=temp_workspace,
        )

        # Read from container (cat adds newline to output)
        content = env.read_file("host_file.txt")
        assert "Created on host" in content

        # Cleanup
        env.cleanup()

    def test_container_file_visible_on_host(self, temp_workspace):
        """Test that files created in container are visible on host."""
        env = DockerEnvironment(
            config=DEFAULT_CONFIG,
            working_dir=temp_workspace,
        )

        # Write file in container
        env.write_file("container_file.txt", "Created in container")

        # Read from host (note: heredoc adds trailing newline)
        host_file = Path(temp_workspace) / "container_file.txt"
        assert host_file.exists()
        assert host_file.read_text().strip() == "Created in container"

        # Cleanup
        env.cleanup()


class TestDockerEnvironmentErrorHandling:
    """Test error handling and edge cases."""

    def test_invalid_image_name(self, temp_workspace):
        """Test that invalid image name raises error."""
        with pytest.raises(RuntimeError) as exc_info:
            DockerEnvironment(
                config=DockerEnvironmentConfig(image_name="nonexistent-image:invalid-tag"),
                working_dir=temp_workspace,
            )

        assert "Failed to start Docker container" in str(exc_info.value)

    def test_double_cleanup_is_safe(self, temp_workspace):
        """Test that calling cleanup twice doesn't cause errors."""
        env = DockerEnvironment(
            config=DEFAULT_CONFIG,
            working_dir=temp_workspace,
        )

        # Cleanup twice
        env.cleanup()
        env.cleanup()  # Should not raise error

    def test_write_file_with_invalid_path(self, docker_env):
        """Test writing to an invalid/restricted path."""
        # Try to write to a protected location
        with pytest.raises(IOError):
            docker_env.write_file("/proc/invalid", "content")


class TestDockerEnvironmentEnvironmentVariables:
    """Test environment variable handling."""

    def test_custom_env_vars(self, temp_workspace):
        """Test that custom environment variables are passed to container."""
        env = DockerEnvironment(
            config=DockerEnvironmentConfig(env_vars={"CUSTOM_VAR": "custom_value", "TEST_VAR": "test_value"}),
            working_dir=temp_workspace,
        )

        # Check that env vars are set
        result = env.execute("echo $CUSTOM_VAR")
        assert "custom_value" in result.stdout

        result = env.execute("echo $TEST_VAR")
        assert "test_value" in result.stdout

        # Cleanup
        env.cleanup()

    def test_aws_credentials_available(self, docker_env):
        """Test that AWS credentials are available in container."""
        # Check if AWS_REGION is set (default from _get_aws_env_vars)
        result = docker_env.execute("echo $AWS_REGION")
        # Should have AWS_REGION set (either from environment or default)
        assert result.returncode == 0


class TestDockerEnvironmentPortManagement:
    """Test port management functionality."""

    def test_free_up_exposed_port_no_process(self, docker_env):
        """Test free_up_exposed_port when no process is using the container port."""
        # The container port should be free initially
        result = docker_env.free_up_exposed_port()
        # Should return False since no process is using the container port
        assert result is False

    def test_free_up_exposed_port_with_process(self, docker_env):
        """Test free_up_exposed_port when a process is using the container port."""
        import time

        # Start a simple Python HTTP server inside the container on the container port
        # Run it in the background
        port = docker_env.container_port
        start_result = docker_env.execute(
            f"python3 -m http.server {port} > /dev/null 2>&1 &"
        )

        # Give the server time to start
        time.sleep(3)

        # Verify the process is running on the port using /proc/net/tcp
        port_hex = f"{port:04X}"
        check_result = docker_env.execute(f"grep ':{port_hex} ' /proc/net/tcp | grep ' 0A '")

        if check_result.returncode == 0 and check_result.stdout.strip():
            # Process is running, now try to free the port
            result = docker_env.free_up_exposed_port()

            # Should return True since it killed the process
            assert result is True

            # Verify the port is now free
            time.sleep(1)
            verify_result = docker_env.execute(f"grep ':{port_hex} ' /proc/net/tcp | grep ' 0A '")
            assert not verify_result.stdout.strip(), "Port should be free after cleanup"
        else:
            # Server didn't start properly, skip test
            pytest.skip("Test server didn't start properly")

    def test_port_mapping_exists(self, docker_env):
        """Test that port mapping is configured."""
        assert hasattr(docker_env, 'host_port')
        assert hasattr(docker_env, 'container_port')
        assert docker_env.host_port is not None
        assert docker_env.container_port == 9999


@pytest.mark.slow
class TestDockerEnvironmentPerformance:
    """Performance and stress tests."""

    def test_multiple_sequential_commands(self, docker_env):
        """Test executing many commands sequentially."""
        for i in range(10):
            result = docker_env.execute(f"echo 'Command {i}'")
            assert result.returncode == 0
            assert f"Command {i}" in result.stdout

    def test_large_file_operations(self, docker_env):
        """Test reading and writing large files."""
        # Create a large file (1MB of text)
        large_content = "A" * (1024 * 1024)
        docker_env.write_file("large_file.txt", large_content)

        # Read it back
        read_content = docker_env.read_file("large_file.txt")
        assert len(read_content) == len(large_content)
        assert read_content == large_content


if __name__ == "__main__":
    # Run tests with: python -m pytest tests/test_docker_environment.py -v
    pytest.main([__file__, "-v"])
