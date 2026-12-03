"""Priority changes (see engine/features/renice.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

REQUEUES = ("STAY", "HEAD", "TAIL")


def action(requeue: str, gerund: bool) -> str:
    """What a RENICE command does to a `READY` process."""
    if requeue == "STAY":
        return "leaving it in its place" if gerund else "leaves it in its place"
    verb = "moving" if gerund else "moves"
    return f"{verb} it to the {requeue.lower()} of the ready queue"


class ReniceDef(FeatureDef):
    NAME = "renice"
    TITLE = "Priority changes"
    ADDED = "Workload files can now change the priority of a process with the new command RENICE"

    def sample_params(self, spec, rnd):
        return {"requeue": rnd.choice(REQUEUES)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("requeue", new, f"A RENICE command of a `READY` process now {action(new, False)}, "
                                            f"instead of {action(p['requeue'], True)}")
                for new in REQUEUES if new != p["requeue"]]

    def section(self, spec, p):
        if p["requeue"] == "STAY":
            ready = "A `READY` process keeps its place in the ready queue."
        else:
            ready = (f"A `READY` process moves to the {p['requeue'].lower()} of the ready queue: it stays in the "
                     "ready queue, and the order of the other processes does not change.")
        preempt = (", so that the dispatch step of the same tick can preempt by it (see Ticks)" if spec.preempts()
                   else "")
        return ("A RENICE command sets the priority of the process of its name to the priority of the command. "
                "When no process of that name has been created, or the process has terminated, the simulator writes "
                "`RENICE_FAILED <name>` and nothing else happens. Otherwise the simulator writes `RENICE <process> "
                "<priority>` with the new priority, and from then on the process has the new priority, in whatever "
                "state it is, also when the new priority is the old one. Its effective priority follows from the new "
                f"priority by the rules of the Processes section.\n\n{ready} The command itself makes no process "
                f"leave its CPU or the ready queue, but the steps after it use the new priority{preempt}. It does not "
                "change the place of a process in a wait queue.")

    def commands(self, spec, p):
        return ["`RENICE at=<tick> name=<name> prio=<priority>` changes the priority of a process (see Priority "
                "changes)."]

    def workload_notes(self, spec, p):
        return ["The name of a RENICE command can be any name, also one that no process has yet."]

    def events(self, spec, p):
        return [Event("RENICE", "process, priority", "The priority of the process changed to the priority."),
                Event("RENICE_FAILED", "name", "A RENICE command named no process whose priority can change.")]

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(2, 4) if focus else gen.rnd.randint(0, 2)):
            tick, name, _, _ = gen.rnd.choice(gen.spawns)
            if gen.chance(0.1):
                name = name + ".1"
            at = max(0, tick + gen.rnd.randint(-1, 10))
            out.append((at, f"RENICE at={at} name={name} prio={gen.rnd.randint(1, 9)}"))
        return out
