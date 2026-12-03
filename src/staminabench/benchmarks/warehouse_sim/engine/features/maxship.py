"""Maxship: an order (or each of its lines) ships at most `max` units in one shipping step; the rest waits."""

from ..feature import Feature


class Maxship(Feature):
    NAME = "maxship"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.cutting = None  # the order whose shipment the maximum cut in ship_units, until it ships
        self.capped = {}  # order -> shipments that the maximum cut

    def ship_units(self, order, units):
        top = self.params["max"]
        if self.params["per"] == "LINE":
            cut = {line: min(k, top) for line, k in units.items()}
        else:
            cut, left = {}, top
            for line in sorted(units, key=lambda line: line.index):
                k = min(units[line], left)
                if k > 0:
                    cut[line] = k
                left -= k
        self.cutting = order if sum(cut.values()) < sum(units.values()) else None
        return cut

    def on_ship(self, order, units):
        if self.cutting is order:
            self.capped[order] = self.capped.get(order, 0) + 1
        self.cutting = None

    def on_step(self, step):
        """A cut order that a later rule kept from shipping stays uncut: a shipment outside the shipping step, such
        as that of a late order that closes (due), is never cut."""
        if step == "SHIPPING":
            self.cutting = None

    def order_fields(self, order):
        return [self.capped.get(order, 0)]
