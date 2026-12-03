"""WIP log (see engine/features/wiplog.py)."""

from staminabench.benchmarks.factory_sim.engine.features.wiplog import STATES
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.hold import held_places
from staminabench.benchmarks.factory_sim.texts import and_list

PERIODS = (3, 4, 5, 6)
POINTS = ("DISPATCH", "RUN")
REPEATS = ("ALWAYS", "CHANGED")
# The count of a held job that is not in the state HELD yet, by its place (see hold.held_places).
HELD_COUNTS = {"in a queue": "queued", "on a machine": "busy", "waiting": "waiting"}


def counted_states(spec):
    """The states that the WIP line counts, in order."""
    return [s for s, owner in STATES if owner is None or spec.has(owner)]


def point_summary(point: str) -> str:
    return {"DISPATCH": "right before the dispatch step", "RUN": "at the end of the run step"}[point]


class WiplogDef(FeatureDef):
    NAME = "wiplog"
    TITLE = "WIP log"
    ADDED = "The simulator now writes a `WIP` line every few ticks, with the number of jobs in each state"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS), "point": rnd.choice(POINTS), "repeat": rnd.choice(REPEATS)}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if v != p["period"]])
        point = "RUN" if p["point"] == "DISPATCH" else "DISPATCH"
        return [
            ParamChange("period", period, f"The WIP log now writes a `WIP` line every {period} ticks instead of every "
                                          f"{p['period']} ticks"),
            ParamChange("point", point, f"The WIP log now writes its line {point_summary(point)}, instead of "
                                        f"{point_summary(p['point'])}"),
            ParamChange("repeat", "CHANGED", "The WIP log now leaves out a `WIP` line whose counts are those of the "
                                             "last `WIP` line it wrote") if p["repeat"] == "ALWAYS" else
            ParamChange("repeat", "ALWAYS", "The WIP log now writes its line at every tick of its period, also when "
                                            "its counts are those of the last `WIP` line it wrote"),
        ]

    def fields(self, spec):
        return " ".join(f"<{s.lower()}>" for s in counted_states(spec)) + " <ended>"

    def section(self, spec, p):
        n = p["period"]
        if p["point"] == "DISPATCH":
            first, second = ("wakeups", "commands") if spec.wake_first else ("commands", "wakeups")
            when = (f"right before the dispatch step of tick t: after the {second} step, which comes after the "
                    f"{first} step, and after everything that happens at the end of the {second} step (see Ticks), "
                    "and before anything of the dispatch step happens, also before what the dispatch step does before "
                    "it serves the first station")
        else:
            when = ("at the end of the run step of tick t, once the jobs on machines were processed and the jobs in "
                    "queues waited for tick t (see Ticks)")
        states = counted_states(spec)
        names = and_list([f"{s.lower()} is the number of jobs in the state `{s}`" for s in states])
        repeat = ("The simulator writes the line at each of these ticks." if p["repeat"] == "ALWAYS" else
                  "The simulator writes the line at such a tick only when at least one of its counts differs from the "
                  "same count of the last `WIP` line that it wrote; it always writes the first one, at tick 0. So "
                  "when no count changed since the last `WIP` line, the tick has no `WIP` line.")
        rules = [f"At every tick t that is a multiple of {n}, such as 0, {n} and {2 * n}, the WIP log counts the jobs "
                 f"by their states, {when}. {repeat} The line is `WIP {self.fields(spec)}`, where {names}, and ended "
                 "is the number of jobs that have terminated, whatever their terminal state. Every job that has been "
                 "created counts, in exactly one of these numbers, by its state at that moment (see Jobs)."]
        others = []
        created = [what for name, what in (("split", "the children of S steps (see Splitting)"),
                                           ("replace", "the replacements (see Replacement)")) if spec.has(name)]
        if created:
            others.append(f"The jobs that the simulator creates without a RELEASE command, {and_list(created)}, are "
                          "jobs and count as any other job.")
        others.append("A job on a machine is in the state `BUSY` whether the machine processes it or not.")
        if spec.has("hold"):
            places = held_places(spec) + ["waiting"]
            states = [HELD_COUNTS[place] for place in places]
            others.append("A held job counts by its state (see Hold): it counts as held only once it is in the state "
                          f"`HELD`, and a held job that is still {and_list(places, 'or')} counts as "
                          f"{and_list(states, 'or')}.")
        if spec.has("buffers"):
            others.append("A blocked job counts as blocked, also when it holds a machine (see Buffers).")
        if spec.has("outsourcing"):
            others.append("A job whose operation is outsourced waits, so that it counts as waiting (see Outsourcing).")
        rules.append(" ".join(others))
        rules.append("The simulation does not wait for the WIP log: when it ends, no further `WIP` line is written.")
        return "\n\n".join(rules)

    def events(self, spec, p):
        fields = ", ".join([s.lower() for s in counted_states(spec)] + ["ended"])
        return [Event("WIP", fields, "The numbers of jobs in each state (see WIP log).")]

    def step_notes(self, spec, p):
        n = p["period"]
        if p["point"] == "DISPATCH":
            return {"DISPATCH": [f"Before anything else of this step, at a tick that is a multiple of {n}, the WIP log "
                                 "counts the jobs (see WIP log)."]}
        return {"RUN": [f"At the end of this step, at a tick that is a multiple of {n}, the WIP log counts the jobs "
                        "(see WIP log)."]}
