"""Job paths (see engine/features/jobpath.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

UNITS = ("MACHINE", "STATION")
REPEATS = ("ALL", "ONCE")

UNIT_SUMMARIES = {"MACHINE": "the machines of its `START` events", "STATION": "the stations of its `START` events"}


class JobpathDef(FeatureDef):
    NAME = "jobpath"
    TITLE = "Job paths"
    ADDED = "JOB lines now give the path of each job, the machines or stations at which it started its operations"

    def sample_params(self, spec, rnd):
        return {"unit": rnd.choice(UNITS), "repeats": rnd.choice(REPEATS)}

    def param_changes(self, spec, p, rnd):
        unit = "STATION" if p["unit"] == "MACHINE" else "MACHINE"
        if p["repeats"] == "ALL":
            repeats = ParamChange("repeats", "ONCE", "The path of a job now leaves out an item that is the same as "
                                                     "the item right before it")
        else:
            repeats = ParamChange("repeats", "ALL", "The path of a job now has every item, also one that is the "
                                                    "same as the item right before it")
        return [ParamChange("unit", unit, f"The path of a job now lists {UNIT_SUMMARIES[unit]}, instead of "
                                          f"{UNIT_SUMMARIES[p['unit']]}"), repeats]

    def section(self, spec, p):
        if p["unit"] == "MACHINE":
            items = ("The path of a job lists the machines on which it started operations: it has one item for each "
                     "`START <job> <machine>` event of the job, the name of the machine of the event, such as `A1`, "
                     "in the order of the events.")
        else:
            items = ("The path of a job lists the stations at which it started operations: it has one item for each "
                     "`START <job> <machine>` event of the job, the letter of the station of the machine of the "
                     "event, such as `A` for `A1`, in the order of the events.")
        again = []
        if spec.preempts():
            again.append("a job that was preempted")
        if spec.has("recall"):
            again.append("a job that was recalled (see Recall)")
        if spec.has("breakdowns") and spec.param("breakdowns", "mode") != "STAY":
            again.append("a job whose machine broke down (see Breakdowns)")
        if again:
            items += (" Every `START` event of the job counts, also one with which it starts again an operation that "
                      f"it left before it ended, such as {and_list(again, 'or')}.")
        else:
            items += " Every `START` event of the job counts."
        if spec.has("outsourcing"):
            items += " An outsourced operation has no `START` event and adds no item (see Outsourcing)."
        if p["unit"] == "MACHINE":
            example, all_items, once = "A1, A1, B1 and A1", "`A1+A1+B1+A1`", "`A1+B1+A1`"
        else:
            example, all_items, once = "A1, A1, B1 and A1", "`A+A+B+A`", "`A+B+A`"
        if p["repeats"] == "ALL":
            repeats = (f"Every item is written, also one that is the same as the item right before it. For example, "
                       f"a job whose `START` events are on the machines {example}, in this order, has the path "
                       f"{all_items}.")
        else:
            repeats = (f"An item that is the same as the item right before it is left out, so that a run of equal "
                       f"items is written once. For example, a job whose `START` events are on the machines "
                       f"{example}, in this order, has the path {once}.")
        written = ("The path is written as its items, in order, joined by `+` without spaces, or as `-` when the job "
                   "has no `START` event.")
        new = []
        if spec.has("split"):
            new.append("A child of an S step is a new job, whose path starts empty: the `START` events of its job "
                       "before the S step are not in it (see Splitting).")
        if spec.has("join"):
            new.append("A lot that merges keeps its path, and the lot that goes on gets nothing of the paths of the "
                       "merged lots (see Joining).")
        if spec.has("replace"):
            new.append("A replacement is a new job, whose path starts empty (see Replacement).")
        return "\n\n".join([items, " ".join([repeats, written] + new)])

    def job_fields(self, spec, p):
        return ["path is the path of the job at the end (see Job paths)"]

    def shape_route(self, gen, p, route, focus):
        """In focus, a second operation at the station of an operation, right after it, so that a path can repeat an
        item."""
        if focus and gen.chance(0.6):
            pos = gen.rnd.choice(gen.op_positions(route))
            route = route[:pos + 1] + [gen.operation(route[pos][0])] + route[pos + 1:]
        return route
