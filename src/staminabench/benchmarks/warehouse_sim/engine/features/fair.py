"""Fair: the allocation policy FAIR ranks the orders by the units allocated so far in the run to their customer (credit's
key `cust`), the fewest first. Orders without a customer are each their own customer (OWN) or come last (LAST). With
NEED, the ranking is made one order at a time, and each order ranked counts its need for its customer."""

from ..feature import Feature


class Fair(Feature):
    NAME = "fair"
    POLICIES = ("FAIR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.units = {}  # customer name, or an order without a customer -> units of its ALLOC events

    def owner(self, order):
        return self.sim.feature("credit").customer.get(order, order)

    def on_alloc(self, task):
        key = self.owner(task.order)
        self.units[key] = self.units.get(key, 0) + task.units

    def rank(self, orders):
        alone = [o for o in orders if self.owner(o) is o] if self.params["alone"] == "LAST" else []
        ranked = [o for o in orders if o not in alone]
        counts = {self.owner(o): self.units.get(self.owner(o), 0) for o in ranked}
        if self.params["count"] == "START":
            ranked.sort(key=lambda o: (counts[self.owner(o)], o.number))
        else:
            left, ranked = ranked, []
            while left:
                order = min(left, key=lambda o: (counts[self.owner(o)], o.number))
                left.remove(order)
                ranked.append(order)
                counts[self.owner(order)] += order.need()
        return ranked + sorted(alone, key=lambda o: o.number)

    def report(self):
        credit = self.sim.feature("credit")
        return [f"FAIR {customer} {self.units.get(customer, 0)}" for customer in sorted(credit.orders)]
