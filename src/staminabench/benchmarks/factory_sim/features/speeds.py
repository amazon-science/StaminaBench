"""Speeds (see engine/features/speeds.py)."""

from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

FASTS = ("FIRST", "SECOND", "LAST")
RATES = (2, 3)


def which_text(fast: str) -> str:
    return {"FIRST": "the machines of number 1", "SECOND": "the machines of number 2",
            "LAST": "the last machine of each station"}[fast]


def fast_machines(spec, fast: str):
    names = []
    for letter, count in zip(spec.station_names(), spec.stations):
        number = {"FIRST": 1, "SECOND": 2, "LAST": count}[fast]
        if number <= count:
            names.append(f"{letter}{number}")
    return names


def example_text(rate: int) -> str:
    if rate == 2:
        return ("has 3 ticks left after the first run step in which the machine processes it, 1 after the second and "
                "none after the third, and it ends the operation in the completion step of the tick after the third")
    return ("has 2 ticks left after the first run step in which the machine processes it and none after the second, "
            "and it ends the operation in the completion step of the tick after the second")


class SpeedsDef(FeatureDef):
    NAME = "speeds"
    TITLE = "Speeds"
    ADDED = "Some machines are now fast: they process more than one tick of an operation per run step"

    def sample_params(self, spec, rnd):
        fasts = [f for f in FASTS if fast_machines(spec, f)]
        return {"fast": rnd.choice(fasts), "rate": rnd.choice(RATES)}

    def param_changes(self, spec, p, rnd):
        fast = rnd.choice([f for f in FASTS if f != p["fast"]])
        rate = 3 if p["rate"] == 2 else 2
        return [
            ParamChange("fast", fast, f"The fast machines are now {which_text(fast)}, instead of "
                                      f"{which_text(p['fast'])}"),
            ParamChange("rate", rate, f"A fast machine now processes {rate} ticks of an operation per run step "
                                      f"instead of {p['rate']}"),
        ]

    def section(self, spec, p):
        rate = p["rate"]
        names = fast_machines(spec, p["fast"])
        if not names:
            which = ("The fast machines are the machines of number 2. The factory has no machine of number 2, so that "
                     "every machine is a normal machine.")
        else:
            which = ("The fast machines are the last machine of each station, the one with the highest number"
                     if p["fast"] == "LAST" else f"The fast machines are {which_text(p['fast'])}")
            which += f": {and_list(names)}."
            if p["fast"] == "SECOND" and min(spec.stations) == 1:
                which += " A station with one machine has no fast machine."
            which += " Every other machine is a normal machine."
        skipped = [t for t, on in (("a setup (see Setups)", spec.has("setups")),
                                   ("a warmup (see Warmup)", spec.has("warmup"))) if on]
        such = f", such as a run step of {and_list(skipped, 'or')}," if skipped else ""
        return "\n\n".join([
            which,
            f"A fast machine processes {rate} ticks of an operation per run step, and a normal machine processes 1. "
            "In every run step in which a fast machine processes its job (see Ticks), the ticks left of the operation "
            f"of the job go down by {rate} instead of 1, or to 0 when fewer than {rate} are left. The work time of the "
            "job and the busy time of the machine grow by 1, as on a normal machine. For example, a job that starts "
            f"an operation of 5 ticks on a fast machine {example_text(rate)}.",
            f"A run step in which a machine holds a job but does not process it{such} takes nothing off the ticks "
            "left of the job, on a fast machine too. Every rule that reads the ticks left of a job reads them as "
            "this section counts them, and the ticks left of a queued job do not depend on the machine on which it "
            "will start.",
        ])

    def step_notes(self, spec, p):
        return {"RUN": ["On a fast machine, the ticks left of the operation go down by more than 1 (see Speeds)."]}

    def report_lines(self, spec, p):
        return ["A line per machine, in machine order: `SPEED <machine> <speed> <ticks>`, where speed is the number "
                "of ticks of an operation that the machine processes per run step (see Speeds), and ticks is the "
                "number of ticks of operations that it processed: the sum, over the run steps in which it processed "
                "a job, of the ticks by which the ticks left of that job went down."]
