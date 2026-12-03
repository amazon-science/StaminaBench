"""Customers (see engine/features/customers.py)."""

from staminabench.benchmarks.warehouse_sim.features.base import FeatureDef, ParamChange

FEW_CUSTOMERS = ("ash", "birch")  # names of credit's customers, so that the orders of a customer meet often


def orders_text(n: int) -> str:
    return "1 order" if n == 1 else f"{n} orders"


def take_part_text(n: int) -> str:
    return "1 order of each customer takes part" if n == 1 else f"{n} orders of each customer take part"


def customer_token(gen, order, focus: bool):
    """For a feature that acts on the orders of a customer: in focus, a `cust` key for most orders that credit gave
    none, from a few customers."""
    if focus and not any(t.startswith("cust=") for t in order.tokens) and gen.chance(0.8):
        return [f"cust={gen.rnd.choice(FEW_CUSTOMERS)}"]
    return []


def credit_waits(spec) -> bool:
    return spec.has("credit") and spec.param("credit", "mode") == "WAIT"


def before_text(spec) -> str:
    """What happens at the start of the allocation step before the max."""
    steps = []
    if credit_waits(spec):
        steps.append("after the check of the orders that are kept out (see Credit)")
    if spec.has("waves"):
        steps.append("after the wave of a wave tick (see Waves)")
    return "".join(f"{s}, " for s in steps)


def rank_text(p) -> str:
    if p["rank"] == "URGENT":
        return ("These orders are ranked by priority, the orders of priority 1 first, then those of priority 2, then "
                "those of priority 3, and orders of equal priority by their numbers, the smallest first; the "
                "priority that counts is the priority of the order at the start of the step.")
    return "These orders are ranked by their numbers, the smallest first, so that the oldest orders come first."


class CustomersDef(FeatureDef):
    NAME = "customers"
    TITLE = "Customers"
    REQUIRES = ("credit",)
    ADDED = "Only the first orders of each customer now take part in an allocation step"
    RESTRICTS_ORDERS = True

    def sample_params(self, spec, rnd):
        return {"max": rnd.choice((1, 2)), "rank": rnd.choice(("OLDEST", "URGENT"))}

    def param_changes(self, spec, p, rnd):
        top = 3 - p["max"]
        rank = "URGENT" if p["rank"] == "OLDEST" else "OLDEST"
        return [
            ParamChange("max", top, f"At most {take_part_text(top).replace(' take', ' now take')} in an "
                                    f"allocation step, instead of {orders_text(p['max'])}"),
            ParamChange("rank", rank, "The orders of a customer that take part in an allocation step are now its "
                                      "most urgent ones" if rank == "URGENT" else
                                      "The orders of a customer that take part in an allocation step are now its "
                                      "oldest ones"),
        ]

    def section(self, spec, p):
        n = p["max"]
        return "\n\n".join([
            f"At most {take_part_text(n)} in an allocation step. The orders of a customer "
            "are the orders that belong to it by the key `cust` (see Credit). Orders that belong to no customer are "
            "not limited by this section.",
            f"At the start of every allocation step, {before_text(spec)}before the orders that take part are "
            "ranked, the simulator takes, for each customer, the orders of the customer that would take part in the "
            "step by every other rule: the orders in the state `OPEN` whose need is 1 or more and that no rule of "
            f"another section keeps out of the step. {rank_text(p)} "
            + ("The first order in this ranking takes" if n == 1 else f"The first {n} orders in this ranking take")
            + " part in the step as usual. The others take no part in this step: the maximum keeps them out. Orders in "
            "any other state, and orders that another rule keeps out, do not count.",
            "Which orders the maximum keeps out is decided once, at the start of the step, for the whole step: an "
            "order that takes part stays in the step even when it takes nothing, and an order that the maximum "
            "keeps out does not take part later in the step, even when the orders of its customer before it take "
            "their whole need. The allocation policy and every other rule on the order of the step rank only the "
            "orders that take part. An order that the maximum keeps out stays in the state `OPEN`: its wait grows as "
            "for any `OPEN` order, and it is counted again at the start of the next allocation step.",
        ])

    def alloc_rules(self, spec, p):
        return [f"At most {take_part_text(p['max'])} (see Customers)."]

    def step_notes(self, spec, p):
        return {"ALLOCATION": [f"At the start of the step, {before_text(spec)}before the orders are ranked, the "
                               "orders of each customer beyond its maximum are kept out (see Customers)."]}

    def report_lines(self, spec, p):
        return ["A line per customer that an ORDER command that took effect named, in alphabetical order: `ACCOUNT "
                "<customer> <shipped> <maxed>`, where shipped is the number of its orders in the state `SHIPPED` at "
                "the end, and maxed is the number of times that the maximum kept one of its orders out of an "
                "allocation step, counting each order in each step (see Customers)."]

    def order_tokens(self, gen, p, order, focus):
        return customer_token(gen, order, focus)
