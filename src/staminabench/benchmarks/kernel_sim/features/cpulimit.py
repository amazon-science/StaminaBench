"""CPU time limit (see engine/features/cpulimit.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

LIMITS = range(10, 21)
CHECKS = ("BEFORE", "AFTER")


class CpulimitDef(FeatureDef):
    NAME = "cpulimit"
    TITLE = "CPU time limit"
    ADDED = "Processes now have a limit of CPU time, and a process that reaches it is killed"

    def sample_params(self, spec, rnd):
        return {"limit": rnd.choice(LIMITS), "check": rnd.choice(CHECKS)}

    def param_changes(self, spec, p, rnd):
        limit = rnd.choice([v for v in LIMITS if v != p["limit"] and abs(v - p["limit"]) <= 3])
        if p["check"] == "BEFORE":
            check = ParamChange("check", "AFTER", "A process that reached the CPU time limit is now killed at the end "
                                                  "of the completion step, instead of before it")
        else:
            check = ParamChange("check", "BEFORE", "A process that reached the CPU time limit is now killed before "
                                                   "the completion step, instead of at its end")
        return [ParamChange("limit", limit, f"The CPU time limit changes from {p['limit']} ticks to {limit} ticks"),
                check]

    def section(self, spec, p):
        limit = p["limit"]
        head = (f"The CPU time limit is {limit} ticks: a process may run for at most {limit} ticks. A process "
                f"reaches the limit when its CPU time becomes {limit}, in the run step of a tick in which it runs. It "
                "is killed in the next tick.\n\n")
        if p["check"] == "BEFORE":
            return head + (
                "At the start of every tick from tick 1 on, before the completion step (see Ticks), the simulator "
                f"takes every CPU in ascending order whose process has a CPU time of {limit} or more. For each one, "
                "it writes `LIMIT <process>` and kills the process at once: it writes `KILLED <process>`, and the "
                "process leaves its CPU and enters the state `KILLED`. Its finish tick is the tick of the kill. The "
                "clean-up of its termination follows at once (see Termination), before the next CPU is taken. The "
                "process does not take its next instruction, also when it ended its C instruction in the tick "
                "before.")
        return head + (
            "At the end of the completion step, when every CPU has been handled (see Ticks), the simulator takes "
            "every CPU in ascending order that ran a process during the tick before. When that process has not "
            f"terminated and its CPU time is {limit} or more, the simulator writes `LIMIT <process>` and kills the "
            "process at once: it writes `KILLED <process>`, and the process leaves its CPU when it is `RUNNING`, the "
            "ready queue when it is `READY`, or its wait when it is `BLOCKED`, and enters the state `KILLED`. Its "
            "finish tick is the tick of the kill. The clean-up of its termination follows at once (see "
            "Termination), before the next CPU is taken. So the process first takes its next instruction "
            "when it ended its C instruction, and it may expire; a process that exits in the completion step is not "
            "killed.")

    def events(self, spec, p):
        return [Event("LIMIT", "process", "The process reached its CPU time limit."),
                Event("KILLED", "process", "The process was killed.")]

    def states(self, spec, p):
        return [("KILLED", "it was killed")]

    def step_notes(self, spec, p):
        if p["check"] == "BEFORE":
            return {"START": ["From tick 1 on, before step 1, the processes that reached the CPU time limit are "
                              "killed (see CPU time limit)."]}
        return {"COMPLETION": ["When every CPU has been handled, the processes that reached the CPU time limit are "
                               "killed (see CPU time limit)."]}
