"""Waitpolicy: the allocation policies STARVED, the starved orders (waiting time at least `limit`) first by number,
then the others by priority, then number, and WAIT, the orders by their waiting time, the largest first, ties by
priority, then number. The waiting time is the order's wait (TOTAL) or its waiting streak (STREAK): the tally steps in
which its wait grew since the last allocation step in which it took units."""

from ..feature import Feature


class Waitpolicy(Feature):
    NAME = "waitpolicy"
    POLICIES = ("STARVED", "WAIT")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.base = {}  # order -> its wait when a line of it last took units

    def on_alloc(self, task):
        self.base[task.order] = task.order.wait

    def waited(self, order):
        if self.params["measure"] == "TOTAL":
            return order.wait
        return order.wait - self.base.get(order, 0)

    def rank(self, orders):
        if self.sim.spec["policy"] == "WAIT":
            return sorted(orders, key=lambda o: (-self.waited(o), o.prio, o.number))
        limit = self.params["limit"]
        return sorted(orders, key=lambda o: (0, 0, o.number) if self.waited(o) >= limit else (1, o.prio, o.number))
