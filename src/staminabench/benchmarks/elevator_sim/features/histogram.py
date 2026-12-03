"""Histograms (see engine/features/histogram.py)."""

from staminabench.benchmarks.elevator_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.elevator_sim.features.service import waiting_again_refs
from staminabench.benchmarks.elevator_sim.texts import and_list

FORMS = ("BUCKETS", "CUMULATIVE")
WHOS = ("DONE", "ALL")


def sample_bounds(rnd):
    a = rnd.randint(2, 4)
    b = a + rnd.randint(2, 4)
    return (a, b, b + rnd.randint(3, 6))


def who_summary(who: str) -> str:
    return {"DONE": "only the passengers in the state `DONE` at the end",
            "ALL": "every passenger, whatever its state at the end"}[who]


class HistogramDef(FeatureDef):
    NAME = "histogram"
    TITLE = "Histograms"
    ADDED = "The report now has histograms of the wait, ride and trip times of the passengers"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"bounds": sample_bounds(rnd), "form": rnd.choice(FORMS), "who": rnd.choice(WHOS)}

    def param_changes(self, spec, p, rnd):
        form = "CUMULATIVE" if p["form"] == "BUCKETS" else "BUCKETS"
        changes = [ParamChange("form", form, "The histograms now count "
                               + ("for each bound the passengers whose time is less than it, instead of the "
                                  "passengers of each bucket" if form == "CUMULATIVE" else
                                  "the passengers of each bucket, instead of the passengers whose time is less than "
                                  "each bound"))]
        if spec.has("patience"):
            who = "ALL" if p["who"] == "DONE" else "DONE"
            changes.append(ParamChange("who", who, f"The histograms now count {who_summary(who)}, instead of "
                                                   f"{who_summary(p['who'])}"))
        bounds = sample_bounds(rnd)
        if bounds != tuple(p["bounds"]):
            old = tuple(p["bounds"])
            changes.append(ParamChange("bounds", bounds, f"The bounds of the histograms are now {bounds[0]}, "
                                                         f"{bounds[1]} and {bounds[2]}, instead of {old[0]}, "
                                                         f"{old[1]} and {old[2]}"))
        return changes

    def section(self, spec, p):
        a, b, c = p["bounds"]
        if p["who"] == "DONE":
            such = "one that gave up (see Patience) or one that still waits or rides" if spec.has("patience") else (
                "one that still waits or rides")
            who = ("Only the passengers in the state `DONE` at the end of the run count; a passenger in any other "
                   f"state at the end, such as {such}, does not count.")
        else:
            who = ("Every passenger created in the run counts, whatever its state at the end, also one that still "
                   "waits or rides.")
        times = ("The wait time and the ride time of a passenger are those of its PASSENGER line (see Report), "
                 "which add up all its waits and all its rides")
        refs = waiting_again_refs(spec)
        if refs:
            times += f", also when it waited again after alighting before its destination (see {and_list(refs)})"
        times += (". Its trip time is its finish tick minus the tick of its CALL command, or, when it has not "
                  "terminated, e minus the tick of its CALL command, where e is the tick at which the simulation "
                  "ended.")
        if p["form"] == "BUCKETS":
            form = (f"Each histogram has four counts, one per bucket: the first counts the counted passengers whose "
                    f"time is from 0 to {a - 1}, the second from {a} to {b - 1}, the third from {b} to {c - 1}, and "
                    f"the fourth {c} or more, so that each counted passenger is in exactly one bucket.")
        else:
            form = (f"Each histogram has four counts: the first is the number of counted passengers whose time is "
                    f"less than {a}, the second less than {b}, the third less than {c}, and the fourth is the number "
                    "of counted passengers in all.")
        return "\n\n".join([
            "The histograms count the passengers at the end of the run: the line `WAITS` by their wait times, the "
            f"line `RIDES` by their ride times and the line `TRIPS` by their trip times, with the bounds {a}, {b} and "
            f"{c}. {who}",
            f"{times} {form}",
        ])

    def report_lines(self, spec, p):
        return ["`WAITS <n1> <n2> <n3> <n4>`, the histogram of the wait times (see Histograms).",
                "`RIDES <n1> <n2> <n3> <n4>`, the histogram of the ride times (see Histograms).",
                "`TRIPS <n1> <n2> <n3> <n4>`, the histogram of the trip times (see Histograms)."]
