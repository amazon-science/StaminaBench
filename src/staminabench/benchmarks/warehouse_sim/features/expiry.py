"""Expiry (see engine/features/expiry.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def waiting_text(p) -> str:
    if p["waiting"] == "DROP":
        return ("First, its waiting tasks are dropped, in the order of their numbers: each one leaves the task queue, "
                "its units are no longer reserved units of the lot, and its line needs them again. Its tasks that are "
                "being picked are picked to the end as usual.")
    return ("Its waiting tasks and its tasks that are being picked stay as they are, and they are picked as usual: "
            "their units stay reserved.")


def creators(spec) -> bool:
    """Whether a feature of `spec` creates lots that no RECEIVE command creates."""
    return ((spec.has("cancel") and spec.param("cancel", "restock") == "NEW")
            or any(spec.has(name) for name in ("returns", "merge", "inbound")))


class ExpiryDef(FeatureDef):
    NAME = "expiry"
    TITLE = "Expiry"
    ADDED = "Lots can now expire: a RECEIVE command can give the tick at which its lot expires"
    RESTRICTS_LOTS = True

    def sample_params(self, spec, rnd):
        return {"waiting": rnd.choice(("DROP", "KEEP"))}

    def param_changes(self, spec, p, rnd):
        new = "KEEP" if p["waiting"] == "DROP" else "DROP"
        return [ParamChange("waiting", new, "The waiting tasks of a lot that expires are now dropped" if new == "DROP"
                            else "The waiting tasks of a lot that expires are now picked as usual")]

    def section(self, spec, p):
        return "\n\n".join([
            "A lot whose RECEIVE command has the key `exp` expires at the tick `exp`; a lot without the key"
            + (", and a lot that no RECEIVE command created," if creators(spec) else "") + " never expires"
            + (", unless Merges says that it does" if spec.has("merge") else "") + ". In the completion step of that tick, after the busy pickers and at the point of that step that Ticks gives, each lot that expires at that "
            "tick expires, one after another in the order of their numbers. " + waiting_text(p) + " Then all the "
            "free units of the lot are scrapped: they are taken off its units on hand, and the simulator writes "
            "`EXPIRE <lot> <units>`, with the number of units scrapped, which can be 0.",
            "An expired lot offers no unit to any line, whatever its free units: units that become free in it later, "
            "such as the units of a task that is dropped, stay on hand in the lot and are never allocated.",
        ])

    def receive_keys(self, spec, p):
        return [("exp=<tick>", "The key `exp`, when present, is a tick larger than the `at` of the command, and it "
                               "may be at or after the `at` of the END command (see Expiry).")]

    def events(self, spec, p):
        return [Event("EXPIRE", "lot, units", "The lot expired, and the units of it were scrapped.")]

    def lot_rules(self, spec, p):
        return ["A line may not take units from an expired lot (see Expiry)."]

    def step_notes(self, spec, p):
        return {"COMPLETION": ["Then the lots that expire at tick t expire (see Expiry)."]}

    def item_report_fields(self, spec, p):
        return ["`<expired>` is the number of units of the item that expiry scrapped"]

    def receive_tokens(self, gen, p, receipt, focus):
        if gen.chance(0.7 if focus else 0.2):
            return [f"exp={receipt.tick + gen.rnd.randint(2, 14)}"]
        return []
