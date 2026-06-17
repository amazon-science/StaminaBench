import json
from typing import List, Dict, Any, Optional
from datetime import datetime
import numpy as np


def make_json_safe(obj: Any) -> Any:
    """Recursively convert an object into something JSON-serializable."""
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    elif isinstance(obj, (list, tuple, set)):
        return [make_json_safe(x) for x in obj]
    elif isinstance(obj, dict):
        return {str(k): make_json_safe(v) for k, v in obj.items()}
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif hasattr(obj, "item"):  # numpy scalar
        try:
            return obj.item()
        except Exception:
            pass
    elif isinstance(obj, TrajectoryInfo):
        print('what the hell?')
        return "TrajInfo"
    elif hasattr(obj, "__dict__"):
        # For custom objects, try to use their dict
        return make_json_safe(vars(obj))
    else:
        # Last resort: convert to string
        return str(obj)


class TrajectoryInfo:
    def __init__(self, logging_path: Optional[str] = None):
        self.trajectory: List[Dict[str, Any]] = []
        self.index = 0
        self.summary: Dict[str, Any] = {}
        self.raw_data: Dict[str, Any] = {}
        self.logging_path = logging_path
        self.scenario_eval_completed: bool = False

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count using text_length / 4"""
        return len(text) // 4 if text else 0

    def add_entry(
        self,
        entry_type: str,
        content: Any,
        input_tokens=None,
        output_tokens=None,
        total_tokens=None,
    ) -> None:
        """Add an entry to the trajectory"""
        if isinstance(content, str) and output_tokens is None:
            output_tokens = self._estimate_tokens(content)

        entry = {
            "type": entry_type,
            "timestamp": datetime.now().isoformat(),
            "index": self.index,
            "content": content,
            "total_tokens": total_tokens,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        }

        self.trajectory.append(entry)
        self.index += 1

    def update_summary(self, **kwargs) -> None:
        """Update the trajectory summary with custom fields"""
        self.summary.update(kwargs)

    def log_raw_data(self, key: str, data: Dict[str, Any]) -> None:
        """Log raw dictionary data"""
        self.raw_data[key] = data

    def get_summary(self) -> Dict[str, Any]:
        """Get the trajectory summary with computed stats"""
        total_tokens = sum(
            entry.get("tokens", 0)
            for entry in self.trajectory
            if entry.get("output_tokens")
        )
        num_steps = len(self.trajectory)

        computed_summary = {
            "num_steps": num_steps,
            "total_tokens": total_tokens,
            "scenario_eval_completed": self.scenario_eval_completed,
            **self.summary,
        }

        return computed_summary

    def log_prompt(self, content: str) -> None:
        """Log initial prompt for the agent"""
        self.add_entry("prompt", content)

    def log_user_input(self, content: str) -> None:
        """Log user input"""
        self.add_entry("user_input", content)

    def log_agent_output(self, content: str) -> None:
        """Log agent output/response"""
        self.add_entry("agent_output", content)

    def log_tool_call(self, tool_name: str, input_data: Any, output_data: Any) -> None:
        """Log tool call with input and output"""
        tool_call_data = {"tool": tool_name, "input": input_data, "output": output_data}

        # Estimate tokens for input and output if they're strings
        input_tokens = self._estimate_tokens(str(input_data)) if input_data else 0
        output_tokens = self._estimate_tokens(str(output_data)) if output_data else 0
        total_tokens = input_tokens + output_tokens

        self.add_entry("tool_call", tool_call_data, total_tokens)

    def log_other(
        self, custom_type: str, content: Any, tokens: Optional[int] = None
    ) -> None:
        """Log custom entry type"""
        self.add_entry(custom_type, content, tokens)

    def save_to_json(self, file_path: Optional[str] = None) -> None:
        """Save trajectory, summary, and raw data to JSON file"""
        data = {
            "summary": self.get_summary(),
            "trajectory": self.trajectory,
            "raw_data": self.raw_data,
        }
        file_path = file_path or self.logging_path
        try:
            if file_path:
                with open(file_path, "w") as f:
                    json.dump(make_json_safe(data), f, indent=2)
        except Exception as e:
            print(f"Error saving trajectory to {file_path}: {e}")

    def load_from_json(self, file_path: str) -> None:
        """Load trajectory, summary, and raw data from JSON file"""
        with open(file_path, "r") as f:
            data = json.load(f)

        if isinstance(data, dict) and "trajectory" in data:
            # New format with summary and trajectory
            self.trajectory = data["trajectory"]
            self.summary = data.get("summary", {})
            self.raw_data = data.get("raw_data", {})
        else:
            # Old format - just trajectory data
            self.trajectory = data
            self.summary = {}
            self.raw_data = {}

        # Update index to continue from where we left off
        self.index = len(self.trajectory)

    def get_trajectory(self) -> List[Dict[str, Any]]:
        """Get the current trajectory"""
        return self.trajectory.copy()

    def clear(self) -> None:
        """Clear the trajectory"""
        self.trajectory = []
        self.index = 0
        self.summary = {}
        self.raw_data = {}
        self.scenario_eval_completed = False

    def __len__(self) -> int:
        return len(self.trajectory)

    def to_dict(self) -> dict:
        data = {
            "summary": self.get_summary(),
            "trajectory": self.trajectory,
            "raw_data": self.raw_data,
        }
        return make_json_safe(data)
