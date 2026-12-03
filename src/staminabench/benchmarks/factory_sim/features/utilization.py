"""Utilization (see engine/features/utilization.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

UNITS = ("TICKS", "PERCENT")

UNIT_SUMMARIES = {"TICKS": "numbers of run steps", "PERCENT": "percentages of the run steps"}


def states(spec):
    """(field, sentence) of the machine states of the spec, in the order of the list and of the UTIL line."""
    rows = [("busy", "the machine processes its job: the busy time of the machine grows by 1 (see Ticks).")]
    if spec.has("setups"):
        rows.append(("setup", "a job is on the machine, and the machine is set up for it in this run step (see Setups)."))
    if spec.has("breakdowns"):
        rows.append(("down", "the machine is down (see Breakdowns), whether a job is on it or not."))
    if spec.has("maintenance"):
        rows.append(("maintenance", "the machine is in maintenance (see Maintenance)."))
    if spec.has("shifts") and spec.param("shifts", "mode") == "STOP":
        rows.append(("break", "a job is on the machine, and the tick is a break tick, in whose run step the "
                              "jobs on machines are not processed (see Shifts)."))
    if spec.has("warmup"):
        rows.append(("warmup", "a job is on the machine, and the machine warms up in this run step (see Warmup)."))
    if spec.has("pause") and spec.param("pause", "mode") == "STOP":
        rows.append(("paused", "a job is on the machine, and the station of the machine is paused, so that the "
                               "machine does not process the job (see Pause)."))
    if spec.has("buffers"):
        rows.append(("blocked", "a blocked job holds the machine (see Buffers). The blocked job is not on the "
                               "machine, so that the states above that need a job on the machine do not apply."))
    rows.append(("idle", "none of the above applies: no job is on the machine."))
    return rows


class UtilizationDef(FeatureDef):
    NAME = "utilization"
    TITLE = "Utilization"
    ADDED = "The report now has a line per machine with the run steps that it spent in each machine state"

    def sample_params(self, spec, rnd):
        return {"unit": rnd.choice(UNITS)}

    def param_changes(self, spec, p, rnd):
        new = "PERCENT" if p["unit"] == "TICKS" else "TICKS"
        return [ParamChange("unit", new, f"The UTIL lines now give {UNIT_SUMMARIES[new]}, instead of "
                                         f"{UNIT_SUMMARIES[p['unit']]}")]

    def section(self, spec, p):
        rows = states(spec)
        listing = "\n".join(f"{n}. {field}: {sentence}" for n, (field, sentence) in enumerate(rows, 1))
        overlaps = []
        stop = spec.has("shifts") and spec.param("shifts", "mode") == "STOP"
        if spec.has("setups") and (spec.has("breakdowns") or stop):
            cases = [c for c, on in (("it is down", spec.has("breakdowns")), ("the tick is a break tick", stop)) if on]
            overlaps.append("a machine that is set up for its job in a run step is in the state setup, also when "
                            + " or ".join(cases))
        if spec.has("breakdowns") and len(rows) > 3:
            overlaps.append("a machine that is down is in the state down whatever else holds for it, unless it is "
                            "set up in that run step" if spec.has("setups") else
                            "a machine that is down is in the state down whatever else holds for it")
        text = ("In every run step, every machine is in exactly one machine state. The state of a machine in the run "
                "step of a tick is the first one of this list that applies to it in that run step:\n\n" + listing)
        if overlaps:
            text += "\n\nSo " + "; and ".join(overlaps) + "."
        text += ("\n\nThe numbers of run steps that a machine spent in its states add up to the number of run steps "
                 "of the run, which is the tick t of the `END` line: the run steps are those of the ticks 0 to t − 1.")
        return text

    def report_lines(self, spec, p):
        fields = " ".join(f"<{field}>" for field, _ in states(spec))
        if p["unit"] == "TICKS":
            unit = "the number of run steps in which the machine was in that state (see Utilization)"
        else:
            unit = ("the share of the run steps of the run in which the machine was in that state (see Utilization), "
                    "in percent rounded down: ⌊100 × n / T⌋, where n is the number of run steps in which the "
                    "machine was in that state and T is the number of run steps of the run, the tick of the `END` "
                    "line, and 0 when T is 0")
        return [f"A line per machine, in machine order: `UTIL <machine> {fields}`, where each field after the machine "
                f"is named after a machine state, and gives {unit}."]
