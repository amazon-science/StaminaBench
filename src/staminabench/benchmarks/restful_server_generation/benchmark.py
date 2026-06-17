import os
import shutil
import subprocess
import time
import socket
from pathlib import Path
from typing import Tuple, Optional, Callable, override
from dataclasses import dataclass

from staminabench.benchmark import Benchmark
from staminabench.trajectory_info import TrajectoryInfo
from staminabench.data_structures import EvalSummary, AgentOutput, Result
from staminabench.agent import Agent
from staminabench.user import SimulatedUser
from staminabench.configs import ConfigBase

import logging

logger = logging.getLogger(__name__)


def find_free_port() -> int:
    """Find a free port on the system"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        s.listen(1)
        port = s.getsockname()[1]
    return port


@dataclass
class RESTfulServerGenerationBenchmarkConfig(ConfigBase):
    n_scenarios: int = 10
    num_entities: int = 3
    num_operations: int = 5
    num_links: int = 2
    use_docker: bool = False


class RESTfulServerGenerationBenchmark(Benchmark):
    def __init__(
        self,
        config: RESTfulServerGenerationBenchmarkConfig,
        env_starter_fn: Callable,
        output_dir: Optional[str] = None,
    ):
        self.config = config
        self.env_starter_fn = env_starter_fn
        self.output_dir = output_dir


    def run(
        self, agent: Agent, scenario_id: int, output_dir: Optional[str] = None
    ) -> AgentOutput:
        """Run single task inference."""
        # Import generation functions
        from staminabench.benchmarks.restful_server_generation.generate_schema import generate_schema
        from staminabench.benchmarks.restful_server_generation.describe_schema import describe_schema
        from staminabench.benchmarks.restful_server_generation.generate_test_suite import generate_test_suite
        from staminabench.benchmarks.restful_server_generation.generate_code import generate_code

        # Create scenario directory if output_dir is provided
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            scenario_dir = output_dir
        else:
            import tempfile
            scenario_dir = tempfile.mkdtemp(prefix=f"scenario_{scenario_id}_")

        # Step 1: Generate schema
        schema_path = os.path.join(scenario_dir, "schema.yaml")
        ir = generate_schema(
            num_entities=self.config.num_entities,
            num_operations=self.config.num_operations,
            num_links=self.config.num_links,
            output=schema_path,
        )
        logger.info(f"Generated schema with {len(ir.entities)} entities and {len(ir.analytics)} analytics endpoints")

        # Step 2: Generate textual description
        specification_text = describe_schema(schema=ir)

        # Step 3: Generate standalone test suite
        test_suite_dir = os.path.join(scenario_dir, "test_suite")
        generate_test_suite(
            schema=ir,
            output=test_suite_dir,
            schema_name=f"scenario_{scenario_id}",
        )
        logger.info(f"Generated test suite in {test_suite_dir}")

        # Step 4: Generate ground truth reference implementation
        ground_truth_dir = os.path.join(scenario_dir, "ground_truth")
        generate_code(
            schema=ir,
            output=ground_truth_dir,
            verbose=False,
        )
        logger.info(f"Generated ground truth implementation in {ground_truth_dir}")

        # Step 5: Setup agent working directory
        agent_working_dir = os.path.join(scenario_dir, "agent_working_dir")
        os.makedirs(agent_working_dir, exist_ok=True)

        # Copy specification to working directory
        spec_path = os.path.join(agent_working_dir, "specification.md")
        with open(spec_path, "w") as f:
            f.write(specification_text)

        # Copy README template
        templates_dir = Path(__file__).parent / "templates"
        readme_template = templates_dir / "README_template.md"
        if readme_template.exists():
            shutil.copy(readme_template, os.path.join(agent_working_dir, "README.md"))

        # Step 6: Load agent prompt
        prompt_template = templates_dir / "agent_prompt.txt"
        if prompt_template.exists():
            with open(prompt_template, "r") as f:
                agent_prompt = f.read()
        else:
            # Fallback prompt
            agent_prompt = """You are tasked with implementing a REST API server based on the specification in `specification.md`.

Requirements:
1. Implement a REST API server that matches the specification
2. All entities must support CRUD operations
3. All operations/analytics endpoints must work correctly
4. Create a script called `run_server.sh` that starts the server
5. The script must accept a port number as the first argument
6. You can use ANY programming language and ANY web framework

The server must start with: bash run_server.sh 8000
"""

        # Step 7: Create environment and user
        env = self.env_starter_fn(working_dir=agent_working_dir)
        user = SimulatedUser([])

        # Step 8: Run agent
        logger.info(f"Starting agent for scenario {scenario_id}")
        trajectory_info = agent.run(
            env, user, agent_prompt, working_dir=agent_working_dir, output_dir=output_dir
        )

        # Step 9: Get final response
        final_message = user.received_messages[-1] if user.received_messages else ""

        # Step 10: Save final code snapshot
        final_code_dir = os.path.join(scenario_dir, "agent_final_code")
        if os.path.exists(agent_working_dir):
            shutil.copytree(agent_working_dir, final_code_dir, dirs_exist_ok=True)

        return AgentOutput(
            final_message=final_message,
            trajectory=trajectory_info,
            env_state={
                "agent_working_dir": agent_working_dir,
                "test_suite_dir": test_suite_dir,
                "ground_truth_dir": ground_truth_dir,
                "scenario_dir": scenario_dir,
            },
        )

    def validate_output(self, output: AgentOutput) -> Result:
        """Validate agent output against ground truth."""
        agent_working_dir = output.env_state.get("agent_working_dir")
        test_suite_dir = output.env_state.get("test_suite_dir")
        scenario_dir = output.env_state.get("scenario_dir")

        if not agent_working_dir or not os.path.exists(agent_working_dir):
            logger.error("Agent working directory not found")
            return Result(
                success=False,
                score=0.0,
                details={"error": "Agent working directory not found"},
            )

        if not test_suite_dir or not os.path.exists(test_suite_dir):
            logger.error("Test suite directory not found")
            return Result(
                success=False,
                score=0.0,
                details={"error": "Test suite directory not found"},
            )

        server_process = None
        server_logs_path = os.path.join(scenario_dir, "server_logs.txt") if scenario_dir else None
        test_output_path = os.path.join(scenario_dir, "test_results.txt") if scenario_dir else None

        # Find a free port
        port = find_free_port()
        logger.info(f"Using port {port} for server")

        try:
            # Step 1: Check if run_server.sh exists
            run_server_script = os.path.join(agent_working_dir, "run_server.sh")
            if not os.path.exists(run_server_script):
                logger.error("run_server.sh not found")
                return Result(
                    success=False,
                    score=0.0,
                    details={"error": "run_server.sh script not found in agent working directory"},
                )

            # Make sure the script is executable (may fail if file owned by different user)
            try:
                os.chmod(run_server_script, 0o755)
            except (OSError, PermissionError) as e:
                logger.warning(f"Could not chmod run_server.sh: {e}. Trying to run anyway...")

            # Step 2: Start the server with dynamic port
            logger.info(f"Starting server on port {port}...")
            server_logs_file = open(server_logs_path, "w") if server_logs_path else subprocess.PIPE
            server_process = subprocess.Popen(
                ["bash", "run_server.sh", str(port)],
                cwd=agent_working_dir,
                stdout=server_logs_file if server_logs_path else subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )

            # Step 3: Wait for server to be ready (simple sleep for now)
            logger.info("Waiting for server to start...")
            time.sleep(5)

            # Check if server is still running
            if server_process.poll() is not None:
                logger.error("Server failed to start")
                if server_logs_path and os.path.exists(server_logs_path):
                    with open(server_logs_path, "r") as f:
                        server_logs = f.read()
                else:
                    server_logs = "No logs available"

                return Result(
                    success=False,
                    score=0.0,
                    details={
                        "error": "Server failed to start",
                        "server_logs": server_logs,
                    },
                )

            # Step 4: Install test dependencies
            logger.info("Installing test dependencies...")
            test_requirements = os.path.join(test_suite_dir, "requirements.txt")
            if os.path.exists(test_requirements):
                subprocess.run(
                    ["pip", "install", "-q", "-r", "requirements.txt"],
                    cwd=test_suite_dir,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )

            # Step 5: Run test suite with dynamic port
            logger.info(f"Running test suite against localhost:{port}...")
            test_result = subprocess.run(
                ["python", "run_all_tests.py", "--address", f"localhost:{port}"],
                cwd=test_suite_dir,
                capture_output=True,
                text=True,
                timeout=120,
            )

            # Save test output
            if test_output_path:
                with open(test_output_path, "w") as f:
                    f.write("=== STDOUT ===\n")
                    f.write(test_result.stdout)
                    f.write("\n=== STDERR ===\n")
                    f.write(test_result.stderr)

            # Step 6: Parse test results
            test_output = test_result.stdout + "\n" + test_result.stderr

            # Look for "RESULTS: X/Y tests passed" pattern
            import re
            match = re.search(r'RESULTS: (\d+)/(\d+) tests passed', test_output)

            if not match:
                logger.warning("Could not parse test results, looking for alternative patterns")
                # Try to count passed/failed from pytest output
                if "passed" in test_output.lower():
                    # Try pytest format: "X passed"
                    pytest_match = re.search(r'(\d+) passed', test_output)
                    if pytest_match:
                        passed = int(pytest_match.group(1))
                        # Try to find total
                        total_match = re.search(r'(\d+) failed.*?(\d+) passed', test_output)
                        if total_match:
                            failed = int(total_match.group(1))
                            total = passed + failed
                        else:
                            total = passed
                    else:
                        logger.error("Could not parse test results")
                        return Result(
                            success=False,
                            score=0.0,
                            details={
                                "error": "Could not parse test results",
                                "test_output": test_output[:1000],
                            },
                        )
                else:
                    logger.error("Could not parse test results")
                    return Result(
                        success=False,
                        score=0.0,
                        details={
                            "error": "Could not parse test results",
                            "test_output": test_output[:1000],
                        },
                    )
            else:
                passed = int(match.group(1))
                total = int(match.group(2))

            # Calculate score
            score = passed / total if total > 0 else 0.0
            success = (passed == total)

            logger.info(f"Tests: {passed}/{total} passed, score: {score}")

            return Result(
                success=success,
                score=score,
                details={
                    "tests_passed": passed,
                    "tests_total": total,
                    "test_output": test_output[:2000],  # Truncate for storage
                },
            )

        except subprocess.TimeoutExpired as e:
            logger.error("Test execution timed out")
            return Result(
                success=False,
                score=0.0,
                details={
                    "error": "Test execution timed out",
                    "timeout": str(e),
                },
            )

        except Exception as e:
            logger.error(f"Validation failed with exception: {str(e)}")
            return Result(
                success=False,
                score=0.0,
                details={
                    "error": f"Validation failed: {str(e)}",
                    "exception_type": type(e).__name__,
                },
            )

        finally:
            # Step 7: Cleanup - terminate server
            if server_process and server_process.poll() is None:
                logger.info("Terminating server...")
                try:
                    server_process.terminate()
                    server_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    logger.warning("Server didn't terminate gracefully, killing...")
                    server_process.kill()
                    server_process.wait()
                except Exception as e:
                    logger.error(f"Error cleaning up server: {str(e)}")

            # Close server logs file if it was opened
            if server_logs_file and server_logs_file != subprocess.PIPE:
                try:
                    server_logs_file.close()
                except:
                    pass

    @override
    def run_single_task(
            self, agent: Agent, scenario_id: int, output_path: str
    ) -> Tuple[AgentOutput, Result]:
        """Run single task and validate."""
        output = self.run(agent, scenario_id, output_dir=output_path)
        result = self.validate_output(output)
        output.trajectory.update_summary(
            success=result.success,
            score=result.score,
            details=result.details,
            scenario_id=scenario_id,
        )
        # Mark that validation completed successfully
        output.trajectory.scenario_eval_completed = True
        output.trajectory.save_to_json()
        return output, result
