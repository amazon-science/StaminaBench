"""Credits and the policy CREDIT (see engine/features/credit.py)."""

from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.slices import band_phrase, by_band

PERIODS = range(4, 13)
GRANTS = range(1, 13)
CAPS = range(1, 21)


def credits_text(n: int) -> str:
    return "1 credit" if n == 1 else f"{n} credits"


def ticks_text(n: int) -> str:
    return "1 tick" if n == 1 else f"{n} ticks"


def wake_text(head: bool) -> str:
    return "at its head" if head else "at its tail, as other waking processes do"


class CreditDef(FeatureDef):
    NAME = "credit"
    TITLE = "Credits"
    POLICIES = ("CREDIT",)
    ADDED = ("Every process now has credits, and a new scheduling policy, `CREDIT`, which runs first the processes "
             "with credits left, is added and is now in force")

    def sample_params(self, spec, rnd):
        g2 = rnd.randint(1, 2)
        g1 = g2 + rnd.randint(0, 2)
        g0 = g1 + rnd.randint(1, 3)
        return {"period": rnd.choice(PERIODS), "grants": (g0, g1, g2), "cap": g0 + rnd.randint(0, 6),
                "wake_head": rnd.random() < 0.6}

    def param_changes(self, spec, p, rnd):
        changes = []
        n = rnd.randrange(3)
        old = p["grants"][n]
        grants = [v for v in GRANTS if v != old and abs(v - old) <= 2 and v <= p["cap"]]
        if grants:
            new = rnd.choice(grants)
            changes.append(ParamChange("grants", tuple(new if k == n else v for k, v in enumerate(p["grants"])),
                                       f"A process whose effective priority is {band_phrase(spec, n)} now gets a "
                                       f"grant of {credits_text(new)}, instead of {old}"))
        caps = [v for v in CAPS if v != p["cap"] and abs(v - p["cap"]) <= 3 and v >= max(p["grants"])]
        if caps:
            cap = rnd.choice(caps)
            changes.append(ParamChange("cap", cap, f"A refill now gives a process at most {credits_text(cap)}, "
                                                   f"instead of {p['cap']}"))
        period = rnd.choice([v for v in PERIODS if v != p["period"] and abs(v - p["period"]) <= 3])
        changes.append(ParamChange("period", period, f"Credits are now refilled every {period} ticks, instead of "
                                                     f"every {p['period']} ticks"))
        if spec.policy == "CREDIT":
            head = not p["wake_head"]
            changes.append(ParamChange("wake_head", head, f"Under the `CREDIT` policy, a process that wakes with more "
                                                          f"than 0 credits now enters the ready queue "
                                                          f"{wake_text(head)}"))
        return changes

    def section(self, spec, p):
        period, cap = p["period"], p["cap"]
        return ("Whatever the scheduling policy, every process has credits, a whole number, which can be below 0. "
                "Whenever a process gets credits, it gets its grant, which depends on its effective priority at that "
                f"moment: the grant is {by_band(spec, [credits_text(g) for g in p['grants']])}.\n\n"
                "When a process is created, its credits are its grant. At the start of every tick "
                f"that is a multiple of {period}, from tick {period} on, before the completion step (see Ticks), "
                "every process that has been created and has not terminated gets a refill, in whatever state it "
                f"is: its credits become the smaller of {cap} and its credits plus its grant. In the run step, every "
                "process that runs for tick t, so that its CPU time grows by 1, loses 1 credit, also when it has 0 "
                "credits or fewer. Nothing else changes the credits of a process: it keeps them when it blocks, "
                "when it leaves its CPU and in every other state, and a terminated process keeps the credits it had "
                "when it terminated.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import slice_text
        return ("The scheduling policy is `CREDIT`, in which every process has credits (see Credits). The policy "
                "order puts the processes with more than 0 credits first, in queue order, and then the processes "
                "with 0 credits or fewer, in queue order. " + slice_text(spec, ticks_text(spec.slice))
                + " The policy never preempts a running process.")

    def preempts(self, spec):
        return False

    def sliced(self, spec):
        return True

    def uses_core_slice(self, spec):
        return True

    def head_entries(self, spec, p):
        if spec.policy == "CREDIT" and p["wake_head"]:
            return ["a process that wakes with more than 0 credits (see Credits)"]
        return []

    def step_notes(self, spec, p):
        limit = spec.params("cpulimit")
        after = ("after the processes that reached the CPU time limit are killed"
                 if limit and limit["check"] == "BEFORE" else "")
        later = (["the kills for out of memory"] if spec.has("oom") else []) + (
            ["the breaking of deadlocks"] if spec.has("deadlock") else [])
        before = "before " + " and ".join(later) if later else ""
        order = f" This comes {' and '.join(part for part in (after, before) if part)}." if after or before else ""
        return {"START": [f"At every tick that is a multiple of {p['period']}, from tick {p['period']} on, before step "
                          f"1, every process gets a refill of credits (see Credits).{order}"],
                "RUN": ["Every process that runs for tick t loses 1 credit (see Credits)."]}

    def proc_fields(self, spec, p):
        return ["credits is the number of credits of the process at the end, with a minus sign `-` before it when it "
                "is below 0. A refill at the start of the tick at which the simulation ends counts, since it comes "
                "before the end check"]
