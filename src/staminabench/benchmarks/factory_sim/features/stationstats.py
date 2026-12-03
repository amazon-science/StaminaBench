"""Station statistics (see engine/features/stationstats.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

STARTS = ("EVENTS", "JOBS")
LONGEST = ("ANY", "RUN")

STARTS_SUMMARIES = {"EVENTS": "the `START` events on its machines",
                    "JOBS": "the different jobs that started an operation there"}
LONGEST_SUMMARIES = {"ANY": "at every moment", "RUN": "in the run steps only"}


class StationstatsDef(FeatureDef):
    NAME = "stationstats"
    TITLE = "Station statistics"
    ADDED = ("The report now has a line per station with the starts, the queue time and the longest queue of the "
             "station")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"starts": rnd.choice(STARTS), "longest": rnd.choice(LONGEST)}

    def param_changes(self, spec, p, rnd):
        starts = "JOBS" if p["starts"] == "EVENTS" else "EVENTS"
        longest = "RUN" if p["longest"] == "ANY" else "ANY"
        return [
            ParamChange("starts", starts, f"The starts of a station now count {STARTS_SUMMARIES[starts]}, instead "
                                          f"of {STARTS_SUMMARIES[p['starts']]}"),
            ParamChange("longest", longest, f"The longest queue of a station is now measured "
                                            f"{LONGEST_SUMMARIES[longest]}, instead of "
                                            f"{LONGEST_SUMMARIES[p['longest']]}"),
        ]

    def section(self, spec, p):
        if p["starts"] == "EVENTS":
            again = ("a job that is preempted and starts again, or " if spec.preempts() else "")
            starts = ("The starts of a station are the number of `START` events on its machines. A job that starts "
                      f"there several times counts each time, such as {again}a job with several operations at the "
                      "station.")
        else:
            again = ("after a preemption, " if spec.preempts() else "")
            starts = ("The starts of a station are the number of different jobs that started an operation on a "
                      f"machine of the station at least once. A job that starts there several times, {again}or for "
                      "several operations, counts once.")
            if spec.has("split") or spec.has("replace"):
                others = [w for w, name in (("the lots of a split", "split"), ("a job and its replacement",
                                                                                  "replace")) if spec.has(name)]
                starts += f" {' and '.join(others).capitalize()} are different jobs."
        queue = ("The queue time of a station is the sum, over the run steps of the run, of the number of jobs in its "
                 "queue in that run step (see Ticks). So it is the sum, over the jobs, of the ticks they waited in "
                 "that queue, and the queue times of all stations add up to the queue times of all jobs (see "
                 "Report).")
        if p["longest"] == "ANY":
            longest = ("The longest queue of a station is the largest number of jobs that its queue held at any "
                       "moment of the run, or 0 when no job ever entered it. As a queue grows only when a job enters "
                       "it, this is the largest number of jobs in the queue right after a job entered it, with its "
                       "`QUEUE` event, counting that job.")
            if spec.preempts():
                longest += (" In the dispatch step, a preempted job enters the queue before the preempting job "
                            "leaves it (see Ticks), so that the queue holds both of them at that moment.")
            if spec.has("split"):
                longest += (" When an S step makes several lots enter one queue (see Splitting), they enter one "
                            "after another, and each of them counts from its `QUEUE` event on.")
        else:
            longest = ("The longest queue of a station is the largest number of jobs in its queue in a run step, "
                       "or 0 when its queue was empty in every run step. A job that enters the queue and leaves it "
                       "before the run step of that tick does not count for it.")
        notes = []
        if spec.has("hold") and spec.param("hold", "queued") == "STAY":
            notes.append("A held job that stays in its queue (see Hold) counts in that queue as every other job of "
                         "it.")
        if spec.has("hold"):
            notes.append("A job in the state `HELD` is in no queue and does not count.")
        if spec.has("buffers"):
            notes.append("A blocked job is in no queue (see Buffers) and does not count.")
        if spec.has("outsourcing"):
            notes.append("An outsourced operation is no start of the station (see Outsourcing).")
        return "\n\n".join([starts, queue, longest] + ([" ".join(notes)] if notes else []))

    def report_lines(self, spec, p):
        return ["A line per station, in the order of the station letters: `STATION <station> <starts> <queue> "
                "<longest>`, with the starts, the queue time and the longest queue of the station (see Station "
                "statistics)."]
