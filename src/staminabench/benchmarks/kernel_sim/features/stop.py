"""Stopping and continuing (see engine/features/stop.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

QUEUES = ("HEAD", "TAIL")
SLICES = ("NEW", "KEEP")


def slice_text(spec, p) -> str:
    if p["slice"] == "KEEP":
        return ("A process that is stopped while `RUNNING` keeps its time slice: when it is next dispatched, it goes "
                "on with the time slice in which it was stopped, with the ticks it had already run in it. Stopping a "
                "process in another state does not change the time slice that it gets when it is next dispatched.")
    return ("A process that a STOP command finds `RUNNING` or `READY` starts a new time slice when it is next "
            "dispatched, also a process that was to keep its time slice. A process that a STOP command finds in "
            "another state keeps its time slice as it was.")


class StopDef(FeatureDef):
    NAME = "stop"
    TITLE = "Stopping and continuing"
    ADDED = "Workload files can now stop and continue processes with the new commands STOP and CONT"

    def ready_exits(self, spec, p):
        return ["when it is stopped"]

    def slice_keepers(self, spec, p):
        if p["slice"] == "KEEP":
            return ["a process that was stopped while `RUNNING` (see Stopping and continuing)"]
        return []

    def slice_losers(self, spec, p):
        return (["a STOP command finds it `READY` in between (see Stopping and continuing)"] if p["slice"] == "NEW"
                else [])

    def sample_params(self, spec, rnd):
        return {"cont_queue": rnd.choice(QUEUES), "slice": rnd.choice(SLICES)}

    def param_changes(self, spec, p, rnd):
        queue = "TAIL" if p["cont_queue"] == "HEAD" else "HEAD"
        if p["slice"] == "NEW":
            slice_change = ParamChange("slice", "KEEP", "A process that is stopped while running now keeps its time "
                                                        "slice")
        else:
            slice_change = ParamChange("slice", "NEW", "A process that is stopped now starts a new time slice when it "
                                                       "is next dispatched")
        queue_change = ParamChange("cont_queue", queue, f"A continued process now enters the ready queue at its "
                                                        f"{queue.lower()} instead of its {p['cont_queue'].lower()}")
        return [queue_change, slice_change] if spec.sliced() else [queue_change]

    def section(self, spec, p):
        kill = spec.params("kill")
        pending = (" A pending kill comes first: a stopped process whose kill is pending is killed when its wait "
                   "ends, by the order of the rules in the Processes section." if kill and kill["blocked"] == "ON_WAKE"
                   else "")
        mutex = (" A stopped process that takes a mutex from a wait queue holds it while it is stopped."
                 if spec.has("mutex") else "")
        return ("A STOP command stops the process of its name, and a CONT command continues it. A process is stopped "
                "from the STOP command that stops it until the CONT command that continues it, or until it "
                "terminates. A stopped process never runs and never enters the ready queue. It keeps its program, "
                "its priority and everything else, except what other sections say changes when a process leaves its "
                "CPU, and goes on where it was when it is continued.\n\n"
                "When no process of the name of a STOP command has been created, or the process is already stopped, "
                "or it is in a state other than `RUNNING`, `READY` and `BLOCKED`, the simulator writes "
                "`STOP_FAILED <name>` and nothing else happens. Otherwise the simulator writes `STOPPED <process>`, "
                "and the process is stopped:\n\n"
                "- A `RUNNING` process leaves its CPU and enters the state `STOPPED`.\n"
                "- A `READY` process leaves the ready queue and enters the state `STOPPED`.\n"
                "- A `BLOCKED` process stays `BLOCKED`, and its wait goes on. When its wait ends while it is "
                "stopped, it does not wake: it enters the state `STOPPED`, and the simulator writes no `WAKE` "
                f"(see Processes).{pending}{mutex}\n\n"
                "When no process of the name of a CONT command has been created, or the process is not stopped, the "
                "simulator writes `CONT_FAILED <name>` and nothing else happens. A terminated process is not "
                "stopped. Otherwise the simulator writes `CONTINUED <process>`, and the process is no longer "
                f"stopped. A process in the state `STOPPED` enters the ready queue at its {p['cont_queue'].lower()}. "
                "A `BLOCKED` process stays blocked, and when its wait ends it wakes as usual."
                + ("\n\n" + slice_text(spec, p) if spec.sliced() else ""))

    def commands(self, spec, p):
        return ["`STOP at=<tick> name=<name>` stops a process (see Stopping and continuing).",
                "`CONT at=<tick> name=<name>` continues a stopped process (see Stopping and continuing)."]

    def workload_notes(self, spec, p):
        return ["The name of a STOP or CONT command can be any name, also one that no process has yet."]

    def events(self, spec, p):
        return [Event("STOPPED", "process", "The process was stopped."),
                Event("STOP_FAILED", "name", "A STOP command named no process that can be stopped."),
                Event("CONTINUED", "process", "The process was continued."),
                Event("CONT_FAILED", "name", "A CONT command named no process that is stopped.")]

    def states(self, spec, p):
        return [("STOPPED", "it is stopped and not blocked; a blocked process that is stopped stays `BLOCKED` (see "
                            "Stopping and continuing)")]

    def wake_rules(self, spec, p):
        return ["A stopped process does not wake (see Stopping and continuing): the simulator writes no `WAKE`, and "
                "the process enters the state `STOPPED`."]

    def ready_entries(self, spec, p):
        return ["when it is continued from the state `STOPPED`"]

    def head_entries(self, spec, p):
        return ["a continued process"] if p["cont_queue"] == "HEAD" else []

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else gen.rnd.randint(0, 1)):
            tick, name, _, _ = gen.rnd.choice(gen.spawns)
            if gen.chance(0.1):
                name = name + ".1"
            at = max(0, tick + gen.rnd.randint(-1, 10))
            if gen.chance(0.9):
                out.append((at, f"STOP at={at} name={name}"))
            if gen.chance(0.97):
                cont = at + gen.rnd.randint(1, 8)
                out.append((cont, f"CONT at={cont} name={name}"))
        return out
