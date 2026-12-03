"""Priority ceilings (see engine/features/ceiling.py)."""

from staminabench.benchmarks.kernel_sim.engine.core_names import MAX_PRIO, MIN_PRIO
from staminabench.benchmarks.kernel_sim.engine.features.mutex import COUNT
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.mutex import MutexDef

URGENT = 6  # ceilings are drawn from this many of the most urgent priorities


def urgent_priorities(spec, k):
    """The k most urgent priorities of `spec`."""
    if spec.urgent == "HIGH":
        return list(range(MAX_PRIO - k + 1, MAX_PRIO + 1))
    return list(range(MIN_PRIO, MIN_PRIO + k))


def more_urgent(spec, a, b):
    if spec.urgent == "HIGH":
        return max(a, b)
    return min(a, b)


class CeilingDef(FeatureDef):
    NAME = "ceiling"
    TITLE = "Priority ceilings"
    REQUIRES = ("mutex",)
    ADDED = "Every mutex now has a ceiling, a priority that raises the effective priority of the process that holds it"

    def sample_params(self, spec, rnd):
        return {"ceilings": tuple(rnd.choice(urgent_priorities(spec, URGENT)) for _ in range(COUNT))}

    def param_changes(self, spec, p, rnd):
        m = rnd.randint(1, COUNT)
        old = p["ceilings"][m - 1]
        new = rnd.choice([v for v in urgent_priorities(spec, URGENT) if abs(v - old) >= 2]
                         or [v for v in urgent_priorities(spec, URGENT) if v != old])
        ceilings = tuple(new if k == m else c for k, c in enumerate(p["ceilings"], 1))
        return [ParamChange("ceilings", ceilings, f"The ceiling of mutex {m} is now {new} instead of {old}")]

    def section(self, spec, p):
        c = p["ceilings"]
        least = MIN_PRIO if spec.urgent == "HIGH" else MAX_PRIO
        inherit = (" The ceilings of the mutexes that a waiting process holds do not pass on by inheritance (see "
                   "Priority inheritance)." if spec.has("inherit") else "")
        return (f"Every mutex has a ceiling, a priority from 1 to 9. The ceiling of mutex 1 is {c[0]}, the ceiling of "
                f"mutex 2 is {c[1]}, and the ceiling of mutex 3 is {c[2]}.\n\n"
                "By the ceiling rule of the effective priority (see Processes), a process that holds one or more "
                "mutexes gets the most urgent of its effective priority by the rules before this one and the "
                "ceilings of the mutexes that it holds. A process that holds no mutex keeps its effective priority "
                f"by this rule. For example, a process of priority {least} that holds mutexes 1 and 2, and whose "
                "effective priority no rule before this one changes, has the effective priority "
                f"{more_urgent(spec, c[0], c[1])} by this rule. A ceiling counts only for the process that holds "
                f"the mutex.{inherit}\n\n"
                "The effective priority follows the mutexes at every moment: the ceiling of a mutex counts for a "
                "process from the moment it takes the mutex, when the simulator writes `LOCK`, until the moment it "
                "releases it, when the simulator writes `UNLOCK`, in every state of the process, also while it is "
                "`READY` or `BLOCKED`. Whenever the simulator compares processes by urgency or puts them in policy "
                "order, it uses the mutexes that each process holds at that moment.")

    def priority_rule(self, spec, p):
        return ("Ceilings: a process that holds mutexes gets the most urgent of its effective priority by the rules "
                "before and the ceilings of the mutexes it holds (see Priority ceilings).")

    def shape_program(self, gen, p, prog, focus):
        """In focus, more programs lock mutexes, so that holders compete with other processes."""
        if not focus:
            return prog
        return MutexDef().shape_program(gen, {}, prog, True)
