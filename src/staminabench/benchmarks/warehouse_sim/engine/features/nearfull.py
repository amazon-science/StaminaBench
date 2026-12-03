"""Nearfull: the allocation policies NEAR (the orders closest to complete first: by the thousandths of their units that
they still need, or that are not yet picked) and FEWEST (the orders with the fewest short lines first, then the
smallest need); ties by number, or by priority then number."""

from ..feature import Feature


class Nearfull(Feature):
    NAME = "nearfull"
    POLICIES = ("NEAR", "FEWEST")

    def missing(self, order):
        """The thousandths of the units of `order` that it still needs (NEED), or that are not yet picked (PICK)."""
        units = order.need() + (order.alloc() if self.params["basis"] == "PICK" else 0)
        return units * 1000 // order.units()

    def short_lines(self, order):
        sim = self.sim
        return sum(1 for line in order.lines if line.need() > 0 and sim.available(line) < line.need())

    def rank(self, orders):
        tie = (lambda o: o.prio) if self.params["tie"] == "PRIORITY" else (lambda o: 0)
        if self.sim.spec["policy"] == "NEAR":
            return sorted(orders, key=lambda o: (self.missing(o), tie(o), o.number))
        return sorted(orders, key=lambda o: (self.short_lines(o), o.need(), tie(o), o.number))
