"""Late boost (see engine/features/lateboost.py)."""

from staminabench.benchmarks.factory_sim.features.aging import levels_text
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange

MODES = ("FLAT", "GROW")
LEVELS = (1, 2, 3, 4)


class LateboostDef(FeatureDef):
    NAME = "lateboost"
    TITLE = "Late boost"
    REQUIRES = ("duedates",)
    ADDED = "A job whose due date has passed is now late, and its effective priority is raised"
    CROWDS = True

    def sample_params(self, spec, rnd):
        return {"levels": rnd.choice((2, 2, 3)), "mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        n = p["levels"]
        if p["mode"] == "FLAT":
            mode = ParamChange("mode", "GROW", f"The effective priority of a late job is now raised by one level per "
                                               f"tick since its due date, up to {levels_text(n)}, instead of by "
                                               f"{levels_text(n)} at once")
        else:
            mode = ParamChange("mode", "FLAT", f"The effective priority of a late job is now raised by "
                                               f"{levels_text(n)} as soon as it is late, instead of by one level per "
                                               "tick since its due date")
        levels = rnd.choice([v for v in LEVELS if abs(v - n) == 1])
        most = "at most " if p["mode"] == "GROW" else ""
        return [mode, ParamChange("levels", levels, f"The effective priority of a late job is now raised by {most}"
                                                    f"{levels_text(levels)}, instead of {most}{levels_text(n)}")]

    def section(self, spec, p):
        late = ("A job with a due date d (see Due dates) is late from the start of tick d + 1 on: at every moment of "
                "a tick t with t > d. A job without a due date is never late. At the start of tick t, before step 1 "
                "(see Ticks), the simulator writes `LATE <job>` for every job that has been created, has not "
                "terminated and has the due date t − 1, one after another in the order in which the jobs were "
                "created. A job is late at tick d + 1 also before its `LATE` event, in the rules that act at that "
                "tick before the `LATE` events (see Ticks).")
        if spec.has("split"):
            late += (" A child of an S step that is created at tick d + 1 or later, where d is the due date that it "
                     "gets from its job (see Due dates), is late from its creation, and the simulator writes no `LATE` "
                     "for it.")
        return late + "\n\nWhile a job is late, its effective priority is raised (see Jobs), in every state."

    def priority_rule(self, spec, p):
        n = p["levels"]
        if p["mode"] == "FLAT":
            return f"Late boost: the effective priority of a late job is raised by {levels_text(n)} (see Late boost)."
        return (f"Late boost: at tick t, the effective priority of a late job with the due date d is raised by t − d "
                f"levels, but by at most {levels_text(n)} (see Late boost).")

    def events(self, spec, p):
        return [Event("LATE", "job", "The due date of the job has passed.")]

    def step_notes(self, spec, p):
        return {"START": ["Before step 1, the jobs whose due date is t − 1 write `LATE` (see Late boost)."]}
