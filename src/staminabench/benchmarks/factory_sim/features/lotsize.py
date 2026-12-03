"""Lot sizes (see engine/features/lotsize.py)."""

from staminabench.benchmarks.factory_sim.engine.features.lotsize import MAX_QTY
from staminabench.benchmarks.factory_sim.features.base import FeatureDef, ParamChange

MODES = ("ADD", "MUL")
QUANTITIES = (1, 2, 2, 3, 3, 4)


def ticks_rule(mode: str) -> str:
    return "n + q − 1" if mode == "ADD" else "n × q"


def example(mode: str) -> str:
    """The ticks of `A3` for a job of quantity 3."""
    return "5" if mode == "ADD" else "9"


class LotsizeDef(FeatureDef):
    NAME = "lotsize"
    TITLE = "Lot sizes"
    ADDED = ("Jobs now have quantities, given by the new key `qty` of RELEASE commands, and the operations of a job "
             "take longer for a larger quantity")

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(MODES)}

    def param_changes(self, spec, p, rnd):
        new = "MUL" if p["mode"] == "ADD" else "ADD"
        return [ParamChange("mode", new, f"An operation of n ticks now takes {ticks_rule(new)} ticks for a job of "
                                         f"quantity q, instead of {ticks_rule(p['mode'])} ticks")]

    def section(self, spec, p):
        rule = ticks_rule(p["mode"])
        paragraphs = [
            f"Every job has a quantity, a number from 1 to {MAX_QTY}: the value of the key `qty` of its RELEASE "
            "command, or 1 when the command has no such key. A job that a rule creates from another job starts with "
            "the quantity of that job, unless a rule says otherwise."
            + (" The quantity of a job changes only when it takes an S step or when a split of it joins (see "
               "below)." if spec.has("join") else
               " The quantity of a job changes only when it takes an S step (see below)." if spec.has("split") else
               " The quantity of a job never changes."),
            f"An operation `<station><n>` takes {rule} ticks for a job of quantity q. Wherever this specification "
            f"speaks of all the ticks of an operation of a job, they are {rule}, with the quantity q that the job has "
            "at that moment: so when a job moves to the station of an operation, it gets "
            f"{rule} ticks left of it (see Routes), and the same holds whenever a job gets all the ticks of its "
            f"operation again. For example, `A3` takes 3 ticks for a job of quantity 1 and {example(p['mode'])} "
            "ticks for a job of quantity 3. The rules that speak of the ticks left of an operation, such as the "
            "dispatching rules, use these ticks left.",
        ]
        if spec.has("split"):
            paragraphs.append(
                "When a job of quantity q takes a step `S<n>` (see Splitting), its quantity is divided among the n "
                "lots right after their `SPLIT` events, before any of them goes on: each child gets the quantity "
                "⌊q / n⌋, or 1 when ⌊q / n⌋ is 0, and the job keeps the quantity q − (n − 1) × ⌊q / n⌋. For "
                "example, a job of quantity 4 that takes `S3` keeps 2 and each of its two children gets 1, and a job "
                "of quantity 1 that takes `S2` keeps 1 and its child gets 1.")
        if spec.has("join"):
            paragraphs.append(
                "When a split joins (see Joining), the lot that goes on gets the sum of its own quantity and of the "
                f"quantities of the lots that merge into it, or {MAX_QTY} when that sum is larger than {MAX_QTY}, "
                "before those lots merge.")
        return "\n\n".join(paragraphs)

    def release_keys(self, spec, p):
        return [("qty=<quantity>", f"The value of `qty` is a quantity, a number from 1 to {MAX_QTY}.")]

    def move_rules(self, spec, p):
        return ["The ticks that an operation gives a job depend on the quantity of the job (see Lot sizes)."]

    def job_fields(self, spec, p):
        return ["qty is the quantity of the job at the end (see Lot sizes)"]

    def release_fields(self, gen, p, name, focus):
        if gen.chance(0.9 if focus else 0.5):
            return [f"qty={gen.rnd.choice(QUANTITIES)}"]
        return []
