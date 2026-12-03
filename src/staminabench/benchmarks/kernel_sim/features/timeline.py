"""CPU timeline (see engine/features/timeline.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange

GAPS = ("SHOW", "HIDE")
FORMS = ("LENGTH", "SPAN")
EXAMPLES = {("SHOW", "LENGTH"): "kor:3 -:2 kor:1", ("SHOW", "SPAN"): "kor:0-2 -:3-4 kor:5-5",
            ("HIDE", "LENGTH"): "kor:3 kor:1", ("HIDE", "SPAN"): "kor:0-2 kor:5-5"}


def form_text(form: str) -> str:
    return "their first and last tick" if form == "SPAN" else "their length"


class TimelineDef(FeatureDef):
    NAME = "timeline"
    TITLE = "CPU timeline"
    ADDED = "The report now ends with a timeline of the processes that each CPU ran"

    def sample_params(self, spec, rnd):
        return {"gaps": rnd.choice(GAPS), "form": rnd.choice(FORMS)}

    def param_changes(self, spec, p, rnd):
        form = "LENGTH" if p["form"] == "SPAN" else "SPAN"
        gaps = ParamChange("gaps", "SHOW", "The CPU timeline now also has runs for the ticks in which a CPU ran no "
                                           "process") if p["gaps"] == "HIDE" else ParamChange(
            "gaps", "HIDE", "The CPU timeline now leaves out the ticks in which a CPU ran no process")
        return [gaps, ParamChange("form", form, f"The runs of the CPU timeline now give {form_text(form)} instead of "
                                                f"{form_text(p['form'])}")]

    def section(self, spec, p):
        idle = []
        if spec.has("switchcost"):
            idle.append("in its switch (see Context switches)")
        if spec.has("idle"):
            idle.append("with wake ticks left (see Idle CPUs)")
        held = (f" A process {' or '.join(idle)} is on its CPU but does not run, so that its CPU ran no process in "
                "such a tick.") if idle else ""
        if p["gaps"] == "SHOW":
            runs = ("A run is a longest stretch of consecutive ticks in which the CPU ran the same process, or a "
                    "longest stretch of consecutive ticks in which it ran no process, an idle run. Every tick of the "
                    "timeline is in exactly one run.")
        else:
            runs = ("A run is a longest stretch of consecutive ticks in which the CPU ran the same process. The ticks "
                    "in which the CPU ran no process are in no run, so that a process that ran before and after such "
                    "ticks has two runs.")
        if p["form"] == "SPAN":
            written = ("A run is written `<process>:<first>-<last>`, with its process, its first tick and its last "
                       "tick, also when they are the same tick")
        else:
            written = "A run is written `<process>:<length>`, with its process and its number of ticks"
        written += (", and an idle run with `-` in place of the process name." if p["gaps"] == "SHOW" else ".")
        return "\n\n".join([
            "The timeline of a CPU tells which process the CPU ran in each tick. The CPU ran a process in tick t when "
            f"that process ran on it in the run step of tick t, so that its CPU time grew.{held} The timeline "
            "covers the ticks from 0 to e − 1, where e is the tick at which the simulation ended.",
            f"The timeline is cut into runs, in tick order. {runs} A process that runs on a CPU in consecutive ticks "
            "makes one run, also when it left the CPU and was dispatched on it again between these ticks. "
            f"{written}",
            "For example, a CPU that ran kor in ticks 0 to 2, no process in ticks 3 and 4, and kor in tick 5 has the "
            f"runs `{EXAMPLES[p['gaps'], p['form']]}`.",
        ])

    def report_lines(self, spec, p):
        return ["A line per CPU, in ascending order: `TIMELINE <cpu> <runs>`, where runs are the runs of the "
                "timeline of the CPU (see CPU timeline), in tick order and separated by single spaces. A CPU without "
                "runs has the line `TIMELINE <cpu>`, with nothing after the CPU number."]
