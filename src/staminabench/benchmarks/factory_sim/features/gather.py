"""Gather points (see engine/features/gather.py)."""

from staminabench.benchmarks.factory_sim.engine.features.gather import POINTS
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

ORDERS = ("ARRIVAL", "PRIORITY")
LEFTOVERS = ("GO", "SCRAP")
SIZES = (2, 3)


def order_text(order: str) -> str:
    if order == "ARRIVAL":
        return "in the order in which they arrived at the gather point, whatever their urgency"
    return ("the most urgent first, and among equally urgent jobs in the order in which they arrived at the gather "
            "point")


def leftover_summary(new: str) -> str:
    if new == "SCRAP":
        return "The jobs of a disbanded group are now scrapped, instead of going on with their routes"
    return "The jobs of a disbanded group now go on with their routes, instead of being scrapped"


class GatherDef(FeatureDef):
    NAME = "gather"
    TITLE = "Gather points"
    ADDED = ("The factory now has two gather points, where jobs wait for each other in groups with the new step G")

    def sample_params(self, spec, rnd):
        return {"sizes": [rnd.choice(SIZES) for _ in POINTS], "order": rnd.choice(ORDERS),
                "leftover": rnd.choice(LEFTOVERS)}

    def param_changes(self, spec, p, rnd):
        order = "PRIORITY" if p["order"] == "ARRIVAL" else "ARRIVAL"
        leftover = "SCRAP" if p["leftover"] == "GO" else "GO"
        g = rnd.choice(POINTS)
        sizes = list(p["sizes"])
        sizes[g - 1] = 5 - sizes[g - 1]
        return [
            ParamChange("order", order, f"The jobs of a group now go on {order_text(order)}, instead of "
                                        f"{order_text(p['order'])}"),
            ParamChange("leftover", leftover, leftover_summary(leftover)),
            ParamChange("sizes", sizes, f"Gather point {g} now has a size of {sizes[g - 1]} instead of "
                                        f"{p['sizes'][g - 1]}"),
        ]

    def section(self, spec, p):
        s1, s2 = p["sizes"]
        if p["order"] == "ARRIVAL":
            order = ("The group order of the jobs of a group is the order in which they arrived at the gather point, "
                     "the earliest first, whatever their urgency.")
        else:
            handled = "go on" if p["leftover"] == "GO" else "go on or are scrapped"
            order = ("The group order of the jobs of a group puts the more urgent jobs first, and among equally "
                     "urgent jobs the one that arrived at the gather point first. The urgency of a job is that of its "
                     "effective priority at the moment of the `GATHERED` or `DISBANDED` event of its group (see Jobs), "
                     "and the tie-break of the dispatching rule plays no part. The group order is set once, at that "
                     f"event: it does not change while the jobs of the group {handled} one after another, also when "
                     "the events of one of them change the effective priority of a later one.")
        if p["leftover"] == "GO":
            disband = ("Then the jobs that waited at g go on one after another, in group order: the wait of each one "
                       "ends, so that it wakes (see Jobs), and it goes on completely, with every event that this "
                       "causes, before the next one wakes.")
        else:
            disband = ("Then the jobs that waited at g are scrapped one after another, in group order: for each one, "
                       "the simulator writes `SCRAPPED <job>`, and the job terminates in the state `SCRAPPED`, with "
                       "its whole clean-up (see Termination), before the next one is scrapped.")
        return "\n".join([
            f"The factory has two gather points, 1 and 2, where jobs wait for each other. Gather point 1 has a size "
            f"of {s1}, and gather point 2 a size of {s2}. The jobs that wait at a gather point are in the order in "
            "which they arrived there, the earliest first. When a job that waits at a gather point terminates, the "
            "other jobs there keep waiting (see Termination).",
            "",
            "When a job takes the step `G<g>` and the jobs that wait at gather point g, counting the job, are fewer "
            "than the size of g, the job waits there (see Routes). Otherwise its arrival completes a group: the "
            "simulator writes `GATHERED <job> <g>`, the group is the jobs that wait at g together with the job, which "
            "arrived last, and no job waits at g any more. Then the jobs of the group go on one after another, in "
            "group order: each job that waited at g wakes, as its wait ends (see Jobs), and the job that completed "
            "the group goes on with its route, without a wakeup. Each one goes on completely, with every event that "
            "this causes, before the next one goes on. A job of the group that has terminated before its turn is "
            "skipped.",
            "",
            order,
            "",
            "Groups that can no longer fill are disbanded. At the end of the completion step (see Ticks), the "
            "simulator makes the disband check: it checks whether every command of the workload file has taken "
            "effect, at least one job waits "
            "at a gather point, and every job that has not terminated waits at a gather point. When all three hold, "
            "gather point 1 and then gather point 2 disband their groups, each one only when jobs wait at it: the "
            "simulator writes `DISBANDED <g>`, and no job waits at g any more. " + disband + " A job that has "
            "terminated before its turn is skipped. The simulator checks the three conditions once, before any group "
            "is disbanded, so that gather point 2 disbands its group, when jobs wait at it, even though the jobs of "
            "gather point 1 no longer wait there.",
        ])

    def workload_notes(self, spec, p):
        return ["In the step `G<g>`, g is a gather point, 1 or 2."]

    def events(self, spec, p):
        events = [Event("GATHERED", "job, gather point", "The arrival of the job completed a group at the gather "
                                                         "point."),
                  Event("DISBANDED", "gather point", "The gather point disbanded the group of the jobs that wait "
                                                     "at it.")]
        if p["leftover"] == "SCRAP":
            events.append(Event("SCRAPPED", "job", "The job was scrapped."))
        return events

    def wait_reasons(self, spec, p):
        return [("GATHER", "a G step")]

    def states(self, spec, p):
        return [("SCRAPPED", "it was scrapped")] if p["leftover"] == "SCRAP" else []

    def steps(self, spec, p):
        ends = "complete or disbanded" if p["leftover"] == "GO" else "complete"
        scrapped = "" if p["leftover"] == "GO" else ", or it is scrapped when the group is disbanded"
        return ["`G<g>`: gather at gather point g (see Gather points). When the arrival of the job does not complete "
                "a group, the job waits: the simulator writes `WAIT <job> GATHER`, and the job is the last one of the "
                f"jobs that wait at g. Its wait ends when its group is {ends} (see Gather points){scrapped}."]

    def termination(self, spec, p):
        return ["The job leaves the gather point at which it waits, if it waits at one."]

    def report_lines(self, spec, p):
        return ["A line per gather point, in ascending order: `GATHER <g> <waiting> <groups>`, where waiting is the "
                "number of jobs that wait at the gather point at the end and groups is the number of `GATHERED` "
                "events for it."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["After the last machine, the simulator makes the disband check of the gather points "
                               "(see Gather points)."]}

    def shape_route(self, gen, p, route, focus):
        if not gen.chance(0.8 if focus else 0.3):
            return route
        g = gen.rnd.choice(POINTS)
        return gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"G{g}")
