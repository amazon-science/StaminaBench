"""Queue histogram (see engine/features/histogram.py). Also the text helpers of the observability features of batch
O2 on the run steps in which a machine holds a job without processing it."""

from typing import List

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.hold import held_places
from staminabench.benchmarks.factory_sim.texts import and_list

COUNTS = ("QUEUE", "LOAD")
FORMS = ("FULL", "SPARSE")


def stop_causes(spec) -> List[str]:
    """The cases, for the features that are on, in which a machine holds a job in a run step but does not process
    it, in registry order."""
    causes = []
    if spec.has("setups"):
        causes.append("in a run step of a setup (see Setups)")
    if spec.has("breakdowns") and spec.param("breakdowns", "mode") == "STAY":
        causes.append("in a run step in which the machine is down (see Breakdowns)")
    if spec.has("shifts") and spec.param("shifts", "mode") == "STOP":
        causes.append("in the run step of a break tick (see Shifts)")
    if spec.has("warmup"):
        causes.append("in a run step of a warmup (see Warmup)")
    return causes


def stops_text(spec) -> str:
    """A sentence on the run steps in which a machine holds a job without processing it, or '' when none can."""
    causes = stop_causes(spec)
    if not causes:
        return ""
    return ("A machine that holds a job does not process it in every run step: it does not process it "
            f"{and_list(causes, 'or')}, so that the work time of the job does not grow in such a run step.")


def blocked_text(spec, so: str) -> str:
    """A sentence on blocked jobs, which are in no queue and on no machine, with its consequence `so`, or '' without
    buffers."""
    if not spec.has("buffers"):
        return ""
    return f"A blocked job is in no queue and on no machine, also when it holds a machine (see Buffers), so that {so}."


def summary(count: str) -> str:
    return {"QUEUE": "the length of the queue of each station",
            "LOAD": "the load of each station, its queue and the jobs on its machines"}[count]


def form_summary(form: str) -> str:
    return {"FULL": "the counts of every length from 0 to the largest one",
            "SPARSE": "only the lengths whose count is not 0, each with its count"}[form]


class HistogramDef(FeatureDef):
    NAME = "histogram"
    TITLE = "Queue histogram"
    ADDED = "The report now has a histogram per station that counts the ticks by the number of jobs at the station"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(COUNTS), "form": rnd.choice(FORMS)}

    def param_changes(self, spec, p, rnd):
        count = "LOAD" if p["count"] == "QUEUE" else "QUEUE"
        form = "SPARSE" if p["form"] == "FULL" else "FULL"
        return [
            ParamChange("count", count, f"The queue histogram now counts the ticks by {summary(count)}, instead of "
                                        f"by {summary(p['count'])}"),
            ParamChange("form", form, f"The queue histogram of a station now lists {form_summary(form)}, instead of "
                                      f"{form_summary(p['form'])}"),
        ]

    def section(self, spec, p):
        queued = ("the number of jobs in its queue during the run step of tick t, the jobs in the state `QUEUED` at "
                  "the station, which are the jobs whose queue time grows in that run step (see Ticks)")
        if p["count"] == "QUEUE":
            length = f"The length of a station in tick t is {queued}."
        else:
            stops = stop_causes(spec)
            such = f", such as {and_list(stops, 'or')}" if stops else ""
            length = (f"The length of a station in tick t is its load: {queued}, plus the number of jobs on the "
                      "machines of the station during that run step. A job on a machine counts whether the machine "
                      f"processes it in that run step or not{such}. A machine that holds no job adds nothing.")
        others = []
        if spec.has("hold"):
            machines = p["count"] == "LOAD"
            places = held_places(spec, machines)
            nowhere = "in no queue and on no machine" if machines else "in no queue"
            others.append(f"A held job counts as any other job while it is {and_list(places, 'or')} (see Hold), and a "
                          f"job in the state `HELD` is {nowhere}." if places else
                          f"A job in the state `HELD` is {nowhere} (see Hold), so that it does not count.")
        blocked = blocked_text(spec, "it does not count")
        if blocked:
            others.append(blocked)
        if spec.has("cadence") or spec.has("conwip"):
            lists = ([] if not spec.has("cadence") else ["the release queue (see Cadence)"]) + (
                [] if not spec.has("conwip") else ["the waitlist (see WIP limit)"])
            others.append(f"Only the queues of the stations count: {and_list(lists)} "
                          f"{'is not a queue' if len(lists) == 1 else 'are not queues'} of a station.")
        if p["form"] == "FULL":
            form = ("The histogram of a station is written as the counts of every length from 0 to the largest "
                    "length of the station over the ticks of the run, in ascending order of length, also the counts "
                    "that are 0. For example, a station whose length was 0 in 4 ticks, 1 in no tick and 2 in 3 "
                    "ticks has the histogram `4 0 3`, and a station whose length was 0 in each of the 7 ticks of "
                    "the run has the histogram `7`.")
        else:
            form = ("The histogram of a station is written as the lengths whose count is not 0, in ascending order "
                    "of length, each one as `<length>:<count>`. For example, a station whose length was 0 in 4 "
                    "ticks, 1 in no tick and 2 in 3 ticks has the histogram `0:4 2:3`.")
        return "\n\n".join([
            "The queue histogram of a station counts the ticks of the run by the length of the station in their run "
            f"step. {length}" + ("" if not others else " " + " ".join(others)),
            "The ticks of the run are the ticks from 0 to e − 1, where e is the tick at which the simulation ended, "
            "so that the run step of each of them happened. The count of a length k at a station is the number of "
            f"ticks of the run in which the length of the station was k. {form}",
        ])

    def report_lines(self, spec, p):
        return ["A line per station, in the order of the station letters: `HISTOGRAM <station> <histogram>`, where "
                "histogram is the queue histogram of the station (see Queue histogram), its items separated by single "
                "spaces."]
