"""Topup (see engine/features/topup.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange


def started_text(spec, p) -> str:
    if p["started"] == "ALLOC":
        way = ", or units on the way (see Drop shipping)" if spec.has("dropship") else ""
        return (f"An order has started when it has allocated units: units of tasks that are waiting or being "
                f"picked{way}; an order whose units are all needed, picked or shipped has not started.")
    return ("An order has started when its need is smaller than its units, that is, when it has allocated, picked "
            "or shipped units.")


def among_text(p) -> str:
    if p["among"] == "ALL":
        return ("The started orders go before all the others, whatever their priorities: the simulator allocates "
                "first the started orders, in the order of the ranking, then the other orders, in the order of the "
                "ranking.")
    return ("A started order goes only before the orders of its own priority: for each priority, the simulator takes "
            "the places that the orders of that priority hold in the ranking and puts the same orders into these "
            "places, first the started ones, then the others, each group in the order of the ranking. So each "
            "place keeps an order of the same priority. For example, when the ranking is b, d, a, c, where b and d "
            "have priority 1, a and c priority 2, and only d and c have started, the orders are allocated in the "
            "order d, b, c, a.")


def ranking_text(spec) -> str:
    if not spec.has("rush"):
        return "The ranking is the order in which the orders would be allocated without this rule."
    return ("The ranking is the order of the allocation policy, in which the rushed orders are ranked like any "
            "other order: this rule comes before the rule of Rush orders, and after it the rushed orders move ahead "
            "of all the others (see Rush orders), so that an order that has started never goes before a rushed "
            "order.")


class TopupDef(FeatureDef):
    NAME = "topup"
    TITLE = "Top-ups"
    ADDED = "Orders that have started are now topped up before the others in the allocation step"

    def sample_params(self, spec, rnd):
        return {"among": rnd.choice(("ALL", "SAME")), "started": rnd.choice(("ANY", "ALLOC"))}

    def param_changes(self, spec, p, rnd):
        among = "SAME" if p["among"] == "ALL" else "ALL"
        started = "ALLOC" if p["started"] == "ANY" else "ANY"
        return [
            ParamChange("among", among, "Started orders now go only before the orders of their own priority"
                        if among == "SAME" else "Started orders now go before all the other orders"),
            ParamChange("started", started, "An order has now started only when it has allocated units"
                        if started == "ALLOC" else
                        "An order has now started when it has allocated, picked or shipped units"),
        ]

    def section(self, spec, p):
        return "\n\n".join([
            "At the start of every allocation step, once the orders that take part are ranked, the orders that have "
            "started are topped up first. " + ranking_text(spec) + " " + started_text(spec, p) + " " + among_text(p),
            "Whether an order has started is decided once, at the start of the step, for every order that takes "
            "part: what it takes during the step does not move it.",
        ])

    def alloc_rules(self, spec, p):
        ahead = ", but not ahead of the rushed orders" if spec.has("rush") else ""
        return [f"Before the first order is allocated, the orders that have started move ahead in this ranking{ahead} "
                "(see Top-ups)."]

    def order_report_fields(self, spec, p):
        return ["`<topups>` is the number of allocation steps in which the order took part and had started"]
