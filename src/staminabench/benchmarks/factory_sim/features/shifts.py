"""Shifts (see engine/features/shifts.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

PERIODS = (8, 9, 10, 11, 12)
BREAKS = (1, 2, 3)
MODES = ("STOP", "GO")  # whether the jobs on machines are processed during a break


def ticks_range(first: int, last: int) -> str:
    if first == last:
        return f"tick {first}"
    return f"ticks {first} and {last}" if last == first + 1 else f"ticks {first} to {last}"


def last_text(brk: int) -> str:
    return "The last tick" if brk == 1 else f"The last {brk} ticks"


class ShiftsDef(FeatureDef):
    NAME = "shifts"
    TITLE = "Shifts"
    ADDED = "The factory now works in shifts: the last ticks of every period are a break, in which no job starts"

    def sample_params(self, spec, rnd):
        return {"period": rnd.choice(PERIODS), "brk": rnd.choice(BREAKS), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        period = rnd.choice([v for v in PERIODS if v != p["period"]])
        brk = rnd.choice([v for v in BREAKS if v != p["brk"]])
        return [
            ParamChange("period", period, f"A period of the shifts now has {period} ticks instead of {p['period']}"),
            ParamChange("brk", brk, f"A break now takes {last_text(brk).lower()} of every period instead of "
                                    f"{last_text(p['brk']).lower()}"),
            ParamChange("mode", "GO" if p["mode"] == "STOP" else "STOP",
                        "The jobs on machines are now processed during a break" if p["mode"] == "STOP" else
                        "The jobs on machines are now not processed during a break"),
        ]

    def section(self, spec, p):
        period, brk = p["period"], p["brk"]
        first = period - brk
        parts = [
            f"The factory works in periods of {period} ticks, counted from tick 0: ticks 0 to {period - 1} are the "
            f"first period, ticks {period} to {2 * period - 1} the second one, and so on. "
            f"{last_text(brk)} of every period {'is' if brk == 1 else 'are'} a break: tick t is a break tick when t "
            f"mod {period}, the remainder of t divided by {period}, is at least {first}. For example, "
            f"{ticks_range(first, period - 1)} and {ticks_range(period + first, 2 * period - 1)} are break ticks.",
            "At the start of the first tick of every break, before the completion step, the simulator writes "
            "`BREAK_START`. At the start of the first tick after every break, before the completion step, it writes "
            "`BREAK_END`. These events are written at every such tick, also at the tick at which the simulation "
            "ends, and they do not keep the simulation going: the end check does not wait for a break.",
            "In the dispatch step of a break tick, no job starts its operation: no machine counts as idle, so that no "
            "job starts on a machine that holds no job"
            + (", and no job preempts a job on a machine." if spec.preempts() else ".") + " " + self.run_text(spec, p)
            + " The other steps of a break tick happen as in any other tick: jobs end their operations in the "
            "completion step, waits end, commands take effect, and the jobs in queues wait, so that their queue "
            "time grows.",
        ]
        if spec.has("maintenance"):
            parts.append("A break does not stop maintenance: maintenances begin and end in break ticks as in any "
                         "other tick (see Maintenance).")
        return "\n\n".join(parts)

    def run_text(self, spec, p):
        if p["mode"] == "GO":
            return "In the run step of a break tick, the jobs on machines are processed as in any other tick."
        text = ("In the run step of a break tick, the jobs on machines are not processed: their ticks left, their "
                "work time and the busy time of their machines stay as they are.")
        if spec.has("setups"):
            text += (" A break does not stop a setup: in a run step of a break tick in which the setup of a machine "
                     "is not done, the machine is set up as the Setups section says.")
        return text

    def events(self, spec, p):
        return [Event("BREAK_START", "no fields", "A break began (see Shifts)."),
                Event("BREAK_END", "no fields", "A break ended (see Shifts).")]

    def step_notes(self, spec, p):
        notes = {
            "START": ["At the first tick of a break or the first tick after one, the simulator writes `BREAK_START` "
                      "or `BREAK_END` before step 1 (see Shifts)."],
            "DISPATCH": ["In a break tick, no machine counts as idle in this step, and no job starts in this step (see "
                         "Shifts)."],
        }
        if p["mode"] == "STOP":
            notes["RUN"] = ["In a break tick, the jobs on machines are not processed (see Shifts)."]
        return notes
