"""Aging (see engine/features/aging.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange


def clock_text(p) -> str:
    if p["clock"] == "WAIT":
        return ("The aging count of each such order whose need is 1 or more grows by 1, so that it counts the tally "
                "steps in which the wait of the order grew; the aging count of such an order whose need is 0 stays "
                "as it is.")
    return "The aging count of each such order grows by 1, whatever its need."


def reset_text(p) -> str:
    if p["reset"] == "ALLOC":
        return (" The aging count of an order also becomes 0 each time one of its lines takes units in an allocation "
                "step, when the `ALLOC` event is written.")
    return " No other rule of this section changes the aging count: an order that takes units goes on aging."


def prio_text(spec) -> str:
    if spec.has("reprio"):
        return (" A `PRIO` command that takes effect also sets the aging count of its order to 0 (see Priority "
                "changes), and the order then ages from its new priority.")
    return ""


class AgingDef(FeatureDef):
    NAME = "aging"
    TITLE = "Aging"
    ADDED = "Orders of priority 2 or 3 now age: an order that waits long enough becomes more urgent"

    def sample_params(self, spec, rnd):
        return {"every": rnd.randint(3, 6), "clock": rnd.choice(("WAIT", "AGE")),
                "reset": rnd.choice(("PROMOTE", "ALLOC"))}

    def param_changes(self, spec, p, rnd):
        clock = "AGE" if p["clock"] == "WAIT" else "WAIT"
        reset = "ALLOC" if p["reset"] == "PROMOTE" else "PROMOTE"
        every = rnd.choice([v for v in range(3, 7) if v != p["every"]])
        return [
            ParamChange("clock", clock, "The aging count of an order now grows in every tally step, whatever its need"
                        if clock == "AGE" else "The aging count of an order now grows only while its need is 1 or "
                                               "more"),
            ParamChange("reset", reset, "The aging count of an order is now also reset when the order takes units"
                        if reset == "ALLOC" else "The aging count of an order is now reset only when it is promoted"),
            ParamChange("every", every, f"An order is now promoted when its aging count reaches {every} instead of "
                                        f"{p['every']}"),
        ]

    def section(self, spec, p):
        ranked = (" The allocation policy `PRIORITY` thus ranks a promoted order by its new priority from the "
                  "allocation step of the next tick on." if spec.policy == "PRIORITY" else "")
        return "\n\n".join([
            "Every order has an aging count, which is 0 when the order is placed. In the tally step, after the waits "
            "and the busy ticks grow, the simulator takes the orders in the state `OPEN` whose priority is 2 or 3, "
            f"one after another in the order of their numbers. {clock_text(p)} When the aging count of an order "
            f"reaches {p['every']}, the order is promoted: its priority becomes 1 more urgent, so that 3 becomes 2 "
            "and 2 becomes 1, its aging count becomes 0, and the simulator writes `PROMOTE <order> <prio>`, with "
            "its new priority." + reset_text(p) + prio_text(spec),
            "The aging count of an order of priority 1, and of an order in any other state than `OPEN`, does not "
            "grow" + ("" if spec.has("reprio") else ", so an order is promoted at most twice") + ". From its promotion on, the new priority is the priority "
            "of the order for every rule that reads priorities." + ranked,
        ])

    def events(self, spec, p):
        return [Event("PROMOTE", "order, prio", "The order was promoted to the priority.")]

    def order_rules(self, spec, p):
        return ["The priority of an order can become more urgent later (see Aging)."]

    def step_notes(self, spec, p):
        return {"TALLY": ["Then orders age (see Aging)."]}

    def order_report_fields(self, spec, p):
        return ["`<prio>` is the priority of the order at the end"]
