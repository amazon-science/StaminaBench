"""Packing: an order ships only when it is packed; a packing station packs a few orders at a time, each for some
ticks, and an order is packed again before each shipment."""

from ..feature import Feature


class Packing(Feature):
    NAME = "packing"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ends = {}  # order being packed -> the tick at which its packing ends
        self.packed = set()  # orders packed since their last shipment
        self.waiting = []  # orders that wait for packing in this shipping step
        self.packs = {}  # order -> number of PACK events

    def before_step(self, step):
        if step != "SHIPPING":
            return
        self.waiting = []
        for order in sorted((o for o, end in self.ends.items() if end == self.sim.t), key=lambda o: o.number):
            del self.ends[order]
            self.packed.add(order)
            self.sim.emit("PACKED", order.name)

    def ship_units(self, order, units):
        if not units or order in self.packed:
            return units
        if order not in self.ends:
            self.waiting.append(order)
        return {}

    def on_ship(self, order, units):
        self.packed.discard(order)

    def on_terminate(self, order):
        self.ends.pop(order, None)
        self.packed.discard(order)

    def on_step(self, step):
        if step != "SHIPPING":
            return
        for order in sorted(self.waiting, key=self.rank_key):
            if len(self.ends) >= self.params["slots"]:
                break
            self.ends[order] = self.sim.t + self.params["ticks"]
            self.packs[order] = self.packs.get(order, 0) + 1
            self.sim.emit("PACK", order.name)

    def rank_key(self, order):
        """The order in which the orders that wait for packing start packing."""
        if self.params["order"] == "PRIORITY":
            return order.prio, order.number
        return (order.number,)

    def order_fields(self, order):
        return [self.packs.get(order, 0)]
