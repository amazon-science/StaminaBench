"""Tooling (see engine/features/tooling.py)."""

from staminabench.benchmarks.factory_sim.engine.features.tooling import TOOLS
from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list, ticks_text

BLOCKED = ("SKIP", "BLOCK")
CLEANS = (0, 1, 2)


def clean_text(c: int) -> str:
    return "no cleaning" if c == 0 else f"{ticks_text(c)} of cleaning"


def leaving_text(spec) -> str:
    """The ways in which a job can leave its machine, for the sentences on what it gives back then."""
    ways = (["when it ends its operation"] + (["when it is preempted"] if spec.preempts() else [])
            + (["when it is cancelled"] if spec.has("cancel") else []))
    return "for any reason, such as " + and_list(ways, "or")


class ToolingDef(FeatureDef):
    NAME = "tooling"
    TITLE = "Tooling"
    ADDED = ("Operations can now need one of three tools, given by the new step T, and a job cannot start while its "
             "tool is not free")
    RESTRICTS_MACHINES = True

    def sample_params(self, spec, rnd):
        return {"blocked": rnd.choice(BLOCKED), "clean": rnd.choice(CLEANS)}

    def param_changes(self, spec, p, rnd):
        if p["blocked"] == "SKIP":
            blocked = ParamChange("blocked", "BLOCK", "A station whose first job in rule order cannot start because of "
                                                      "its tool now starts no job until that job can, instead of "
                                                      "skipping it")
        else:
            blocked = ParamChange("blocked", "SKIP", "A station whose first job in rule order cannot start because of "
                                                     "its tool now skips it and starts the next job that can start, "
                                                     "instead of starting no job")
        clean = rnd.choice([c for c in CLEANS if c != p["clean"]])
        return [blocked, ParamChange("clean", clean, f"A returned tool now needs {clean_text(clean)} before a job can "
                                                     f"take it again, instead of {clean_text(p['clean'])}")]

    def section(self, spec, p):
        c = p["clean"]
        setup = ", also while the machine is set up for it (see Setups)" if spec.has("setups") else ""
        if c == 0:
            free = "A tool that no job holds is free."
        else:
            free = (f"A returned tool is cleaned for {ticks_text(c)}: a tool returned at tick r is free again from "
                    f"tick r + {c} on, and no job can take it before. A tool that no job holds and that is not being "
                    "cleaned is free; at tick 0 every tool is free.")
        if p["blocked"] == "SKIP":
            blocked = ("The station skips such a job: the first job of the queue in rule order that can start starts "
                       "instead (see Ticks), and the skipped job keeps its place in the queue.")
        else:
            blocked = ("Such a job also blocks its queue: while the first job of the queue of a station in rule order "
                       "needs a tool that is not free, no job of that queue can start, not even one whose tool is free "
                       "or that needs no tool. This holds also when another rule keeps that first job from starting as "
                       "well: the queue is blocked whenever the tool of its first job is not free.")
        reroute = ""
        if spec.has("reroute"):
            reroute = (" A REROUTE command (see Rerouting) keeps every step of the route before the next operation of "
                       "the job. So when the new route replaces the next operation and the step right before that "
                       "operation is `T<k>`, that step stays, right before the first operation of the new route, which "
                       "then needs tool k.")
            if spec.param("reroute", "mode") == "AFTER":
                reroute += (" When the new route replaces only the steps after the operation of a job on a machine, a "
                            "step `T<k>` right after that operation is one of them, so that the first operation of the "
                            "new route needs no tool.")
        text = ("The factory has three tools, 1, 2 and 3, one of each. An operation needs tool k when the step right "
                "before it in the route of the job is `T<k>` (see Routes); every other operation needs no tool."
                f"{reroute} A job needs the tool of its operation while it is in a queue or on a machine for that "
                "operation.\n\n"
                "A tool is held by a job or not. A job whose operation needs a tool takes the tool when it starts the "
                f"operation on a machine, at its `START` event, and holds it while it is on the machine{setup}. It "
                f"returns the tool when it leaves the machine, {leaving_text(spec)}. {free}\n\n"
                "In the dispatch step, a job whose operation needs a tool that is not free cannot start on any "
                f"machine. {blocked}")
        if spec.preempts():
            if c == 0:
                text += ("\n\nA job whose tool is not free can preempt only the job that holds its tool. When the "
                         "first job of the queue of a station in rule order needs a tool that a job on a machine of "
                         "that station holds, the rule of preemption (see Dispatching rule) leaves out every other job "
                         "on a machine of the station; when the holder of its tool is on a machine of another "
                         "station, it preempts no job. When it preempts the holder, the holder returns the tool as it "
                         "leaves the machine, and the preempting job takes the tool at its `START`.")
            else:
                text += ("\n\nA job whose tool is not free preempts no job, not even the job that holds its tool, "
                         "because a returned tool is cleaned before a job can take it.")
            text += " The tools do not limit the preemption by a job whose tool is free or that needs no tool."
        return text

    def workload_notes(self, spec, p):
        return ["In the step `T<k>`, k is a tool, 1, 2 or 3."]

    def steps(self, spec, p):
        return ["`T<k>`: the operation right after this step needs tool k (see Tooling). The step does nothing else, "
                "and the job goes on with its route at once."]

    def report_lines(self, spec, p):
        return ["A line per tool, in ascending order: `TOOL <k> <uses> <held>`, where uses is the number of `START` "
                "events of operations that needed the tool and held is the number of run steps during which a job "
                "held it."]

    def shape_route(self, gen, p, route, focus):
        """Tools before some operations; in focus, more of them and mostly tool 1, so that jobs contend for it."""
        for _ in range(2 if focus else 1):
            if not gen.chance(0.85 if focus else 0.45):
                continue
            k = gen.rnd.choice((1, 1, 2, 3)) if focus else gen.rnd.choice(TOOLS)
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), f"T{k}")
        return route
