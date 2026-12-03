"""Machine timeline (see engine/features/timeline.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.features.histogram import blocked_text, stop_causes, stops_text
from staminabench.benchmarks.factory_sim.texts import and_list

GAPS = ("SHOW", "HIDE")
CUTS = ("TICKS", "STARTS")
STOPPED = ("PROCESS", "HOLD")


class TimelineDef(FeatureDef):
    NAME = "timeline"
    TITLE = "Machine timeline"
    ADDED = "The report now has a timeline per machine of the jobs that it processed, tick by tick"

    def sample_params(self, spec, rnd):
        return {"gaps": rnd.choice(GAPS), "cut": rnd.choice(CUTS), "stopped": rnd.choice(STOPPED)}

    def param_changes(self, spec, p, rnd):
        changes = [
            ParamChange("gaps", "SHOW", "The machine timeline now also has gaps for the ticks in which a machine has "
                                        "no job") if p["gaps"] == "HIDE" else
            ParamChange("gaps", "HIDE", "The machine timeline now leaves out the ticks in which a machine has no job"),
            ParamChange("cut", "STARTS", "In the machine timeline, a `START` of a job now always begins a new run, "
                                         "also when the machine had that job in the tick before")
            if p["cut"] == "TICKS" else
            ParamChange("cut", "TICKS", "In the machine timeline, the consecutive ticks in which a machine had the "
                                        "same job now make one run, also across a `START` of that job"),
        ]
        if stop_causes(spec):
            changes.append(
                ParamChange("stopped", "HOLD", "In the machine timeline, a machine now has its job also in the ticks "
                                               "in which it holds the job without processing it")
                if p["stopped"] == "PROCESS" else
                ParamChange("stopped", "PROCESS", "In the machine timeline, a machine now has a job only in the ticks "
                                                  "in which it processes it"))
        return changes

    def section(self, spec, p):
        if p["stopped"] == "PROCESS":
            has = ("A machine has a job in tick t when it processed that job in the run step of tick t, so that the "
                   "work time of the job grew by 1 in it (see Ticks), and it has no job in tick t otherwise.")
            stops = stops_text(spec)
            if stops:
                has += f" {stops} In such a tick the machine has no job."
        else:
            causes = stop_causes(spec)
            such = f", such as {and_list(causes, 'or')}" if causes else ""
            has = ("A machine has a job in tick t when that job was on the machine during the run step of tick t, "
                   f"whether the machine processed it in that run step or not{such}, and it has no job in tick t "
                   "when it held no job in that run step.")
        blocked = blocked_text(spec, "a machine has no job in a tick in which only a blocked job holds it")
        if blocked:
            has += f" {blocked}"
        if p["cut"] == "TICKS":
            run = ("A run of a job is a longest stretch of consecutive ticks in which the machine has that job. A job "
                   "that the machine has in consecutive ticks makes one run, also when it left the machine and started "
                   "on it again between these ticks.")
        else:
            run = ("A run of a job is a longest stretch of consecutive ticks in which the machine has that job, "
                   "without a `START` of that job on the machine in it after its first tick. So when the machine has "
                   "the same "
                   "job in ticks t − 1 and t, both ticks are in one run unless the job has a `START` event on the "
                   "machine at tick t, such as when it ended its operation on the machine in the completion step of "
                   "tick t and started its next operation on the same machine in the dispatch step: then tick t "
                   "begins a new run.")
        if p["gaps"] == "SHOW":
            gaps = ("A gap is a longest stretch of consecutive ticks in which the machine has no job. Every tick of "
                    "the timeline is in exactly one run or gap. A run is written `<job>:<first>-<last>`, with its job, "
                    "its "
                    "first tick and its last tick, also when they are the same tick, and a gap is written "
                    "`-:<first>-<last>` in the same way.")
        else:
            gaps = ("The ticks in which the machine has no job are in no run and are not written, so that a job that "
                    "the machine has before and after such ticks has two runs. A run is written "
                    "`<job>:<first>-<last>`, with its job, its first tick and its last tick, also when they are the "
                    "same tick.")
        example = "kor:0-2 -:3-4 kor:5-5" if p["gaps"] == "SHOW" else "kor:0-2 kor:5-5"
        runs = "kor:0-3" if p["cut"] == "TICKS" else "kor:0-1 kor:2-3"
        tail = " -:4-6" if p["gaps"] == "SHOW" else ""
        return "\n\n".join([
            "The timeline of a machine tells which job the machine had in each tick of the run. The ticks of the run "
            "are the ticks from 0 to e − 1, where e is the tick at which the simulation ended. " + has,
            f"The timeline is cut into runs, in tick order. {run} {gaps}",
            "For example, a machine that has kor in ticks 0 to 2, no job in ticks 3 and 4 and kor in tick 5 has the "
            f"timeline `{example}`. A machine that has kor in ticks 0 to 3 and no job in ticks 4 to 6, where kor "
            f"has a `START` event on it at tick 2, has the timeline `{runs}{tail}`.",
        ])

    def report_lines(self, spec, p):
        none = (" A machine without runs has the line `TIMELINE <machine>`, with nothing after the machine."
                if p["gaps"] == "HIDE" else "")
        items = "runs" if p["gaps"] == "HIDE" else "runs and gaps"
        return [f"A line per machine, in machine order: `TIMELINE <machine> <runs>`, where runs are the {items} of "
                f"the timeline of the machine (see Machine timeline), in tick order and separated by single "
                f"spaces.{none}"]

    def shape_route(self, gen, p, route, focus):
        """In focus, an operation right after an operation of the same station, so that a job often starts again on
        the machine that it just left."""
        if focus and gen.chance(0.6):
            ops = gen.op_positions(route)
            i = gen.rnd.choice(ops)
            route = route[:i + 1] + [gen.operation(route[i][0])] + route[i + 1:]
        return route
