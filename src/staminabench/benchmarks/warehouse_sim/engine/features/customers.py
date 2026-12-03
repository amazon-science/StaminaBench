"""Customers: at most `max` orders of a customer (credit's key `cust`) take part in an allocation step: the first of
those that would take part by every other rule, by number (OLDEST) or by priority, then number (URGENT)."""

from ..core_names import OPEN, SHIPPED
from ..feature import Feature


class Customers(Feature):
    NAME = "customers"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.kept = set()  # orders that the max keeps out of the current allocation step
        self.maxed = {}  # customer -> the times that the max kept one of its orders out of an allocation step

    def rank_key(self, order):
        if self.params["rank"] == "URGENT":
            return order.prio, order.number
        return (order.number,)

    def before_step(self, step):
        if step != "ALLOCATION":
            return
        sim = self.sim
        customer = sim.feature("credit").customer
        by_customer = {}
        for order in sim.orders:
            if (order in customer and order.state == OPEN and order.need() > 0
                    and all(f.takes_part(order) for f in sim.features if f is not self)):
                by_customer.setdefault(customer[order], []).append(order)
        self.kept = set()
        for name, orders in by_customer.items():
            over = sorted(orders, key=self.rank_key)[self.params["max"]:]
            self.kept.update(over)
            self.maxed[name] = self.maxed.get(name, 0) + len(over)

    def on_step(self, step):
        if step == "ALLOCATION":
            self.kept = set()

    def takes_part(self, order):
        return order not in self.kept

    def report(self):
        credit = self.sim.feature("credit")
        lines = []
        for name in sorted(credit.orders):
            shipped = sum(1 for o, c in credit.customer.items() if c == name and o.state == SHIPPED)
            lines.append(f"ACCOUNT {name} {shipped} {self.maxed.get(name, 0)}")
        return lines
