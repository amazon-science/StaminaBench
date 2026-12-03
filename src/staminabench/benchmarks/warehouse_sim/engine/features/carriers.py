"""Carriers: orders ship only at the pickup ticks of the carriers, every `period` ticks from tick `first`."""

from ..feature import Feature


class Carriers(Feature):
    NAME = "carriers"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ready = set()  # orders that wrote READY since they were placed or last shipped
        self.missed = {}  # order -> shipping steps in which it did not ship because no carrier came

    def pickup(self):
        t, first = self.sim.t, self.params["first"]
        return t >= first and (t - first) % self.params["period"] == 0

    def ship_instead(self, order, units):
        if self.pickup() or (self.params["express"] == "YES" and order.prio == 1):
            return False
        self.missed[order] = self.missed.get(order, 0) + 1
        if self.params["ready"] == "YES" and order not in self.ready:
            self.ready.add(order)
            self.sim.emit("READY", order.name)
        return True

    def on_ship(self, order, units):
        self.ready.discard(order)

    def order_fields(self, order):
        return [self.missed.get(order, 0)]
