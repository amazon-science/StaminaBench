"""Cure boost (see engine/features/cureboost.py)."""

from staminabench.benchmarks.factory_sim.features.aging import levels_text
from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

WAITS = ("CURE", "ALL")
UNTILS = ("START", "FINISH")
LEVELS = (1, 2, 3, 4)


def until_text(until: str) -> str:
    return "until it starts its next operation" if until == "START" else "until it ends its next operation"


class CureboostDef(FeatureDef):
    NAME = "cureboost"
    TITLE = "Cure boost"
    ADDED = ("A job that wakes after a wait now gets a boost, which raises its effective priority until its next "
             "operation")
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"levels": rnd.choice(LEVELS[:-1]), "waits": rnd.choice(WAITS), "until": rnd.choice(UNTILS)}

    def param_changes(self, spec, p, rnd):
        waits = "ALL" if p["waits"] == "CURE" else "CURE"
        until = "FINISH" if p["until"] == "START" else "START"
        levels = rnd.choice([v for v in LEVELS if abs(v - p["levels"]) == 1])
        if waits == "ALL":
            summary = "A job now gets a boost whenever it wakes, instead of only when it wakes at the end of a cure"
        else:
            summary = "A job now gets a boost only when it wakes at the end of a cure, instead of whenever it wakes"
        return [ParamChange("waits", waits, summary),
                ParamChange("until", until, f"A boosted job now stays boosted {until_text(until)}, instead of "
                                            f"{until_text(p['until'])}"),
                ParamChange("levels", levels, f"A boost now raises the effective priority by {levels_text(levels)}, "
                                              f"instead of {levels_text(p['levels'])}")]

    def section(self, spec, p):
        if p["waits"] == "CURE":
            become = ("A job becomes boosted when it wakes at the end of a cure: when the simulator writes `WAKE` for "
                      "it and the last `WAIT` event of the job has the reason `CURE`. It becomes boosted at its "
                      "`WAKE` event, before it goes on. A wakeup at the end of a wait for any other reason neither "
                      "boosts the job nor ends its boost.")
            if spec.has("racks") and spec.param("racks", "full") == "WAIT":
                become += (" A job that waited for a slot of the curing rack (see Curing racks) has `WAIT <job> CURE` "
                           "as its last `WAIT` event once it takes a slot, so it becomes boosted when its cure ends.")
        else:
            become = ("A job becomes boosted whenever it wakes, whatever it waited for: when the simulator writes "
                      "`WAKE` for it. It becomes boosted at its `WAKE` event, before it goes on.")
        become += (" A wait that ends without a `WAKE` event does not boost the job. A job that is already boosted "
                   "when it wakes stays boosted: boosts do not add up.")
        if spec.has("hold"):
            become += (" A job whose wait ends while it is held does not wake (see Hold), so it does not become "
                       "boosted then, nor when it is freed.")
        if p["until"] == "START":
            end = ("A boosted job stays boosted until it starts an operation: at its next `START` event, it is no "
                   "longer boosted. So a job on a machine is never boosted.")
        else:
            left = " such as when it is preempted," if spec.preempts() else ""
            end = ("A boosted job stays boosted until it ends an operation: right after its next `FINISH` event, it "
                   "is no longer boosted. It stays boosted on the machine, and also when it leaves the machine "
                   f"without a `FINISH` event,{left} until it ends an operation.")
        if spec.has("outsourcing"):
            end += (" An outsourced operation (see Outsourcing) has no `START` and no `FINISH` event, so it does not "
                    "end a boost.")
        new = "A job is not boosted when it is created."
        if spec.has("split") and spec.has("replace"):
            new += (" So neither a child of an S step (see Splitting) nor a replacement (see Replacement) is boosted "
                    "when it is created, even when the job that it comes from is boosted.")
        elif spec.has("split"):
            new += " So a child of an S step (see Splitting) is not boosted, even when its job is."
        elif spec.has("replace"):
            new += (" So a replacement (see Replacement) is not boosted when it is created, even when the job that it "
                    "replaces was boosted.")
        return (f"A job is boosted or not. {new} {become}\n\n{end}\n\nThe boost raises the effective priority of a "
                "boosted job (see Jobs), in every state.")

    def priority_rule(self, spec, p):
        return (f"Cure boost: the effective priority of a boosted job is raised by {levels_text(p['levels'])} (see "
                "Cure boost).")

    def shape_route(self, gen, p, route, focus):
        for _ in range(2 if focus else 1):
            if gen.chance(0.7 if focus else 0.3):
                route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), gen.cure())
        return route
