"""Quota (see engine/features/quota.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list, ticks_text

QUOTAS = (2, 3, 4)
WINDOWS = (6, 7, 8, 9, 10)
MODES = ("ALL", "NEW")  # every START counts, or only the first START of an operation since the job moved for it

MODE_SUMMARIES = {
    "ALL": ("Every `START` event at a station now counts toward its quota, instead of only the first `START` event "
            "of a job since it moved to the station for its operation"),
    "NEW": ("Only the first `START` event of a job since it moved to the station for its operation now counts toward "
            "the quota of the station, instead of every `START` event at the station"),
}


def restarts(spec) -> list:
    """The ways, for the features of `spec`, in which a job leaves its machine before it ended its operation and
    enters the queue of the station again without a new move, as noun phrases."""
    phrases = []
    if spec.preempts():
        phrases.append("a preempted job")
    if spec.has("recall"):
        phrases.append("a recalled job (see Recall)")
    if spec.has("breakdowns") and spec.param("breakdowns", "mode") != "STAY":
        phrases.append("a job whose machine broke down (see Breakdowns)")
    if spec.has("hold") and spec.param("hold", "busy") == "LEAVE":
        phrases.append("a job that left its machine as it was held, once it is freed (see Hold)")
    return phrases


class QuotaDef(FeatureDef):
    NAME = "quota"
    TITLE = "Start quotas"
    ADDED = "Each station can now start only a limited number of operations in each window of ticks"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"q": rnd.choice(QUOTAS), "w": rnd.choice(WINDOWS), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        q = rnd.choice([v for v in QUOTAS if v != p["q"]])
        w = rnd.choice([v for v in WINDOWS if v != p["w"]])
        mode = "NEW" if p["mode"] == "ALL" else "ALL"
        changes = [
            ParamChange("q", q, f"A station can now start at most {q} operations in each window instead of "
                                f"{p['q']}"),
            ParamChange("w", w, f"The windows of the start quotas now have {ticks_text(w)} instead of "
                                f"{ticks_text(p['w'])}"),
        ]
        if restarts(spec):  # the modes differ only for a job that starts its operation again
            changes.append(ParamChange("mode", mode, MODE_SUMMARIES[mode]))
        return changes

    def section(self, spec, p):
        q, w = p["q"], p["w"]
        parts = [
            f"Each station starts at most {q} operations in each window of {w} ticks. The windows are counted from "
            f"tick 0: ticks 0 to {w - 1} are the first window, ticks {w} to {2 * w - 1} the second one, and so on, "
            f"so that tick t is in the window ⌊t / {w}⌋, counted from 0.",
            self.count_text(spec, p),
            "When a `START` event makes the count of its station in the window reach "
            f"{q}, the simulator writes `QUOTA <station>` {self.after_text(spec)}. The station has then "
            "reached its quota for the rest of the window: in the rest of that dispatch step and in the dispatch "
            "steps of the later ticks of the window, no machine of the station counts as idle, so that no job "
            "starts on a machine of the station that holds no job"
            + (", and no job preempts a job on a machine of the station, whatever rule would allow it."
               if spec.preempts() else ".")
            + " At the first tick of the next window, the count of the station is 0 again, and the station starts "
            "jobs again. The quota changes nothing else: the jobs on the machines of the station are processed and "
            "end their operations as usual, and jobs enter its queue as usual.",
        ]
        meetings = self.meetings_text(spec)
        if meetings:
            parts.append(meetings)
        return "\n\n".join(parts)

    def count_text(self, spec, p):
        if p["mode"] == "ALL":
            text = ("The count of a station in a window is the number of `START` events on the machines of the "
                    "station at the ticks of that window. Every `START` event counts, also that of a job that starts "
                    "its operation again after it left its machine before it ended the operation")
            cases = restarts(spec)
            return text + (f", such as {and_list(cases, 'or')}." if cases else ".")
        text = ("The count of a station in a window is the number of counted `START` events on the machines of the "
                "station at the ticks of that window. A `START` event of a job is counted when it is the first "
                "`START` event of the job since the job last moved to the station of an operation (see Routes), "
                "whatever happened to the job in between; the later `START` events of the job before its next move "
                "are not counted. So a job that left its machine before it ended its operation and entered the "
                "queue of the station again without a new move")
        cases = restarts(spec)
        text += f", such as {and_list(cases, 'or')}," if cases else ""
        return text + (" is not counted when it starts again. A job that moves to the station of an operation "
                       "again, also for an operation that it started there before, is counted at its next `START` "
                       "event.")

    def after_text(self, spec):
        """Where `QUOTA` comes among the events that other features write at a START, after the START event."""
        events = [f"`{e}`" for e, name in (("SETUP", "setups"), ("WARMUP", "warmup")) if spec.has(name)]
        admits = spec.has("conwip") and spec.param("conwip", "free") == "LAST"
        if not events and not admits:
            return "right after the `START` event"
        text = "right after the events of that start: after the `START` event"
        if events:
            text += f", after the {and_list(events)} events of that start, if any"
        if admits:
            text += (", and after the events of the waitlisted jobs that are admitted at that start, if any (see WIP "
                     "limit)")
        return text

    def meetings_text(self, spec):
        sentences = []
        if spec.has("pause"):
            sentences.append("A paused station starts no job (see Pause), so its count does not grow while it is "
                             "paused.")
        if spec.has("recall"):
            sentences.append("A machine of a station that has reached its quota takes no job, also when its job was "
                             "recalled (see Recall).")
        if spec.has("kanban"):
            sentences.append("For the kanban limit, a machine of a station that has reached its quota that holds no "
                             "job counts as a machine that holds no job, as any other (see Kanban).")
        if spec.has("reserve"):
            sentences.append("For the reserve, in its rules and in the `RESERVE` line of the report, a machine of a "
                             "station that has reached its quota does not count as idle (see Reserve).")
        return " ".join(sentences)

    def events(self, spec, p):
        return [Event("QUOTA", "station", "The station reached its quota of starts for the window (see Start quotas).")]

    def step_notes(self, spec, p):
        preempt = ", and no job preempts a job on its machines" if spec.preempts() else ""
        return {"DISPATCH": [f"A station that has reached its quota starts no job: its machines do not count as idle "
                             f"in this step{preempt} (see Start quotas)."]}

    def report_lines(self, spec, p):
        every = ", which is every `START` event at the station" if p["mode"] == "ALL" else ""
        return ["A line per station, in the order of the station letters: `QUOTAS <station> <reached> <counted>`, "
                "where reached is the number of `QUOTA` events for the station, the number of windows in which it "
                "reached its quota, and counted is the number of `START` events at the station that counted toward "
                f"its quota over the run{every}."]
