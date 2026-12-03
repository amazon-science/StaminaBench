"""Deadlines (see engine/features/edf.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.idle import restricted

MISSES = ("KILL", "DEMOTE")


def miss_text(miss: str) -> str:
    if miss == "KILL":
        return "is killed"
    return "is no longer a real-time process"


def limit_text(spec) -> str:
    """When the CPU time limit kills in the completion step, the deadlines are missed after it."""
    if spec.has("cpulimit") and spec.param("cpulimit", "check") == "AFTER":
        return " and the processes that reached the CPU time limit have been killed"
    return ""


class EdfDef(FeatureDef):
    NAME = "edf"
    TITLE = "Deadlines"
    ADDED = ("SPAWN commands can now give a process a deadline, which makes it a real-time process that runs before "
             "the others")

    def sample_params(self, spec, rnd):
        return {"miss": rnd.choice(MISSES)}

    def param_changes(self, spec, p, rnd):
        new = "DEMOTE" if p["miss"] == "KILL" else "KILL"
        return [ParamChange("miss", new, f"A process that misses its deadline now {miss_text(new)}, instead of "
                                         f"{'being killed' if new == 'DEMOTE' else 'no longer being a real-time process'}")]

    def section(self, spec, p):
        child = (" A child that an F instruction creates from a real-time process is a real-time process too, with "
                 "the same deadline." if spec.has("fork") else "")
        if p["miss"] == "KILL":
            action = ("Then the process is killed at once: the simulator writes `KILLED <process>`, and the process "
                      "leaves its CPU when it is `RUNNING`, the ready queue when it is `READY`, or its wait when it "
                      "is `BLOCKED`, and enters the state `KILLED`; from any other state it enters the state "
                      "`KILLED` directly. Its finish tick is t (see Termination).")
        else:
            action = ("Then the process is no longer a real-time process, from then on. Nothing else changes: it "
                      "stays in its state, on its CPU or in its place in the ready queue.")
        limit = limit_text(spec)
        return ("A SPAWN command with the key `deadline` creates a real-time process, whose deadline is the tick of "
                f"the key.{child} Every other process is not a real-time process.\n\n"
                f"In the completion step of every tick t, when every CPU has been handled{limit}, every real-time "
                "process whose deadline is t and that has not terminated misses its deadline. The processes miss "
                "their deadlines one after another, in the order in which they were created. For each one, the "
                f"simulator writes `MISS <process>`. {action} A process that terminated at tick t or before does "
                "not miss its deadline. The rules for real-time processes in the policy order and in preemption "
                "are in the Scheduling policy section.")

    def spawn_keys(self, spec, p):
        return [("deadline=<tick>", "The deadline of a SPAWN command is greater than its `at`.")]

    def events(self, spec, p):
        rows = [Event("MISS", "process", "The real-time process missed its deadline.")]
        if p["miss"] == "KILL":
            rows.append(Event("KILLED", "process", "The process was killed."))
        return rows

    def states(self, spec, p):
        return [("KILLED", "it was killed")] if p["miss"] == "KILL" else []

    def order_rules(self, spec, p):
        cpus = " on the CPUs on which it can run" if restricted(spec) else ""
        return [
            "Real-time processes (see Deadlines) come first in policy order, before all other processes, in "
            "ascending order of deadline. Real-time processes with the same deadline, and the other processes, "
            "keep among themselves the order that the rules above give them.",
            "A real-time process preempts under every policy. In the dispatch step, when no process of the ready "
            "queue can be dispatched and the first process in policy order is a real-time process, it preempts a "
            "running process (see Ticks): the least urgent running process that is not a real-time process, and "
            f"among equally urgent ones the one on the highest-numbered CPU. When every running process{cpus} is a "
            "real-time process, it preempts the running process of the latest deadline if that deadline is later "
            "than its own, and among those of equal deadline the one on the highest-numbered CPU. The rule of the "
            "policy above does not apply then.",
            "A running real-time process is never preempted by a process that is not a real-time process: when the "
            "first process in policy order is not a real-time process, the rule of the policy above, if it "
            "preempts, applies only to the running processes that are not real-time processes.",
        ]

    def adds_preemption(self, spec, p):
        return True

    def step_notes(self, spec, p):
        return {"COMPLETION": [f"When every CPU has been handled{limit_text(spec)}, the real-time processes whose "
                               "deadline is t miss it (see Deadlines)."]}

    def spawn_fields(self, gen, p, name, focus):
        if not gen.chance(0.5 if focus else 0.2):
            return []
        tick, _, _, prog = gen.spawns[-1]
        work = sum(int(op[1:]) for op in prog if op[0] in "CI")
        return [f"deadline={tick + max(1, work + gen.rnd.randint(-4, 12))}"]
