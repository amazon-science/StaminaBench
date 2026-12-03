"""The policy LOTTERY (see engine/features/lottery.py)."""

from staminabench.benchmarks.kernel_sim.engine.features.lottery import INCREMENT, MODULUS, MULTIPLIER, SHIFT
from staminabench.benchmarks.kernel_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.kernel_sim.features.slices import band_phrase, by_band

TICKETS = range(1, 13)


class LotteryDef(FeatureDef):
    NAME = "lottery"
    TITLE = "Lottery"
    POLICIES = ("LOTTERY",)
    ADDED = "A new scheduling policy, `LOTTERY`, which dispatches the winners of draws, is added and is now in force"

    def sample_params(self, spec, rnd):
        t2 = rnd.randint(1, 2)
        t1 = t2 + rnd.randint(1, 3)
        return {"seed": rnd.randint(1, 999), "tickets": (t1 + rnd.randint(1, 4), t1, t2)}

    def param_changes(self, spec, p, rnd):
        if spec.policy != "LOTTERY":
            return []
        n = rnd.randrange(3)
        old = p["tickets"][n]
        new = rnd.choice([v for v in TICKETS if v != old and abs(v - old) <= 2])
        tickets = tuple(new if k == n else v for k, v in enumerate(p["tickets"]))
        seed = rnd.choice([v for v in range(1, 1000) if v != p["seed"]])
        return [ParamChange("tickets", tickets, f"A process whose effective priority is {band_phrase(spec, n)} now "
                                                f"has {new} tickets, instead of {old}"),
                ParamChange("seed", seed, f"The seed of the lottery is now {seed}, instead of {p['seed']}")]

    def section(self, spec, p):
        return ("When the scheduling policy is `LOTTERY`, the simulator keeps a number r, which is "
                f"{p['seed']} at the start of the simulation. Every time a process is dispatched, after its "
                f"`DISPATCH` event, r becomes (r × {MULTIPLIER} + {INCREMENT}) mod {MODULUS}. Nothing else changes "
                "r. The arithmetic needs 64-bit integers.\n\n"
                f"At the moment of a draw, the number of tickets of a process is {by_band(spec, p['tickets'])}.\n\n"
                "The winner of the draw is a process of the ready queue, which the simulator finds from r and the "
                "ready queue, when the ready queue is not empty. Let T be the total of the tickets of the processes "
                f"in the ready queue, and d = ⌊r / {SHIFT}⌋ mod T. The simulator goes through the ready queue in "
                "queue order and adds up the tickets of the processes. The winner is the first process at which the "
                "sum exceeds d. The draw is made whenever the policy order is needed, for example at every pass of "
                "the dispatch step, from r, the ready queue and the effective priorities of that moment. Since r "
                "changes only when a process is dispatched, two draws with nothing changed between them have the "
                "same winner.")

    def policy_text(self, spec, p):
        from staminabench.benchmarks.kernel_sim.describe import slice_text
        return ("The scheduling policy is `LOTTERY` (see Lottery). The policy order puts the winner of the draw "
                "first, and the other processes of the ready queue after it, in queue order. "
                + slice_text(spec, f"{spec.slice} {'tick' if spec.slice == 1 else 'ticks'}")
                + " The policy never preempts a running process.")

    def preempts(self, spec):
        return False

    def sliced(self, spec):
        return True

    def uses_core_slice(self, spec):
        return True
