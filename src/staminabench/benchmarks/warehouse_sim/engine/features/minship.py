"""Minship: an order ships only when it has at least `min` picked units, or when it will get no more of them."""

from ..feature import Feature


class Minship(Feature):
    NAME = "minship"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.short = {}  # order -> shipping steps in which the minimum kept it from shipping

    def can_ship(self, order):
        if order.picked() >= self.params["min"] or order.need() == 0 and (
                self.params["rest"] == "NEED" or order.alloc() == 0):
            return True
        self.short[order] = self.short.get(order, 0) + 1
        return False

    def order_fields(self, order):
        return [self.short.get(order, 0)]
