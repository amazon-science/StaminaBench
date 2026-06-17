# Tests

This directory contains test suites for the agent benchmarking framework.

## Running Tests

### Run all tests
```bash
python -m pytest tests/ -v
```

### Run specific test file
```bash
python -m pytest tests/test_docker_environment.py -v
```

### Run specific test class
```bash
python -m pytest tests/test_docker_environment.py::TestDockerEnvironmentLifecycle -v
```

### Run specific test
```bash
python -m pytest tests/test_docker_environment.py::TestDockerEnvironmentLifecycle::test_container_starts_successfully -v
```

### Skip slow tests
```bash
python -m pytest tests/ -v -m "not slow"
```

### Run only slow tests
```bash
python -m pytest tests/ -v -m "slow"
```

## Test Suites

### test_docker_environment.py
Tests for the `DockerEnvironment` class that provides containerized execution environments.

**Test Classes:**
- `TestDockerEnvironmentLifecycle` - Container startup, naming, and cleanup
- `TestDockerEnvironmentExecution` - Command execution inside containers
- `TestDockerEnvironmentFileOperations` - File read/write operations
- `TestDockerEnvironmentMountedWorkspace` - Host-container file synchronization
- `TestDockerEnvironmentErrorHandling` - Error handling and edge cases
- `TestDockerEnvironmentEnvironmentVariables` - Environment variable passing
- `TestDockerEnvironmentPerformance` - Performance and stress tests (marked as `slow`)

**Requirements:**
- Docker must be installed and running
- `agent-benchmarking:logged-in` image must be available (build with `agents/docker/build.sh` and commit logged-in Q session)

**Note:** Each test that starts a container takes ~30 seconds due to Docker operations. The full test suite may take several minutes to complete.

## Test Fixtures

- `temp_workspace` - Creates a temporary directory with proper permissions for testing
- `docker_env` - Creates a `DockerEnvironment` instance and handles cleanup

## Debugging Tests

### Run with verbose output
```bash
python -m pytest tests/ -vv
```

### Show print statements
```bash
python -m pytest tests/ -v -s
```

### Stop on first failure
```bash
python -m pytest tests/ -v -x
```

### Run last failed tests only
```bash
python -m pytest tests/ -v --lf
```
