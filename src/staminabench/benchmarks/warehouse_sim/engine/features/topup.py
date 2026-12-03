"""Topup: the orders that have started are allocated before the others (all of them, or those of their own
priority)."""

from ..feature import Feature


class Topup(Feature):
    NAME = "topup"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.topups = {}  # order -> allocation steps in which it took part and had started

    def started(self, order):
        if self.params["started"] == "ALLOC":
            return order.alloc() > 0
        return order.need() < order.units()

    def first(self, orders):
        """`orders` with the started ones first, each group in its order."""
        return [o for o in orders if self.started(o)] + [o for o in orders if not self.started(o)]

    def order_order(self, orders):
        for o in orders:
            if self.started(o):
                self.topups[o] = self.topups.get(o, 0) + 1
        if self.params["among"] == "ALL":
            return self.first(orders)
        result = list(orders)
        for prio in sorted({o.prio for o in orders}):
            places = [k for k, o in enumerate(orders) if o.prio == prio]
            for k, o in zip(places, self.first([o for o in orders if o.prio == prio])):
                result[k] = o
        return result

    def order_fields(self, order):
        return [self.topups.get(order, 0)]
