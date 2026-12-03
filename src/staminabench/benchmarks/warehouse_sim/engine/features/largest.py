"""Largest: the allocation policies LARGEST, the orders by their need at the start of the step, the largest first,
and UNITS, by their units, the largest first, then by need, the largest first. By the parameter `prio`, priorities
play no part (NONE), break the ties of size (TIES), or rank the orders first, size ranking within a priority (FIRST).
Ties end with the order numbers."""

from ..feature import Feature


class Largest(Feature):
    NAME = "largest"
    POLICIES = ("LARGEST", "UNITS")

    def size(self, order):
        """The sort key of the size of `order`, the largest first."""
        if self.sim.spec["policy"] == "LARGEST":
            return (-order.need(),)
        return (-order.units(), -order.need())

    def rank(self, orders):
        prio = self.params["prio"]
        if prio == "FIRST":
            return sorted(orders, key=lambda o: (o.prio,) + self.size(o) + (o.number,))
        if prio == "TIES":
            return sorted(orders, key=lambda o: self.size(o) + (o.prio, o.number))
        return sorted(orders, key=lambda o: self.size(o) + (o.number,))
