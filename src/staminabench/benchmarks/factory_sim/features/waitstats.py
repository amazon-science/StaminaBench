"""Wait statistics (see engine/features/waitstats.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list, quoted

COUNTS = ("EVENTS", "JOBS")
TICKS = ("TOTAL", "LONGEST")

COUNT_SUMMARIES = {"EVENTS": "the number of `WAIT` events with the reason",
                   "JOBS": "the number of different jobs with a `WAIT` event with the reason"}
TICK_SUMMARIES = {"TOTAL": "the run steps of all the waits with the reason, summed",
                  "LONGEST": "the run steps of the longest wait with the reason"}


class WaitstatsDef(FeatureDef):
    NAME = "waitstats"
    TITLE = "Wait statistics"
    ADDED = "The report now has a line per wait reason with the number of waits with that reason and their ticks"

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS), "ticks": rnd.choice(TICKS)}

    def param_changes(self, spec, p, rnd):
        count = "JOBS" if p["count"] == "EVENTS" else "EVENTS"
        ticks = "LONGEST" if p["ticks"] == "TOTAL" else "TOTAL"
        return [
            ParamChange("count", count, f"The count of a `WAITS` line is now {COUNT_SUMMARIES[count]}, instead of "
                                        f"{COUNT_SUMMARIES[p['count']]}"),
            ParamChange("ticks", ticks, f"The ticks of a `WAITS` line are now {TICK_SUMMARIES[ticks]}, instead of "
                                        f"{TICK_SUMMARIES[p['ticks']]}"),
        ]

    def section(self, spec, p):
        waits = ("Every `WAIT <job> <reason>` event (see Output) begins a wait of the job with that reason, whichever "
                 "section's rule writes the event. In the run step of every tick t (see Ticks), every job that is in "
                 "the state `WAITING` in that run step waits for tick t: the tick counts as a run step of the wait "
                 "of its latest `WAIT` event, the last `WAIT` event of the job written before that run step. So the "
                 "run steps of a wait are the run steps from its `WAIT` event on in which the job is in the state "
                 "`WAITING`, until the job writes its next `WAIT` event, if any. For example, a job that writes "
                 "`WAIT <job> CURE` at tick 5 and wakes at tick 8 has a wait with 3 run steps, those of ticks 5, 6 "
                 "and 7. A wait that ends before the run step of the tick of its `WAIT` event has no run steps. The "
                 "last tick of the simulation has no run "
                 "step (see Ticks), so that a wait that has not ended at the end counts the run steps of the ticks "
                 "before it.")
        again = []
        if spec.has("racks") and spec.param("racks", "full") == "WAIT":
            again.append("So a job whose wait for a slot of the curing rack becomes its cure has two waits, one for "
                         "its `WAIT <job> RACK` event and one for its `WAIT <job> CURE` event (see Curing racks).")
        if spec.has("transport"):
            again.append(f"{'So' if not again else 'So does'} a job whose wait for a vehicle becomes the wait for "
                         f"its move{' has two waits, one' if not again else ', with one wait'} for its `WAIT <job> "
                         "VEHICLE` event and one for its `WAIT <job> MOVE` event (see Transport).")
        if again:
            waits += " " + " ".join(["A job that writes a `WAIT` event while it waits begins a new wait there, with "
                                     "the new reason, and its earlier wait gets no more run steps."] + again)
        others = [s for name, s in (("hold", "HELD"), ("buffers", "BLOCKED"), ("cadence", "DEFERRED"),
                                    ("conwip", "WAITLISTED")) if spec.has(name)]
        if others:
            waits += (f" A job in the state {and_list(quoted(others), 'or')} is not in the state `WAITING`, so that "
                      "its run steps in that state count for no wait.")
        if spec.has("hold"):
            waits += (" A held job that waits (see Hold) stays in the state `WAITING` until its wait ends, and its "
                      "wait gets run steps until then.")
        if p["count"] == "EVENTS":
            count = ("The count of a reason is the number of `WAIT` events with that reason: a job with several "
                     "`WAIT` events with the reason counts each of them.")
        else:
            count = ("The count of a reason is the number of different jobs that have at least one `WAIT` event with "
                     "that reason: a job with several `WAIT` events with the reason counts once.")
            lots = [w for name, w in (("split", "the lots of a split"), ("replace", "a job and its replacement"))
                    if spec.has(name)]
            if lots:
                count += f" {' and '.join(lots).capitalize()} are different jobs."
        if p["ticks"] == "TOTAL":
            ticks = ("The ticks of a reason are the sum of the run steps of all the waits with that reason: the "
                     "number of pairs of a run step and a job in the state `WAITING` in it whose latest `WAIT` event "
                     "has that reason.")
        else:
            ticks = ("The ticks of a reason are the run steps of the longest wait with that reason: the largest "
                     "number of run steps of one of its waits, or 0 when none of its waits has a run step.")
        lines = ("The report has a line `WAITS <reason> <count> <ticks>` for each reason that at least one `WAIT` "
                 "event of the run has, also one written at the last tick, and no line for another reason. These "
                 "lines come in alphabetical order of their reasons: two reasons are compared character by character "
                 "from their first characters on, by the codes of the characters in ASCII, and a word that is the "
                 "beginning of a longer word comes before it, so that `CURE` comes before `MOVE`.")
        return "\n\n".join([waits, " ".join([lines, count, ticks])])

    def report_lines(self, spec, p):
        return ["A line per reason of the `WAIT` events of the run, in alphabetical order of the reasons: `WAITS "
                "<reason> <count> <ticks>` (see Wait statistics)."]

    def shape_route(self, gen, p, route, focus):
        """In focus, a cure after an operation, so that jobs wait often and some wait twice."""
        if focus and gen.chance(0.6):
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), gen.cure())
        return route
