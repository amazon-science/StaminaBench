"""Duepolicy: the allocation policies SLACK, the orders with a due tick by their slack (due tick - t - work), the
smallest first, and CRITICAL, the orders whose due tick is t or earlier first by due tick, then the others by their
critical ratio, floor((due tick - t) * 10 / work), the smallest first; the orders without a due tick last. The work is
the need (NEED) or the units not yet shipped (UNSHIPPED); ties by number, or by priority then number (`ties`)."""

from ..feature import Feature

WITHOUT = 2  # the group of the orders without a due tick, after the others


class Duepolicy(Feature):
    NAME = "duepolicy"
    POLICIES = ("SLACK", "CRITICAL")

    def work(self, order):
        if self.params["work"] == "NEED":
            return order.need()
        return order.units() - order.shipped()

    def place(self, order):
        """(group, value) of `order` in the ranking, the smallest first."""
        due = self.sim.feature("due").due.get(order)
        t = self.sim.t
        if due is None:
            return (WITHOUT, 0)
        if self.sim.spec["policy"] == "SLACK":
            return (0, due - t - self.work(order))
        if due <= t:
            return (0, due)
        return (1, (due - t) * 10 // self.work(order))

    def rank(self, orders):
        if self.params["ties"] == "PRIORITY":
            return sorted(orders, key=lambda o: self.place(o) + (o.prio, o.number))
        return sorted(orders, key=lambda o: self.place(o) + (o.number,))
