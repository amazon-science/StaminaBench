"""Warmup (see engine/features/warmup.py)."""

from staminabench.benchmarks.factory_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.factory_sim.texts import and_list

IDLES = (3, 4, 5, 6)
WITH_SETUP = ("AFTER", "SKIP")


def run_steps_text(n: int) -> str:
    return "1 run step" if n == 1 else f"{n} run steps"


def cold_text(cold: bool, first_setup: bool) -> str:
    """The first start of a machine that has never held a job; `first_setup` when that start needs a setup, which
    then replaces the warmup."""
    if first_setup:
        return ("A machine that has never held a job needs a setup at its first start (see Setups), so that it needs "
                "no warmup for that start.")
    if cold:
        return "A machine that has never held a job needs a warmup when its first job starts on it, whatever the tick."
    return "For a machine that has never held a job, s is 0, so that its idle time at its first start is t ticks."


def left_text(spec) -> str:
    """What sets s besides a job that leaves the machine: a blocked job that holds the machine, and the rules of the
    machine choice that count a machine as left at another tick, which do not change s; or ''."""
    sentences = []
    if spec.has("buffers"):
        sentences.append("A job that is blocked right after its `FINISH` event leaves the machine with that event, so "
                         "that s is the tick of that event also when the job then holds the machine as a blocked job "
                         "(see Buffers).")
    if spec.machine_pick == "IDLE" and any(spec.has(name) for name in ("breakdowns", "maintenance", "buffers")):
        where = and_list((["Ticks"] if spec.has("breakdowns") or spec.has("maintenance") else [])
                         + (["Buffers"] if spec.has("buffers") else []))
        sentences.append("The rules by which a machine counts as if its last job left it at another tick, for the "
                         f"machine choice of the dispatch step only (see {where}), do not change s.")
    return "".join(f" {s}" for s in sentences)


class WarmupDef(FeatureDef):
    NAME = "warmup"
    TITLE = "Warmup"
    ADDED = "A machine that has been idle for some ticks now needs a warmup when a job starts on it"

    def sample_params(self, spec, rnd):
        return {"idle": rnd.choice(IDLES), "ticks": rnd.randint(1, 2), "cold": rnd.random() < 0.5,
                "with_setup": rnd.choice(WITH_SETUP)}

    def param_changes(self, spec, p, rnd):
        idle = rnd.choice([v for v in IDLES if v != p["idle"]])
        ticks = 2 if p["ticks"] == 1 else 1
        changes = [
            ParamChange("cold", not p["cold"],
                        "A machine that has never held a job now counts as idle since tick 0, instead of needing a "
                        "warmup at its first start whatever the tick" if p["cold"] else
                        "A machine that has never held a job now needs a warmup at its first start, whatever the tick"),
            ParamChange("idle", idle, f"A machine now needs a warmup after an idle time of {idle} ticks instead of "
                                      f"{p['idle']}"),
            ParamChange("ticks", ticks, f"A warmup now takes {run_steps_text(ticks)} instead of "
                                        f"{run_steps_text(p['ticks'])}"),
        ]
        if spec.has("setups"):
            changes.append(ParamChange(
                "with_setup", "AFTER" if p["with_setup"] == "SKIP" else "SKIP",
                "A start that needs a setup now needs a warmup too, after the setup" if p["with_setup"] == "SKIP" else
                "A start that needs a setup now needs no warmup, whatever the idle time of the machine"))
        return changes

    def section(self, spec, p):
        setups = spec.has("setups")
        skip = setups and p["with_setup"] == "SKIP"
        first_setup = skip and spec.param("setups", "first")
        when = ("When a job starts its operation on a machine at tick t, the idle time of the machine is t − s ticks, "
                f"where s is the tick at which its last job left the machine, for any reason.{left_text(spec)} The "
                f"machine needs a warmup for that start when its idle time is at least {p['idle']} ticks, so that it "
                f"needs none when its last job left it in the same tick. {cold_text(p['cold'], first_setup)}")
        if skip:
            when += (" A machine that needs a setup when a job starts on it (see Setups) needs no warmup for that "
                     "start, whatever its idle time: the setup warms it up.")
        event = "When the machine needs a warmup, the simulator writes `WARMUP <machine>` right after the `START` event"
        event += (", or, when the machine needs a setup too (see Setups), right after the `SETUP` event."
                  if setups and not skip else ".")
        before = "no rule of a section that comes before this one keeps the job from being processed"
        if setups and not skip:
            before += (", such as a setup: when the machine needs both a setup and a warmup, the setup takes its run "
                       "steps first, and the warmup takes the run steps after them")
        steps = (f"The warmup takes the first {run_steps_text(p['ticks'])} in which the machine holds the job and "
                 f"{before}. In each of them the machine warms up instead of processing the job, so that the ticks "
                 "left of the operation of the job, its work time and the busy time of the machine stay as they are. "
                 "When the job leaves the machine before the warmup is done, the rest of the warmup is lost.")
        return "\n\n".join([when, f"{event} {steps}"])

    def events(self, spec, p):
        return [Event("WARMUP", "machine", "The machine began a warmup.")]

    def step_notes(self, spec, p):
        return {"RUN": ["A machine that warms up in this run step does not process its job (see Warmup)."]}

    def report_lines(self, spec, p):
        return ["A line per machine, in machine order: `WARMUPS <machine> <warmups>`, where warmups is the number of "
                "`WARMUP` events on it."]

    def shape_route(self, gen, p, route, focus):
        """In focus, a cure about as long as the idle time, so that machines are idle for that long more often."""
        if focus and gen.chance(0.5):
            cure = f"W{gen.rnd.randint(p['idle'] - 1, p['idle'] + 2)}"
            route = gen.insert(route, gen.rnd.choice(gen.gaps(route)), cure)
        return route
