"""Consolidate: the open orders of a customer (credit's key `cust`), or those placed in the same window of ticks, form
a group; an order of a group ships only in a shipping step at whose start the shipping rule lets every order of
its group ship. With ALONE, orders of priority 1 are in no group."""

from ..core_names import OPEN
from ..feature import Feature


class Consolidate(Feature):
    NAME = "consolidate"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.kept = {}  # order -> shipping steps in which its group kept it from shipping

    def group_key(self, order):
        """The key of the group of the open `order`, or None when it is in no group."""
        credit = self.sim.feature("credit")
        if order not in credit.customer or order in credit.kept:
            return None
        if self.params["urgent"] == "ALONE" and order.prio == 1:
            return None
        if self.params["group"] == "WINDOW":
            return credit.customer[order], order.created // self.params["window"]
        return (credit.customer[order],)

    def ready(self, order):
        """Whether the shipping rule lets `order` ship."""
        if order.picked() == 0:
            return False
        return self.sim.spec["ship"] == "PARTIAL" or (order.need() == 0 and order.alloc() == 0)

    def ship_order(self, orders):
        groups = {}
        for order in self.sim.orders:
            key = self.group_key(order) if order.state == OPEN else None
            if key is not None:
                groups.setdefault(key, []).append(order)
        kept = set()
        for members in groups.values():
            if all(self.ready(o) for o in members):
                continue
            for order in members:
                if self.ready(order):
                    kept.add(order)
                    self.kept[order] = self.kept.get(order, 0) + 1
        return [o for o in orders if o not in kept]

    def order_fields(self, order):
        return [self.kept.get(order, 0)]
