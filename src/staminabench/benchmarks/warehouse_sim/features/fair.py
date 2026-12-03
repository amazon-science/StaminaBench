"""Fair (see engine/features/fair.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange
from staminabench.benchmarks.warehouse_sim.features.credit import CUSTOMERS
from staminabench.benchmarks.warehouse_sim.features.prorata import scarce

COUNT_SUMMARIES = {
    "START": "Under `FAIR`, the orders are now ranked by the counts of their customers at the start of the step",
    "NEED": "Under `FAIR`, the ranking is now made one order at a time, and each order ranked adds its need to the "
            "count of its customer",
}
ALONE_SUMMARIES = {
    "OWN": "Under `FAIR`, an order without a customer now counts as a customer of its own",
    "LAST": "Under `FAIR`, the orders without a customer now come after all the orders of customers",
}


def count_text(p) -> str:
    if p["alone"] == "OWN":
        return ("Every customer has a count: the sum of the units of all the `ALLOC` events of its orders since the "
                "start of the run. An order without a customer counts as a customer of its own for this section: "
                "its count is the sum of the units of its own `ALLOC` events.")
    return ("Every customer has a count: the sum of the units of all the `ALLOC` events of its orders since the start "
            "of the run. An order without a customer has no count.")


class FairDef(FeatureDef):
    NAME = "fair"
    TITLE = "Fair allocation"
    REQUIRES = ("credit",)
    POLICIES = ("FAIR",)
    ADDED = ("The new allocation policy `FAIR`, which ranks the orders by the units allocated so far to their "
             "customers, the fewest first, is added, and the allocation policy is now `FAIR`")

    def sample_params(self, spec, rnd):
        return {"count": rnd.choice(("START", "NEED")), "alone": rnd.choice(("OWN", "LAST"))}

    def param_changes(self, spec, p, rnd):
        count = "NEED" if p["count"] == "START" else "START"
        alone = "LAST" if p["alone"] == "OWN" else "OWN"
        return [ParamChange("count", count, COUNT_SUMMARIES[count]),
                ParamChange("alone", alone, ALONE_SUMMARIES[alone])]

    def section(self, spec, p):
        return "\n\n".join([
            count_text(p) + " The units of an `ALLOC` event count when the event is written, whatever happens to "
            "its task later: the count of a customer never goes down, also when a task is dropped or an order "
            "terminates, and it counts the orders of the customer in every state.",
            "With this section, the allocation policy can also be `FAIR`, which ranks the orders by the counts of "
            "their customers, the smallest first. The Allocation section gives the policy in force and how it "
            "breaks ties.",
        ])

    def policy_summary(self, spec, p, policy):
        return "`FAIR`, which ranks the orders by the counts of their customers, the smallest first"

    def policy_text(self, spec, p):
        if p["alone"] == "OWN":
            who = "the orders"
            last = ""
        else:
            who = "the orders that belong to a customer"
            last = (" After all of them come the orders without a customer, ranked by their numbers, the smallest "
                    "first.")
        if p["count"] == "START":
            rank = (f"The allocation policy is `FAIR`: {who} are ranked by the counts of their customers at the start "
                    "of the step (see Fair allocation), the smallest first, and orders of equal counts by their "
                    "numbers, the smallest first. The orders of one customer have the same count, so they come in "
                    "the order of their numbers.")
        else:
            rank = (f"The allocation policy is `FAIR`: {who} are ranked one at a time. Each customer starts with its "
                    "count at the start of the step (see Fair allocation). The next order of the ranking is the "
                    "order not yet ranked whose customer has the smallest count, and of orders of equal counts the "
                    "one with the smallest number; once it is ranked, its need at the start of the step is added to "
                    "the count of its customer, for the rest of the ranking only. For example, when customer x has "
                    "a count of 2 and orders 3 and 5, with needs of 4 and 1, and customer y a count of 3 and order "
                    "4, the ranking is 3, 4, 5: after order 3 the count of x is 6, more than the 3 of y.")
        return (rank + last + " The ranking is made once, at the start of the step: the units that the orders take "
                "during the step count for the rankings of the next steps.")

    def report_lines(self, spec, p):
        return ["A line per customer that an ORDER command that took effect named, in alphabetical order: `FAIR "
                "<customer> <count>`, with its count at the end (see Fair allocation)."]

    def shape(self, gen, p, focus):
        """In focus, scarce stock and smaller orders, so that several orders of a customer fit its credit."""
        scarce(gen, focus)
        if focus:
            for o in gen.orders:
                if gen.chance(0.6):
                    o.lines = [(item, max(1, qty // 2)) for item, qty in o.lines]

    def order_tokens(self, gen, p, order, focus):
        if focus and not any(t.startswith("cust=") for t in order.tokens) and gen.chance(0.8):
            return [f"cust={gen.rnd.choice(CUSTOMERS[:2])}"]
        return []
