"""Sizes (see engine/features/sizes.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import ticks_text, units_text


def rule_text(spec, p) -> str:
    base, per = spec.pick_ticks, p["per"]
    if p["mode"] == "STEP":
        return (f"A task of u units takes {base} + ⌊(u − 1) / {per}⌋ ticks: {ticks_text(base)} for 1 to "
                f"{units_text(per)}, {ticks_text(base + 1)} for {per + 1} to {2 * per} units, and so on, 1 more tick "
                f"for every {per} more units.")
    return (f"A task of u units takes {ticks_text(base)} when u is at most {per}, and twice as long, "
            f"{ticks_text(2 * base)}, when u is more than {per}.")


class SizesDef(FeatureDef):
    NAME = "sizes"
    TITLE = "Sizes"
    ADDED = "The pick ticks of a task now depend on its units"

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("STEP", "DOUBLE")), "per": rnd.randint(2, 4)}

    def param_changes(self, spec, p, rnd):
        per = rnd.choice([v for v in (2, 3, 4) if v != p["per"]])
        return [
            ParamChange("mode", "DOUBLE", "A large task now takes twice the pick ticks instead of 1 more tick per "
                                          "group of units") if p["mode"] == "STEP" else
            ParamChange("mode", "STEP", "A large task now takes 1 more tick per group of units instead of twice the "
                                        "pick ticks"),
            ParamChange("per", per, f"The unit count of the sizes rule is now {per}, instead of {p['per']}"),
        ]

    def section(self, spec, p):
        what = "a task or a batch (see Batching)" if spec.has("batching") else "a task"
        units = (" For a batch, u is the units of the whole batch, and the ticks are those of the batch before "
                 "Batching adds its ticks." if spec.has("batching") else "")
        return "\n\n".join([
            f"The ticks that a picker takes to pick a task depend on the units of the task. {rule_text(spec, p)} "
            f"These are the remaining ticks with which a picker begins {what}, instead of "
            f"{ticks_text(spec.pick_ticks)}; the ticks that other sections add come on top of them.{units}",
            f"Each time a picker begins {what}, the ticks that this rule adds to {ticks_text(spec.pick_ticks)}, which "
            "can be 0, are added to its sized ticks.",
        ])

    def pick_rules(self, spec, p):
        return ["The remaining ticks with which a picker begins a task depend on the units of the task (see Sizes)."]

    def picker_report_fields(self, spec, p):
        return ["`<sized>` is its sized ticks (see Sizes)"]

    def shape(self, gen, p, focus):
        if focus:
            for order in gen.orders:
                order.lines = [(item, gen.rnd.randint(1, 8)) for item, _ in order.lines]
