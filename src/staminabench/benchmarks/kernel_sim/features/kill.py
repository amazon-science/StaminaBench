"""Killing (see engine/features/kill.py)."""

from staminabench.benchmarks.kernel_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("NOW", "ON_WAKE")


class KillDef(FeatureDef):
    NAME = "kill"
    TITLE = "Killing"
    ADDED = "Workload files can now kill processes with the new command KILL"

    def sample_params(self, spec, rnd):
        return {"blocked": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        if p["blocked"] == "NOW":
            return [ParamChange("blocked", "ON_WAKE", "A KILL command of a blocked process now kills it only when its "
                                                      "wait ends")]
        return [ParamChange("blocked", "NOW", "A KILL command of a blocked process now kills it at once")]

    def section(self, spec, p):
        later = ("When the process is `BLOCKED`, the kill is pending: the simulator writes `KILL_PENDING "
                 "<process>`, and the process stays blocked. When its wait ends, the process is killed instead of "
                 "waking (see Processes). A KILL of a process whose kill is pending writes no event and changes nothing. In every other "
                 "state, the process is killed at once, as below.\n\n") if p["blocked"] == "ON_WAKE" else ""
        return ("A KILL command kills the process of its name. When no process of that name has been created, or "
                "the process has terminated, the simulator writes `KILL_FAILED <name>` and nothing else happens.\n\n"
                + later +
                "To kill a process at once, the simulator writes `KILLED <process>`, and the process leaves its CPU "
                "when it is `RUNNING`, the ready queue when it is `READY`, or its wait when it is `BLOCKED`, and "
                "enters the state `KILLED`. Its finish tick is the tick of the kill (see Termination).")

    def commands(self, spec, p):
        return ["`KILL at=<tick> name=<name>` kills a process (see Killing)."]

    def workload_notes(self, spec, p):
        return ["The name of a KILL command can be any name, also one that no process has yet."]

    def events(self, spec, p):
        rows = [Event("KILLED", "process", "The process was killed."),
                Event("KILL_FAILED", "name", "A KILL command named no process that has been created, or a process that "
                                              "has terminated.")]
        if p["blocked"] == "ON_WAKE":
            rows.append(Event("KILL_PENDING", "process", "The process will be killed when its wait ends."))
        return rows

    def wake_rules(self, spec, p):
        if p["blocked"] == "NOW":
            return []
        return ["A process whose kill is pending is killed at once instead (see Killing): the simulator writes "
                "`KILLED <process>` and no `WAKE`, and the process enters the state `KILLED`."]

    def states(self, spec, p):
        return [("KILLED", "it was killed")]

    def extra_commands(self, gen, p, focus):
        out = []
        for _ in range(gen.rnd.randint(1, 3) if focus else gen.rnd.randint(0, 1)):
            tick, name, _, _ = gen.rnd.choice(gen.spawns)
            if gen.chance(0.15):
                name = name + ".1"
            at = max(0, tick + gen.rnd.randint(-2, 14))
            out.append((at, f"KILL at={at} name={name}"))
        return out
