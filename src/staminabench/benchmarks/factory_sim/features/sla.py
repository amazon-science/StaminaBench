"""Service level (see engine/features/sla.py)."""

from staminabench.benchmarks.factory_sim.engine.core_names import FEATURE_TERMINALS
from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list, quoted, ticks_text

GRACES = (0, 1, 2)
OTHERS = ("OPEN", "MISSED")


def other_terminals(spec):
    """The terminal states other than DONE that the features that are on add, in the order of the Jobs section."""
    from staminabench.benchmarks.factory_sim.features import active  # the registry imports this module
    states = [s for d, p in active(spec) for s, _ in d.states(spec, p)]
    return [s for s in FEATURE_TERMINALS if s in states]


def grace_text(g: int) -> str:
    return "no grace" if g == 0 else f"a grace of {ticks_text(g)}"


class SlaDef(FeatureDef):
    NAME = "sla"
    TITLE = "Service level"
    REQUIRES = ("duedates",)
    ADDED = ("The report now has a service-level line on the jobs with due dates, and the simulator writes `BREACH` "
             "when such a job can no longer finish its route by its deadline")

    def sample_params(self, spec, rnd):
        return {"grace": rnd.choice(GRACES), "others": rnd.choice(OTHERS)}

    def param_changes(self, spec, p, rnd):
        g = rnd.choice([v for v in GRACES if v != p["grace"]])
        changes = [ParamChange("grace", g, f"The deadline of a job with a due date now has {grace_text(g)} after "
                                           f"its due date, instead of {grace_text(p['grace'])}")]
        if other_terminals(spec):
            if p["others"] == "OPEN":
                changes.append(ParamChange("others", "MISSED", "A job with a due date that terminated in a state "
                                                               "other than `DONE` now counts as missed in the SLA "
                                                               "line, instead of open"))
            else:
                changes.append(ParamChange("others", "OPEN", "A job with a due date that terminated in a state "
                                                             "other than `DONE` now counts as open in the SLA line, "
                                                             "instead of missed"))
        return changes

    def section(self, spec, p):
        g = p["grace"]
        if g == 0:
            deadline = ("The deadline of a job that has a due date is its due date (see Due dates): the service "
                        "level gives no grace.")
        else:
            deadline = (f"The deadline of a job that has a due date d (see Due dates) is d + {g}: the service level "
                        f"gives a grace of {ticks_text(g)}.")
        concerns = ("The service level concerns only the jobs that have a due date; a job without one has no "
                    f"deadline and plays no part in it. {deadline} A job finishes in time when it finishes its route "
                    "and its finish tick (see Termination) is not later than its deadline.")
        if spec.has("split"):
            concerns += " A child of an S step has the deadline that follows from the due date it gets."
        breach = ("At the end of the run step of every tick t, after every other event of that step (see Ticks), "
                  "the simulator writes `BREACH <job>` for every job whose deadline is t and that has been created "
                  "and has not terminated, whatever its state, one after another in the order in which the jobs "
                  "were created. Such a job can no longer finish in time, since it can terminate only at a later "
                  "tick. A job writes `BREACH` at most once. A job that is created at a later tick than its "
                  "deadline never writes `BREACH`")
        breach += (", such as a child of an S step created after the deadline that it gets from its job."
                   if spec.has("split") else ".")
        at_deadline = [case for case, on in (("a job whose due date is the `at` of its RELEASE command", g == 0),
                                             ("a child of an S step created at the deadline that it gets from its job",
                                              spec.has("split"))) if on]
        if at_deadline:
            breach += (f" A job that is created at the tick of its deadline, such as {and_list(at_deadline, 'or')}, "
                       "writes `BREACH` at the end of the run step of that tick, unless it has terminated before.")
        breach += (" The last tick of the simulation has no run step (see Ticks), so that a job whose deadline is "
                   "that tick or later writes no `BREACH`.")
        others = other_terminals(spec)
        states = and_list(quoted(others), "or")
        if p["others"] == "OPEN" or not others:
            missed = "missed is the number of these jobs that finished their routes later than their deadlines"
            if others:
                still = ("open is the number of the others: those that have not terminated at the end and those "
                         f"that terminated in the state {states}")
            else:
                still = "open is the number of the others, those that have not terminated at the end"
        else:
            missed = ("missed is the number of these jobs that finished their routes later than their deadlines plus "
                      f"the number of those that terminated in the state {states}")
            still = "open is the number of those that have not terminated at the end"
        line = ("The report line `SLA <met> <missed> <open> <worst>` counts each job that has a due date once, by "
                "its state at the end: met is the number of these jobs in the state `DONE` that finished in time, "
                f"{missed}, and {still}. The lateness of a job in the state `DONE` that has a due date d is f − d, "
                "where f is its finish tick: the lateness is taken from the due date, not from the deadline. worst "
                "is the largest lateness of the jobs with a due date in the state `DONE`, which is negative when "
                "each of them finished before its due date, written with a minus sign, such as `-3`. When no job "
                "with a due date is in the state `DONE` at the end, worst is `-`.")
        return "\n\n".join([concerns, breach, line])

    def events(self, spec, p):
        return [Event("BREACH", "job", "The job can no longer finish its route by its deadline (see Service level).")]

    def step_notes(self, spec, p):
        return {"RUN": ["At the end of this step, after every other event of it, the jobs whose deadline is t write "
                        "`BREACH` (see Service level)."]}

    def report_lines(self, spec, p):
        return ["`SLA <met> <missed> <open> <worst>`, the service level of the jobs with due dates (see Service "
                "level)."]
