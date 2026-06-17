"""Extensible error checking system for benchmark scenario analysis.

Each ErrorChecker examines a scenario directory for a specific class of errors.
Checkers are composed via check_all_errors() which runs all applicable checkers
and returns a unified ScenarioErrors result.
"""

import json
import re
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from functools import lru_cache
from pathlib import Path


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclass
class ErrorCheckResult:
    """Single finding from an error checker."""
    error_type: str
    detected: bool
    count: int = 0
    fatal: bool = False
    details: dict = field(default_factory=dict)


@dataclass
class ScenarioErrors:
    """All error findings for a single scenario."""
    results: list[ErrorCheckResult] = field(default_factory=list)

    def has_error(self, error_type: str) -> bool:
        return any(r.error_type == error_type and r.detected for r in self.results)

    def get(self, error_type: str) -> ErrorCheckResult | None:
        for r in self.results:
            if r.error_type == error_type and r.detected:
                return r
        return None

    def has_fatal_error(self, error_type: str) -> bool:
        return any(r.error_type == error_type and r.detected and r.fatal for r in self.results)

    def fatal_errors(self) -> list[ErrorCheckResult]:
        return [r for r in self.results if r.detected and r.fatal]

    def to_dict(self) -> list[dict]:
        return [asdict(r) for r in self.results if r.detected]


# ---------------------------------------------------------------------------
# Abstract base
# ---------------------------------------------------------------------------

class ErrorChecker(ABC):
    @abstractmethod
    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        ...

    def applies_to(self, scenario_dir: Path) -> bool:
        return True


# ---------------------------------------------------------------------------
# Agent type detection (shared utility)
# ---------------------------------------------------------------------------

CONFIG_AGENT_MAP = {
    "OPENCODE": "opencode",
    "MINI_SWE": "miniswe",
    "OPENHANDS": "openhands",
    "VIBE": "vibe",
    "QWEN_CODE": "qwen_code",
    "KIMI_CLI": "kimi_cli",
}


def _detect_from_config(scenario_path: Path) -> str | None:
    """Try to read agent type from config.yaml in the parent (results) directory."""
    config_path = scenario_path.parent / "config.yaml"
    if not config_path.exists():
        return None
    import yaml
    with open(config_path) as f:
        config = yaml.safe_load(f)
    if not isinstance(config, dict):
        return None
    agent_key = config.get("agent")
    if not isinstance(agent_key, str):
        return None
    return CONFIG_AGENT_MAP.get(agent_key.upper())


DIR_NAME_AGENT_MAP = {
    "opencode": "opencode",
    "openhands": "openhands",
    "vibe": "vibe",
    "miniswe": "miniswe",
    "qwencode": "qwen_code",
    "kimicli": "kimi_cli",
}


def _detect_from_dir_name(scenario_path: Path) -> str | None:
    """Detect agent type from the parent directory name."""
    dir_name = scenario_path.parent.name.lower()
    for pattern, agent_type in DIR_NAME_AGENT_MAP.items():
        if pattern in dir_name:
            return agent_type
    return None


def _detect_from_logs(scenario_path: Path) -> str | None:
    """Fall back to detecting agent type from log file format."""
    log_dir = scenario_path / "agent_logs"
    if not log_dir.is_dir():
        return None

    step_files = sorted(log_dir.glob("step_*.txt"))
    if not step_files:
        return None

    first_chunk = step_files[0].read_text(errors="replace")[:3000]

    # OpenCode: JSON lines with "type" + "sessionID"
    if '"sessionID"' in first_chunk:
        for line in first_chunk.split("\n"):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                if "type" in data and "sessionID" in data:
                    return "opencode"
            except json.JSONDecodeError:
                continue

    if " vibe " in first_chunk or " vibe\n" in first_chunk:
        return "vibe"
    if "mini-swe-agent" in first_chunk or "minisweagent" in first_chunk:
        return "miniswe"
    if '"kind": "TerminalAction"' in first_chunk or '"kind": "AgentErrorEvent"' in first_chunk:
        return "openhands"

    return None


_config_warned_dirs: set[str] = set()


@lru_cache(maxsize=256)
def detect_agent_type(scenario_dir: str) -> str:
    """Detect agent type from config.yaml, dir name, or log format.

    Returns agent type string or 'unknown'. Prints warnings to stderr.
    """
    scenario_path = Path(scenario_dir)

    result = _detect_from_config(scenario_path)
    if result:
        return result

    parent_name = scenario_path.parent.name
    if parent_name not in _config_warned_dirs:
        _config_warned_dirs.add(parent_name)
        print(f"Warning: no config.yaml found for {parent_name}, using heuristics", file=sys.stderr)

    result = _detect_from_dir_name(scenario_path)
    if result:
        return result

    result = _detect_from_logs(scenario_path)
    if result:
        return result

    print(
        f"Error: could not classify agent type for {scenario_path.parent.name}. "
        f"Add a config.yaml or use a recognized directory name.",
        file=sys.stderr,
    )
    sys.exit(1)


# ---------------------------------------------------------------------------
# Shared regex patterns
# ---------------------------------------------------------------------------

TOKEN_COUNT_RE = re.compile(
    r"(?:prompt contains at least|You passed)\s+([\d,]+)\s+(?:input )?tokens"
)
CONTEXT_LIMIT_RE = re.compile(
    r"(?:maximum context length is|context length is only)\s+([\d,]+)\s+tokens"
)
CONTEXT_LIMIT_MSG_RE = re.compile(
    r"context length is only \d+ tokens|"
    r"You passed \d+ input tokens and requested \d+ output tokens"
)
LITELLM_ERROR_RE = re.compile(
    r"(?:litellm\.(\w+Error)|raised (\w+Error): litellm)"
)
CREDENTIAL_EXPIRED_NEEDLE = "security token included in the request is expired"
SERVER_FAIL_RE = re.compile(r"Server failed to start")
RETRIES_EXHAUSTED_RE = re.compile(r"All (\d+) retries failed")
OPENHANDS_STUCK_RE = re.compile(r"Stuck pattern detected")
HARNESS_ERROR_RE = re.compile(r"cli_agent - ERROR - Error: (.+)")
UNPARSEABLE_TURN_RE = re.compile(
    r"rest_benchmark - WARNING - Turn (\d+): Could not parse test results"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_scenario_log(scenario_dir: Path) -> Path | None:
    """Find the scenario .log file (e.g., scenario_0.log)."""
    for f in scenario_dir.iterdir():
        if f.suffix == ".log" and f.is_file():
            return f
    return None


def _read_trajectory_json(scenario_dir: Path) -> dict | None:
    traj_path = scenario_dir / "trajectory.json"
    if not traj_path.exists():
        return None
    with open(traj_path) as f:
        return json.load(f)


def _get_step_files(scenario_dir: Path) -> list[tuple[int, Path]]:
    """Return sorted list of (step_num, path) from agent_logs/."""
    log_dir = scenario_dir / "agent_logs"
    if not log_dir.is_dir():
        return []
    step_re = re.compile(r"^step_(\d+)\.txt$")
    result = []
    for f in log_dir.iterdir():
        m = step_re.match(f.name)
        if m:
            result.append((int(m.group(1)), f))
    result.sort(key=lambda x: x[0])
    return result


# ---------------------------------------------------------------------------
# Concrete checkers
# ---------------------------------------------------------------------------

class OpenCodeContextOverflowChecker(ErrorChecker):
    """Detect ContextOverflowError in OpenCode JSON-line step files."""

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "opencode"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        overflow_events = []
        last_overflow_step = None

        for step_num, step_path in step_files:
            content = step_path.read_text(errors="replace")
            if "ContextOverflowError" not in content and CONTEXT_LIMIT_MSG_RE.search(content) is None:
                continue

            for line in content.split("\n"):
                if '"type":"error"' not in line and '"type": "error"' not in line:
                    continue
                try:
                    data = json.loads(line.strip())
                except json.JSONDecodeError:
                    continue
                if data.get("type") != "error":
                    continue

                error = data.get("error", {})
                name = error.get("name", "")
                msg = error.get("data", {}).get("message", "")

                is_overflow = (
                    name == "ContextOverflowError"
                    or CONTEXT_LIMIT_MSG_RE.search(msg) is not None
                )
                if not is_overflow:
                    continue

                token_match = TOKEN_COUNT_RE.search(msg)
                limit_match = CONTEXT_LIMIT_RE.search(msg)
                overflow_events.append({
                    "step": step_num,
                    "input_tokens": int(token_match.group(1).replace(",", "")) if token_match else None,
                    "context_limit": int(limit_match.group(1).replace(",", "")) if limit_match else None,
                })
                last_overflow_step = step_num

        if not overflow_events:
            return []

        # Determine if agent recovered
        recovered = False
        max_step = step_files[-1][0]
        if last_overflow_step < max_step:
            recovered = True
        else:
            recovered = self._has_work_after_overflow(step_files[-1][1])

        return [ErrorCheckResult(
            error_type="context_overflow",
            detected=True,
            count=len(overflow_events),
            fatal=not recovered,
            details={
                "first_overflow_step": overflow_events[0]["step"],
                "input_tokens_at_overflow": overflow_events[0]["input_tokens"],
                "context_limit": overflow_events[0]["context_limit"],
                "recovered": recovered,
                "events": overflow_events,
            },
        )]

    @staticmethod
    def _has_work_after_overflow(step_path: Path) -> bool:
        saw_overflow = False
        for line in step_path.read_text(errors="replace").split("\n"):
            if "ContextOverflowError" in line:
                saw_overflow = True
                continue
            if not saw_overflow:
                continue
            try:
                data = json.loads(line.strip())
            except json.JSONDecodeError:
                continue
            if data.get("type") in ("text", "tool_call", "step_finish"):
                return True
        return False


class OpenCodeApiErrorChecker(ErrorChecker):
    """Detect non-overflow API errors in OpenCode step files (APIError, UnknownError, etc.)."""

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "opencode"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        error_counts: dict[str, int] = {}
        total = 0

        for step_num, step_path in step_files:
            for line in step_path.read_text(errors="replace").split("\n"):
                if '"type":"error"' not in line and '"type": "error"' not in line:
                    continue
                try:
                    data = json.loads(line.strip())
                except json.JSONDecodeError:
                    continue
                if data.get("type") != "error":
                    continue

                error = data.get("error", {})
                name = error.get("name", "unknown")
                msg = error.get("data", {}).get("message", "")

                # Skip errors handled by dedicated checkers
                if name == "ContextOverflowError" or CONTEXT_LIMIT_MSG_RE.search(msg):
                    continue
                if "Tool call not allowed while generating summary" in msg:
                    continue

                error_counts[name] = error_counts.get(name, 0) + 1
                total += 1

        if total == 0:
            return []

        return [ErrorCheckResult(
            error_type="api_error",
            detected=True,
            count=total,
            fatal=False,
            details={"error_counts": error_counts},
        )]


TOOL_CALL_DURING_SUMMARY_RE = re.compile(
    r"Tool call not allowed while generating summary:\s*(\w+)"
)


class OpenCodeToolCallDuringSummaryChecker(ErrorChecker):
    """Detect models generating tool calls during OpenCode summary generation."""

    def __init__(self, all_steps: bool = False):
        self.all_steps = all_steps

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "opencode"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        files_to_check = step_files if self.all_steps else [step_files[-1]]

        tool_counts: dict[str, int] = {}
        total = 0

        for _step_num, step_path in files_to_check:
            for line in step_path.read_text(errors="replace").split("\n"):
                m = TOOL_CALL_DURING_SUMMARY_RE.search(line)
                if not m:
                    continue
                tool = m.group(1)
                tool_counts[tool] = tool_counts.get(tool, 0) + 1
                total += 1

        if total == 0:
            return []

        return [ErrorCheckResult(
            error_type="tool_call_during_summary",
            detected=True,
            count=total,
            fatal=False,
            details={"tool_counts": tool_counts},
        )]


class LitellmApiErrorChecker(ErrorChecker):
    """Detect litellm API errors in step files (any CLI agent using litellm)."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        error_counts: dict[str, int] = {}
        context_overflow_count = 0
        total = 0
        seen = set()

        for step_num, step_path in step_files:
            content = step_path.read_text(errors="replace")
            has_context_error = CONTEXT_LIMIT_MSG_RE.search(content) is not None

            for line in content.split("\n"):
                m = LITELLM_ERROR_RE.search(line)
                if not m:
                    continue

                error_type = m.group(1) or m.group(2)

                # Reclassify BadRequestError as ContextWindowExceeded when appropriate
                if CONTEXT_LIMIT_MSG_RE.search(line):
                    error_type = "ContextWindowExceeded"
                elif has_context_error and error_type == "BadRequestError":
                    error_type = "ContextWindowExceeded"

                dedup_key = (step_num, error_type, line.strip()[:80])
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)

                if error_type == "ContextWindowExceeded":
                    context_overflow_count += 1
                else:
                    error_counts[error_type] = error_counts.get(error_type, 0) + 1
                total += 1

        results = []
        if context_overflow_count > 0:
            results.append(ErrorCheckResult(
                error_type="context_overflow",
                detected=True,
                count=context_overflow_count,
                fatal=False,
            ))
        if error_counts:
            results.append(ErrorCheckResult(
                error_type="api_error",
                detected=True,
                count=sum(error_counts.values()),
                fatal=False,
                details={"error_counts": error_counts},
            ))
        return results


LLM_BACKEND_ERROR_RE = re.compile(r"LLM backend error")
LLM_BACKEND_REASON_RE = re.compile(r"^\s*reason:\s*(.+)", re.MULTILINE)
OPENHANDS_LLM_ERROR_CODE_RE = re.compile(r'"code":\s*"(LLMServiceUnavailableError|LLMResponseError)"')
OPENHANDS_LLM_BAD_REQUEST_RE = re.compile(r'"code":\s*"(LLMBadRequestError)"')
OPENHANDS_LLM_ERROR_DETAIL_RE = re.compile(r'"detail":\s*"([^"]*)"')


class LLMBackendErrorChecker(ErrorChecker):
    """Detect LLM backend errors in step files (litellm proxy failures)."""

    def __init__(self, all_steps: bool = False):
        self.all_steps = all_steps

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        files_to_check = step_files if self.all_steps else [step_files[-1]]

        reason_counts: dict[str, int] = {}
        total = 0

        for _step_num, step_path in files_to_check:
            lines = step_path.read_text(errors="replace").split("\n")
            for i, line in enumerate(lines):
                # Pattern 1: vibe/opencode "LLM backend error" with reason on next line
                if LLM_BACKEND_ERROR_RE.search(line):
                    total += 1
                    reason = "unknown"
                    for j in range(i + 1, min(i + 4, len(lines))):
                        m = LLM_BACKEND_REASON_RE.match(lines[j])
                        if m:
                            reason = m.group(1).strip()[:100]
                            break
                    reason_counts[reason] = reason_counts.get(reason, 0) + 1
                    continue

                # Pattern 2: OpenHands LLMServiceUnavailableError in JSON events
                m = OPENHANDS_LLM_ERROR_CODE_RE.search(line)
                if m:
                    total += 1
                    reason = m.group(1)
                    # Try to get detail from same or nearby lines
                    search_block = "\n".join(lines[max(0, i - 2):i + 5])
                    dm = OPENHANDS_LLM_ERROR_DETAIL_RE.search(search_block)
                    if dm:
                        reason = dm.group(1).strip()[:100]
                    reason_counts[reason] = reason_counts.get(reason, 0) + 1

        if total == 0:
            return []

        return [ErrorCheckResult(
            error_type="llm_backend_error",
            detected=True,
            count=total,
            fatal=False,
            details={"reason_counts": reason_counts},
        )]


class LLMBadRequestChecker(ErrorChecker):
    """Detect OpenHands LLMBadRequestError in step files (model-side errors)."""

    def __init__(self, all_steps: bool = False):
        self.all_steps = all_steps

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        files_to_check = step_files if self.all_steps else [step_files[-1]]

        reason_counts: dict[str, int] = {}
        total = 0

        for _step_num, step_path in files_to_check:
            lines = step_path.read_text(errors="replace").split("\n")
            for i, line in enumerate(lines):
                if not OPENHANDS_LLM_BAD_REQUEST_RE.search(line):
                    continue
                total += 1
                reason = "LLMBadRequestError"
                search_block = "\n".join(lines[max(0, i - 2):i + 5])
                dm = OPENHANDS_LLM_ERROR_DETAIL_RE.search(search_block)
                if dm:
                    reason = dm.group(1).strip()[:100]
                reason_counts[reason] = reason_counts.get(reason, 0) + 1

        if total == 0:
            return []

        return [ErrorCheckResult(
            error_type="llm_bad_request",
            detected=True,
            count=total,
            fatal=False,
            details={"reason_counts": reason_counts},
        )]


MINISWE_EXIT_RE = re.compile(r"^Exit:\s*$", re.MULTILINE)


class MiniSweExitChecker(ErrorChecker):
    """Detect miniswe 'Exit:\\n<reason>' patterns in step files."""

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "miniswe"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        reason_counts: dict[str, int] = {}
        total = 0

        for _step_num, step_path in step_files:
            lines = step_path.read_text(errors="replace").split("\n")
            for i, line in enumerate(lines):
                if line.strip() != "Exit:":
                    continue
                reason = ""
                for j in range(i + 1, min(i + 3, len(lines))):
                    if lines[j].strip():
                        reason = lines[j].strip()[:150]
                        break
                if not reason:
                    reason = "(empty)"
                key = reason.split(":")[0] if ":" in reason else reason
                reason_counts[key] = reason_counts.get(key, 0) + 1
                total += 1

        if not reason_counts:
            return []

        return [ErrorCheckResult(
            error_type="miniswe_exit",
            detected=True,
            count=total,
            fatal=False,
            details={"reason_counts": reason_counts},
        )]


class CredentialExpiryChecker(ErrorChecker):
    """Detect AWS credential expiry in trajectory.json and agent_logs."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        # Check trajectory.json
        traj_path = scenario_dir / "trajectory.json"
        if traj_path.exists():
            content = traj_path.read_text(errors="replace")
            if CREDENTIAL_EXPIRED_NEEDLE in content:
                return [self._make_result(scenario_dir)]

        # Check agent_logs
        log_dir = scenario_dir / "agent_logs"
        if log_dir.is_dir():
            for f in log_dir.iterdir():
                if not f.is_file():
                    continue
                for line in f.read_text(errors="replace").split("\n"):
                    if CREDENTIAL_EXPIRED_NEEDLE in line:
                        return [self._make_result(scenario_dir)]

        return []

    @staticmethod
    def _make_result(scenario_dir: Path) -> ErrorCheckResult:
        # Determine if the expiry killed the scenario
        traj = _read_trajectory_json(scenario_dir)
        killed = True
        if traj:
            summary = traj.get("summary", {})
            details = summary.get("details", {})
            total_turns = details.get("total_turns", 0)
            completed = details.get("turns_completed", 0)
            if total_turns > 0 and completed >= total_turns:
                killed = False

            events = traj.get("trajectory", [])
            if events:
                last = events[-1]
                if isinstance(last, dict):
                    if last.get("type") == "error" and "security token" in json.dumps(last).lower():
                        killed = True
                    elif last.get("type") != "error":
                        killed = False

        return ErrorCheckResult(
            error_type="credential_expiry",
            detected=True,
            count=1,
            fatal=killed,
        )


class ServerFailureChecker(ErrorChecker):
    """Detect 'Server failed to start' in scenario log files."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        log_file = _find_scenario_log(scenario_dir)
        if not log_file:
            return []

        count = 0
        for line in log_file.read_text(errors="replace").split("\n"):
            if SERVER_FAIL_RE.search(line):
                count += 1

        if count == 0:
            return []

        return [ErrorCheckResult(
            error_type="server_failure",
            detected=True,
            count=count,
            fatal=False,
        )]


class FatalErrorChecker(ErrorChecker):
    """Detect 'All N retries failed' in scenario log files and classify the error."""

    CATEGORY_PATTERNS = [
        ("context_overflow", CONTEXT_LIMIT_MSG_RE),
        ("credential_expiry", re.compile(re.escape(CREDENTIAL_EXPIRED_NEEDLE))),
        ("empty_output", re.compile(r"empty output|returned empty", re.IGNORECASE)),
        ("nonzero_exit", re.compile(r"Non-zero returncode", re.IGNORECASE)),
        ("timeout", re.compile(r"timeout", re.IGNORECASE)),
        ("rate_limit", re.compile(r"rate.?limit|RateLimitError", re.IGNORECASE)),
        ("connection_error", re.compile(r"connection|ConnectionError", re.IGNORECASE)),
        ("api_error", re.compile(r"BadRequestError|APIError")),
    ]

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        log_file = _find_scenario_log(scenario_dir)
        if not log_file:
            return []

        lines = log_file.read_text(errors="replace").split("\n")
        for i, line in enumerate(lines):
            if not RETRIES_EXHAUSTED_RE.search(line):
                continue

            error_msg = None
            if i + 1 < len(lines):
                m = HARNESS_ERROR_RE.search(lines[i + 1])
                if m:
                    error_msg = m.group(1).strip()
            if not error_msg:
                error_msg = line.strip()

            category = self._classify(error_msg)
            return [ErrorCheckResult(
                error_type="fatal_error",
                detected=True,
                count=1,
                fatal=True,
                details={"category": category, "message": error_msg[:200]},
            )]

        return []

    def _classify(self, message: str) -> str:
        for category, pattern in self.CATEGORY_PATTERNS:
            if pattern.search(message):
                return category
        return "unknown"


DISK_FULL_RE = re.compile(r"No space left on device")
DISK_FULL_TURN_RE = re.compile(r"agent_code/turn_(\d+)")


class DiskFullChecker(ErrorChecker):
    """Detect 'No space left on device' errors in scenario log files."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        log_file = _find_scenario_log(scenario_dir)
        if not log_file:
            return []

        content = log_file.read_text(errors="replace")
        if not DISK_FULL_RE.search(content):
            return []

        turns = set()
        for line in content.split("\n"):
            if DISK_FULL_RE.search(line):
                for m in DISK_FULL_TURN_RE.finditer(line):
                    turns.add(int(m.group(1)))
        turns = sorted(turns)
        first_turn = turns[0] if turns else None

        return [ErrorCheckResult(
            error_type="disk_full",
            detected=True,
            count=1,
            fatal=True,
            details={
                "first_turn": first_turn,
                "affected_turns": turns,
            },
        )]


ARG_LIST_TOO_LONG_RE = re.compile(r"OSError.*Argument list too long")


class ArgListTooLongChecker(ErrorChecker):
    """Detect 'Argument list too long' OSError in scenario log files."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        log_file = _find_scenario_log(scenario_dir)
        if not log_file:
            return []

        content = log_file.read_text(errors="replace")
        if not ARG_LIST_TOO_LONG_RE.search(content):
            return []

        turns = set()
        for line in content.split("\n"):
            if ARG_LIST_TOO_LONG_RE.search(line):
                for m in DISK_FULL_TURN_RE.finditer(line):
                    turns.add(int(m.group(1)))
        turns = sorted(turns)
        first_turn = turns[0] if turns else None

        return [ErrorCheckResult(
            error_type="arg_list_too_long",
            detected=True,
            count=1,
            fatal=True,
            details={
                "first_turn": first_turn,
                "affected_turns": turns,
            },
        )]


EXCEPTION_CATCH_RE = re.compile(
    r"'>=' not supported between instances of '(\w+)' and 'int'"
)


class ExceptionCatchErrorChecker(ErrorChecker):
    """Detect traceback.format_exc(e) misuse that crashes the retry loop."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        log_file = _find_scenario_log(scenario_dir)
        if not log_file:
            return []

        content = log_file.read_text(errors="replace")
        matches = EXCEPTION_CATCH_RE.findall(content)
        if not matches:
            return []

        counts: dict[str, int] = {}
        for exc_type in matches:
            counts[exc_type] = counts.get(exc_type, 0) + 1

        return [ErrorCheckResult(
            error_type="exception_catch_error",
            detected=True,
            count=len(matches),
            fatal=False,
            details={"exception_types": counts},
        )]


class UnparseableTestResultsChecker(ErrorChecker):
    """Detect 'Could not parse test results' warnings in scenario logs."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        log_file = _find_scenario_log(scenario_dir)
        if not log_file:
            return []

        turns: list[int] = []
        for line in log_file.read_text(errors="replace").split("\n"):
            m = UNPARSEABLE_TURN_RE.search(line)
            if m:
                turns.append(int(m.group(1)))

        if not turns:
            return []

        per_turn: dict[int, int] = {}
        for t in turns:
            per_turn[t] = per_turn.get(t, 0) + 1

        return [ErrorCheckResult(
            error_type="unparseable_test_results",
            detected=True,
            count=len(turns),
            fatal=False,
            details={"turns": sorted(set(turns)), "per_turn": per_turn},
        )]


class OpenHandsStuckChecker(ErrorChecker):
    """Detect OpenHands stuck loop patterns (Action/Error loop, Action/Observation loop)."""

    # stuck_detector.py emits the specific loop type; the message may wrap across lines
    STUCK_TYPE_RE = re.compile(
        r"WARNING\s+(Action, Error loop|Action, Observation loop|Alternating Action)"
        r".*stuck_detector\.py"
    )

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "openhands"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        total = 0
        stuck_types: dict[str, int] = {}
        affected_steps: list[int] = []

        for step_num, step_path in step_files:
            content = step_path.read_text(errors="replace")
            step_count = len(OPENHANDS_STUCK_RE.findall(content))
            if step_count == 0:
                continue

            total += step_count
            affected_steps.append(step_num)

            for m in self.STUCK_TYPE_RE.finditer(content):
                stuck_type = m.group(1).rstrip(",").strip()
                stuck_types[stuck_type] = stuck_types.get(stuck_type, 0) + 1

        if total == 0:
            return []

        return [ErrorCheckResult(
            error_type="agent_stuck",
            detected=True,
            count=total,
            fatal=False,
            details={
                "stuck_types": stuck_types,
                "affected_steps": affected_steps,
            },
        )]


class OpenHandsAgentErrorChecker(ErrorChecker):
    """Count and classify AgentErrorEvents from OpenHands event files.

    These are tool validation errors — the model called a tool with bad args.
    """

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "openhands"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        events_dir = _get_openhands_events_dir(scenario_dir)
        if not events_dir:
            return []

        event_files = sorted(events_dir.glob("event-*.json"))
        total = 0
        tool_counts: dict[str, int] = {}
        last_errors: list[dict] = []

        for f in event_files:
            with open(f) as fh:
                ev = json.load(fh)
            if ev.get("kind") != "AgentErrorEvent":
                continue
            total += 1
            tool = ev.get("tool_name", "unknown")
            tool_counts[tool] = tool_counts.get(tool, 0) + 1
            last_errors.append({
                "tool": tool,
                "error": (ev.get("error") or "")[:300],
            })

        if total == 0:
            return []

        # Keep only last 3 errors for details
        return [ErrorCheckResult(
            error_type="agent_error",
            detected=True,
            count=total,
            fatal=False,
            details={
                "tool_counts": tool_counts,
                "last_errors": last_errors[-3:],
            },
        )]


class OpenHandsConversationErrorChecker(ErrorChecker):
    """Detect ConversationErrorEvents from OpenHands event files.

    These are environment-level errors: LLM bad requests, timeouts,
    condensation failures, etc.
    """

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "openhands"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        events_dir = _get_openhands_events_dir(scenario_dir)
        if not events_dir:
            return []

        total = 0
        code_counts: dict[str, int] = {}
        distinct_errors: dict[str, dict] = {}

        for f in sorted(events_dir.glob("event-*.json")):
            with open(f) as fh:
                ev = json.load(fh)
            if ev.get("kind") != "ConversationErrorEvent":
                continue
            total += 1
            code = ev.get("code", "unknown")
            code_counts[code] = code_counts.get(code, 0) + 1
            detail = (ev.get("detail") or "")[:300]
            dedup_key = f"{code}:{detail[:80]}"
            if dedup_key not in distinct_errors:
                distinct_errors[dedup_key] = {"code": code, "detail": detail, "count": 0}
            distinct_errors[dedup_key]["count"] += 1

        if total == 0:
            return []

        return [ErrorCheckResult(
            error_type="conversation_error",
            detected=True,
            count=total,
            fatal=False,
            details={
                "code_counts": code_counts,
                "distinct_errors": list(distinct_errors.values()),
            },
        )]


class OpenHandsLastActionChecker(ErrorChecker):
    """Analyze the last agent action from OpenHands event files.

    Reports the action kind and flags dangerous commands (pkill, killall, etc.).
    """

    def applies_to(self, scenario_dir: Path) -> bool:
        return detect_agent_type(str(scenario_dir)) == "openhands"

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        ev, observation = _get_last_agent_event(scenario_dir)
        if not ev:
            return []

        action = ev.get("action", {})
        action_kind = action.get("kind", ev.get("kind", "unknown"))
        command = action.get("command", "")
        summary = ev.get("summary", "")
        thought_blocks = ev.get("thought", [])
        thought = ""
        if thought_blocks and isinstance(thought_blocks[0], dict):
            thought = thought_blocks[0].get("text", "")[:300]

        details = {
            "action_kind": action_kind,
            "summary": summary[:200],
            "command": command[:300],
            "thought": thought,
            "has_result": observation is not None,
        }

        if observation:
            obs = observation.get("observation", {})
            details["exit_code"] = obs.get("exit_code")
            content = obs.get("content", "")
            if isinstance(content, list):
                text_parts = [c.get("text", "") for c in content if isinstance(c, dict)]
                content = "\n".join(text_parts)
            details["result"] = content[:500]
        else:
            details["exit_code"] = None
            details["result"] = "(no observation — agent may have killed itself)"

        # Check for dangerous commands
        dangerous = []
        for label, pattern in DANGEROUS_CMD_PATTERNS:
            if pattern.search(command):
                dangerous.append(label)
        if dangerous:
            details["dangerous_commands"] = dangerous

        return [ErrorCheckResult(
            error_type="last_action",
            detected=True,
            count=1,
            fatal=False,
            details=details,
        )]


RETURN_CODE_RE = re.compile(r"^Return code:\s*(-?\d+)\s*$", re.MULTILINE)

# ---------------------------------------------------------------------------
# OpenHands event helpers
# ---------------------------------------------------------------------------

def _get_openhands_events_dir(scenario_dir: Path) -> Path | None:
    session_dir = scenario_dir / "openhands_session_data" / "conversations"
    if not session_dir.is_dir():
        return None
    conv_dirs = [d for d in session_dir.iterdir() if d.is_dir()]
    if not conv_dirs:
        return None
    events_dir = conv_dirs[0] / "events"
    return events_dir if events_dir.is_dir() else None


def _get_last_agent_event(scenario_dir: Path) -> tuple[dict | None, dict | None]:
    """Return (last_agent_event, observation_after_it) from OpenHands events."""
    events_dir = _get_openhands_events_dir(scenario_dir)
    if not events_dir:
        return None, None
    event_files = sorted(events_dir.glob("event-*.json"))
    for i in range(len(event_files) - 1, -1, -1):
        with open(event_files[i]) as fh:
            ev = json.load(fh)
        if ev.get("source") != "agent":
            continue
        observation = None
        if i + 1 < len(event_files):
            with open(event_files[i + 1]) as fh:
                nxt = json.load(fh)
            if nxt.get("kind") == "ObservationEvent":
                observation = nxt
        return ev, observation
    return None, None


DANGEROUS_CMD_PATTERNS = [
    ("pkill_python", re.compile(r"pkill\s.*python")),
    ("killall", re.compile(r"killall\s")),
    ("kill_signal", re.compile(r"kill\s+-(?:9|KILL|TERM)")),
    ("rm_rf", re.compile(r"rm\s+-rf\s+/")),
]

DANGEROUS_CMD_RE = re.compile(
    r"pkill\s|killall\s|kill\s+-9|rm\s+-rf\s+/|"
    r"pkill\s+-9\s+-f\s+.?python"
)


class StepReturnCodeChecker(ErrorChecker):
    """Parse Return code: lines from step files and flag non-zero exit codes."""

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        step_files = _get_step_files(scenario_dir)
        if not step_files:
            return []

        failed_steps = []
        for step_num, step_path in step_files:
            content = step_path.read_text(errors="replace")
            codes = [int(m.group(1)) for m in RETURN_CODE_RE.finditer(content)]
            if not codes:
                continue
            nonzero = [c for c in codes if c != 0]
            if not nonzero:
                continue
            code_counts = {}
            for c in codes:
                code_counts[c] = code_counts.get(c, 0) + 1
            all_failed = len(nonzero) == len(codes)
            failed_steps.append({
                "step": step_num,
                "total_retries": len(codes),
                "failed_retries": len(nonzero),
                "all_failed": all_failed,
                "code_counts": code_counts,
            })

        if not failed_steps:
            return []

        last_step_fatal = failed_steps[-1]["all_failed"] if failed_steps else False
        return [ErrorCheckResult(
            error_type="step_exit_codes",
            detected=True,
            count=len(failed_steps),
            fatal=last_step_fatal,
            details={"steps": failed_steps},
        )]


class CliRetriesExhaustedChecker(ErrorChecker):
    """Detect CLI-level retry exhaustion from trajectory.json.

    This fires when the agent subprocess itself failed repeatedly (SIGTERM,
    empty stdout, crash) — not when the agent ran but tests failed. The
    harness sets retries_exhausted=True in the trajectory entry.
    """

    def check(self, scenario_dir: Path) -> list[ErrorCheckResult]:
        traj = _read_trajectory_json(scenario_dir)
        if not traj:
            return []

        entries = traj.get("trajectory", [])
        hits = []
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            content = entry.get("content")
            if not isinstance(content, dict):
                continue
            if not content.get("retries_exhausted"):
                continue
            hits.append({
                "entry_index": i,
                "error": (content.get("error") or "")[:300],
                "returncode": content.get("returncode"),
            })

        if not hits:
            return []

        error_messages = sorted({h["error"] for h in hits if h["error"]})
        return [ErrorCheckResult(
            error_type="cli_retries_exhausted",
            detected=True,
            count=len(hits),
            fatal=True,
            details={
                "hits": hits,
                "error_messages": error_messages,
            },
        )]


# ---------------------------------------------------------------------------
# Composition
# ---------------------------------------------------------------------------

def build_checkers(all_steps: bool = False) -> list[ErrorChecker]:
    return [
        OpenCodeContextOverflowChecker(),
        OpenCodeApiErrorChecker(),
        OpenCodeToolCallDuringSummaryChecker(all_steps=all_steps),
        LitellmApiErrorChecker(),
        LLMBackendErrorChecker(all_steps=all_steps),
        LLMBadRequestChecker(all_steps=all_steps),
        MiniSweExitChecker(),
        CredentialExpiryChecker(),
        ServerFailureChecker(),
        FatalErrorChecker(),
        DiskFullChecker(),
        ArgListTooLongChecker(),
        ExceptionCatchErrorChecker(),
        UnparseableTestResultsChecker(),
        OpenHandsStuckChecker(),
        OpenHandsAgentErrorChecker(),
        OpenHandsConversationErrorChecker(),
        OpenHandsLastActionChecker(),
        StepReturnCodeChecker(),
        CliRetriesExhaustedChecker(),
    ]


ALL_CHECKERS = build_checkers()


def check_all_errors(
    scenario_dir: Path,
    checkers: list[ErrorChecker] | None = None,
) -> ScenarioErrors:
    """Run all applicable checkers against a scenario directory."""
    if checkers is None:
        checkers = ALL_CHECKERS
    results = []
    for checker in checkers:
        if checker.applies_to(scenario_dir):
            results.extend(checker.check(scenario_dir))
    return ScenarioErrors(results=results)
