"""Snapshots (see engine/features/snapshot.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("POLICY", "QUEUE")
WHENS = ("COMMAND", "DISPATCH")


def order_text(order: str) -> str:
    return "policy order" if order == "POLICY" else "queue order"


def when_text(when: str) -> str:
    return "when its command takes effect" if when == "COMMAND" else "after the dispatch step"


class SnapshotDef(FeatureDef):
    NAME = "snapshot"
    TITLE = "Snapshots"
    ADDED = "Workload files can now take snapshots of the ready queue and the CPUs with the new command SNAPSHOT"

    def sample_params(self, spec, rnd):
        return {"order": rnd.choice(ORDERS), "when": rnd.choice(WHENS)}

    def param_changes(self, spec, p, rnd):
        order = "QUEUE" if p["order"] == "POLICY" else "POLICY"
        when = "DISPATCH" if p["when"] == "COMMAND" else "COMMAND"
        return [ParamChange("order", order, f"A snapshot now lists the ready queue in {order_text(order)} instead of "
                                            f"{order_text(p['order'])}"),
                ParamChange("when", when, f"A snapshot is now taken {when_text(when)}, instead of "
                                          f"{when_text(p['when'])}")]

    def section(self, spec, p):
        if p["order"] == "POLICY":
            order = "in policy order at that moment (see Scheduling policy)"
        else:
            order = "in queue order"
        if p["when"] == "COMMAND":
            when = ("A SNAPSHOT command takes its snapshot when it takes effect in the commands step, after the "
                    "commands before it in the file, and writes it at once.")
        else:
            when = ("A SNAPSHOT command does nothing in the commands step. Its snapshot is taken after the dispatch "
                    "step of its tick, when the dispatch step has written all its events, and written at once. The "
                    "snapshots of several SNAPSHOT commands of one tick are written one after another.")
        return (f"{when} A snapshot is a group of event lines. The first one is `SNAP_READY` followed by the names "
                f"of the processes in the ready queue, {order}, separated by single spaces, or followed by `-` when "
                "the ready queue is empty. Then comes one line `SNAP_CPU <cpu> <process>` per CPU, in ascending "
                "order, with the process that is on the CPU, or `-` when no process is on it.")

    def commands(self, spec, p):
        return ["`SNAPSHOT at=<tick>` writes the ready queue and the CPUs (see Snapshots)."]

    def events(self, spec, p):
        return [Event("SNAP_READY", "processes", "The processes in the ready queue at a snapshot, or `-`."),
                Event("SNAP_CPU", "CPU, process", "The process on the CPU at a snapshot, or `-`.")]

    def step_notes(self, spec, p):
        if p["when"] == "COMMAND":
            return {}
        done = "When neither case applies any more" if spec.preempts() else "When it no longer applies"
        return {"DISPATCH": [f"{done}, the snapshots of the SNAPSHOT commands with `at=t` are written (see "
                             "Snapshots)."]}

    def extra_commands(self, gen, p, focus):
        last = max(tick for tick, _, _, _ in gen.spawns) + 12
        out = []
        for _ in range(gen.rnd.randint(2, 4) if focus else gen.rnd.randint(0, 1)):
            at = gen.rnd.randint(0, last)
            out.append((at, f"SNAPSHOT at={at}"))
        return out
