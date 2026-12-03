"""Flow times (see engine/features/flowstats.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

ROUNDINGS = ("FLOOR", "CEIL", "NEAREST")

ROUNDING_SUMMARIES = {"FLOOR": "down", "CEIL": "up", "NEAREST": "to the nearest integer"}


def rounding_text(rounding: str) -> str:
    if rounding == "FLOOR":
        return "⌊s / n⌋, s divided by n rounded down"
    if rounding == "CEIL":
        return "⌈s / n⌉ = ⌊(s + n − 1) / n⌋, s divided by n rounded up"
    return "⌊(2 × s + n) / (2 × n)⌋, s divided by n rounded to the nearest integer, where a half is rounded up"


def example(rounding: str) -> str:
    """The averages of the sums 19 over 3 jobs and 11 over 2 jobs."""
    values = {"FLOOR": (6, 5), "CEIL": (7, 6), "NEAREST": (6, 6)}[rounding]
    return (f"For example, the flow times 5, 6 and 8 have the average {values[0]}, and the flow times 5 and 6 the "
            f"average {values[1]}.")


class FlowstatsDef(FeatureDef):
    NAME = "flowstats"
    TITLE = "Flow times"
    ADDED = "Jobs now have flow times, which the JOB lines and a new line of averages report"

    def sample_params(self, spec, rnd):
        return {"rounding": rnd.choice(ROUNDINGS)}

    def param_changes(self, spec, p, rnd):
        return [ParamChange("rounding", new, f"The averages of the FLOW line are now rounded {ROUNDING_SUMMARIES[new]}, "
                                             f"instead of {ROUNDING_SUMMARIES[p['rounding']]}")
                for new in ROUNDINGS if new != p["rounding"]]

    def section(self, spec, p):
        created = []
        if spec.has("split"):
            created.append("A child of an S step is created at the tick of its `SPLIT` event (see Splitting).")
        if spec.has("replace"):
            created.append("A replacement is created at the tick of its `REPLACE` event (see Replacement).")
        if spec.has("cadence"):
            created.append("A deferred job is created at the tick of its `RELEASE` event, not at that of its "
                           "`LAUNCH` event (see Cadence).")
        if spec.has("conwip"):
            created.append("A waitlisted job is created at the tick of its `RELEASE` event, not at that of its "
                           "`ADMIT` event (see WIP limit).")
        if spec.has("join"):
            created.append("A lot that merges terminates (see Joining), so it has a flow time too.")
        flow = " ".join(["The flow time of a job that has terminated is its finish tick (see Termination) minus the "
                         "tick at which it was created. A job that has not terminated when the simulation ends has no "
                         "flow time."] + created)
        line = ("The report gives the flow time of every job in its JOB line, and the averages of the jobs in the "
                "state `DONE` at the end, the jobs that finished their routes, in its FLOW line (see Report). Only "
                "these jobs count in the FLOW line. The averages are those of their flow times, of their work times "
                "and of their queue times: the average of a sum s over n jobs is "
                f"{rounding_text(p['rounding'])}. {example(p['rounding'])}")
        return "\n\n".join([flow, line])

    def job_fields(self, spec, p):
        return ["flow is the flow time of the job (see Flow times), or `-` when it has not terminated"]

    def report_lines(self, spec, p):
        return ["`FLOW <jobs> <flow> <work> <queue>`, where jobs is the number of jobs in the state `DONE` at the "
                "end, and flow, work and queue are the averages of their flow times, work times and queue times "
                "(see Flow times). When no job is in the state `DONE` at the end, the line is `FLOW 0 - - -`."]
