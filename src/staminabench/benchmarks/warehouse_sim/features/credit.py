"""Credit (see engine/features/credit.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import Event, FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.texts import units_text

CUSTOMERS = ("ash", "ashton", "birch", "elm")


def owed_text(spec, p) -> str:
    kept = " and that are not kept out" if p["mode"] == "WAIT" else ""
    amended = (" The units of an order are its units at that moment, after the AMEND commands that took effect "
               "before (see Amendments)." if spec.has("amend") else "")
    return (f"The owed units of a customer are the sum, over its orders that have not terminated{kept}, of their "
            f"units that they have not shipped yet.{amended}")


def reject_text(spec, p) -> str:
    return ("When an ORDER command with the key `cust` takes effect, its order is created and numbered as usual, and "
            "the owed units of its customer, without the new order, plus the units of the new order are compared "
            "with the limit. When they are more than the limit, the order is rejected: the simulator writes "
            "`REJECTED <order>` instead of `PLACED <order> <units>`, and the order terminates at once in the state "
            "`REJECTED`, with the tick of the command as its finish tick. A rejected order has no task and takes no "
            "part in any step, and the items of its lines count as items that an ORDER command named. The ORDER "
            "command of a rejected order has taken effect, so that its customer counts as a customer that an ORDER "
            "command that took effect named, also when all its orders were rejected. Otherwise the order is placed as "
            "usual.")


def wait_text(spec, p) -> str:
    held = (" An order that is kept out can be put on hold and released as any `OPEN` order (see Holds); it is "
            "checked whether it is `OPEN` or `HELD`, and it can be let in while it is `HELD`."
            if spec.has("holds") else "")
    waves = (", when the rules of Waves let it take part" if spec.has("waves") else "")
    shipped = (" (the units of the order are all its units, also those that it shipped while it was kept out, such "
               "as units that arrived from the supplier, see Drop shipping)" if spec.has("dropship") else "")
    amended = (" An AMEND command can change the units of an order that is kept out, and the next check compares "
               "its units as they then are." if spec.has("amend") else "")
    return "\n\n".join([
        "When an ORDER command with the key `cust` takes effect, the owed units of its customer, without the new "
        "order, plus the units of the new order are compared with the limit. When they are more than the limit, the "
        "order is placed as usual, and right after its `PLACED` event the simulator writes `CREDIT <order>`: the "
        "order is kept out. An order that is kept out stays in the state `OPEN`, but it takes no part in the "
        "allocation step, and its wait grows as for any `OPEN` order. Otherwise the order is placed as usual and "
        "is not kept out, whatever other orders of its customer are kept out.",
        "At the start of every allocation step, before the orders that take part are ranked, the orders that are "
        "kept out are checked one by one, in the order of their numbers. When the owed units of the order's "
        "customer plus the units of the order are at most the limit" + shipped + ", the order is let in: the simulator writes "
        "`CREDIT_OK <order>`, the order is no longer kept out, and it takes part in this allocation step and the "
        f"next ones as any other order{waves}. An order that is let in counts in the owed units of its customer for the "
        "orders checked after it in the same step. An order that is let in is never kept out again, even when the "
        "owed units of its customer later grow above the limit. An order that terminates while it is kept out is "
        "no longer kept out." + held + amended,
    ])


class CreditDef(FeatureDef):
    NAME = "credit"
    TITLE = "Credit"
    ADDED = ("Orders can now belong to customers, with the key `cust` of the ORDER command, and each customer has "
             "a credit limit")
    RESTRICTS_ORDERS = True

    def sample_params(self, spec, rnd):
        return {"mode": rnd.choice(("REJECT", "WAIT")), "limit": rnd.randint(6, 14)}

    def param_changes(self, spec, p, rnd):
        mode = "WAIT" if p["mode"] == "REJECT" else "REJECT"
        limit = rnd.choice([v for v in range(6, 15) if v != p["limit"] and abs(v - p["limit"]) <= 4])
        return [
            ParamChange("mode", mode, "An order that would take its customer over the credit limit is now kept out "
                        "of the allocation step until it fits" if mode == "WAIT" else
                        "An order that would take its customer over the credit limit is now rejected"),
            ParamChange("limit", limit, f"The credit limit of a customer is now {units_text(limit)}, instead of "
                                        f"{units_text(p['limit'])}"),
        ]

    def section(self, spec, p):
        head = ("An order whose ORDER command has the key `cust` belongs to the customer that the key names; an order "
                "without the key belongs to no customer, and the rules of this section do not apply to it. Every "
                f"customer has a credit limit of {units_text(p['limit'])}. " + owed_text(spec, p))
        body = reject_text(spec, p) if p["mode"] == "REJECT" else wait_text(spec, p)
        return "\n\n".join([head, body])

    def order_keys(self, spec, p):
        return [("cust=<customer>", "The key `cust`, when present, is the name of the customer of the order, a word "
                                    "of lowercase letters (see Credit).")]

    def events(self, spec, p):
        if p["mode"] == "REJECT":
            return [Event("REJECTED", "order", "The order was rejected, as it would take its customer over the "
                                               "credit limit.")]
        return [Event("CREDIT", "order", "The order is kept out of the allocation step, as it would take its "
                                         "customer over the credit limit."),
                Event("CREDIT_OK", "order", "The order that was kept out fits in the credit limit and is let in.")]

    def states(self, spec, p):
        if p["mode"] == "REJECT":
            return [("REJECTED", "its ORDER command was rejected, as it would take its customer over the credit "
                                 "limit (see Credit)")]
        return []

    def order_rules(self, spec, p):
        if p["mode"] == "REJECT":
            return ["An order whose customer has no credit left for it is rejected instead of placed: it is created "
                    "and numbered, and the simulator writes `REJECTED <order>` instead of `PLACED <order> <units>` "
                    "(see Credit)."]
        return []

    def alloc_rules(self, spec, p):
        if p["mode"] == "WAIT":
            return ["An order that is kept out by the credit of its customer takes no part (see Credit)."]
        return []

    def step_notes(self, spec, p):
        if p["mode"] == "WAIT":
            return {"ALLOCATION": ["The allocation step begins with the check of the orders that are kept out (see "
                                   "Credit)."]}
        return {}

    def report_lines(self, spec, p):
        over = "rejected" if p["mode"] == "REJECT" else "kept out when they were placed"
        return ["A line per customer that an ORDER command that took effect named, in alphabetical order: "
                "`CUSTOMER <customer> <orders> <over> <shipped> <owed>`, where orders is the number of its orders, "
                f"over the number of its orders that were {over}, shipped the sum of the shipped units of its orders "
                "at the end, the `<shipped>` fields of their ORDER lines, and owed its owed units at the end."]

    def order_tokens(self, gen, p, order, focus):
        if gen.chance(0.85 if focus else 0.35):
            return [f"cust={gen.rnd.choice(CUSTOMERS)}"]
        return []
