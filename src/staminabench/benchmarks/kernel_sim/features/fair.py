"""The policy FAIR (see engine/features/fair.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.slices import band_phrase, by_band

WEIGHTS = range(1, 9)
GRANS = range(1, 9)
WAKES = ("KEEP", "CATCH_UP")


def wake_text(wake: str) -> str:
    if wake == "KEEP":
        return "keeps its virtual runtime"
    return ("catches up: its virtual runtime becomes the larger of its own and the least virtual runtime of the "
            "processes in the ready queue or on a CPU at that moment, when there are any")


class FairDef(FeatureDef):
    NAME = "fair"
    TITLE = "Fair scheduling"
    POLICIES = ("FAIR",)
    ADDED = ("A new scheduling policy, `FAIR`, which runs first the processes of least virtual runtime, is added and "
             "is now in force")

    def sample_params(self, spec, rnd):
        w0 = rnd.randint(1, 2)
        w1 = w0 + rnd.randint(1, 2)
        return {"weights": (w0, w1, w1 + rnd.randint(1, 3)), "gran": rnd.randint(2, 6), "wake": rnd.choice(WAKES)}

    def param_changes(self, spec, p, rnd):
        if spec.policy != "FAIR":
            return []
        n = rnd.randrange(3)
        old = p["weights"][n]
        new = rnd.choice([v for v in WEIGHTS if v != old and abs(v - old) <= 2])
        weights = tuple(new if k == n else v for k, v in enumerate(p["weights"]))
        gran = rnd.choice([v for v in GRANS if v != p["gran"] and abs(v - p["gran"]) <= 2])
        wake = "CATCH_UP" if p["wake"] == "KEEP" else "KEEP"
        return [ParamChange("weights", weights, f"Under the `FAIR` policy, the weight of a process whose effective "
                                                f"priority is "
                                                f"{band_phrase(spec, n)} is now {new}, instead of {old}"),
                ParamChange("gran", gran, f"Under the `FAIR` policy, a process now preempts a running process whose "
                                          f"virtual runtime exceeds its own by at least {gran}, instead of "
                                          f"{p['gran']}"),
                ParamChange("wake", wake, f"Under the `FAIR` policy, a process that wakes now {wake_text(wake).split(':')[0]}, instead of "
                                          f"{'keeping its virtual runtime' if wake == 'CATCH_UP' else 'catching up'}")]

    def section(self, spec, p):
        return ("When the scheduling policy is `FAIR`, every process has a virtual runtime, a number. In the run "
                "step, every process that runs for tick t, so that its CPU time grows by 1, adds its weight to its "
                "virtual runtime. The weight of a process is the one of its effective priority at that moment: it is "
                f"{by_band(spec, p['weights'])}.\n\n"
                "A process gets its virtual runtime when it enters the ready queue for the first time: it is the "
                "least virtual runtime of the other processes that are in the ready queue or on a CPU at that "
                "moment, or 0 when there are none. When a process wakes, that is when the simulator writes `WAKE` "
                f"for it, it {wake_text(p['wake'])}. Nothing else changes the virtual runtime of a process: it keeps "
                "it when it blocks, when it is preempted and in every other state.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import preemption_text
        return ("The scheduling policy is `FAIR`, in which every process has a virtual runtime (see Fair "
                "scheduling). The policy order puts the processes of lesser virtual runtime first, and processes of "
                "equal virtual runtime in queue order. There are no time slices, so no process expires.\n\n"
                "The policy preempts. In the dispatch step, when no process of the ready queue can be dispatched, "
                "the first process in policy order preempts the running process of the greatest virtual runtime "
                f"if that virtual runtime exceeds its own by at least {p['gran']} (see Ticks). Among running "
                "processes of equal virtual runtime, it preempts the one on the highest-numbered CPU. "
                + preemption_text(spec))

    def preempts(self, spec):
        return True

    def sliced(self, spec):
        return False

    def uses_core_slice(self, spec):
        return False
