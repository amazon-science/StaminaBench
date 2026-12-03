"""Docks: at most `docks` orders ship in one shipping step, which takes the orders in the order of a parameter."""

from ..feature import Feature


class Docks(Feature):
    NAME = "docks"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.used = 0  # orders that shipped in this shipping step
        self.full = 0  # shipping steps in which every dock was used
        self.waits = 0

    def ship_order(self, orders):
        if self.params["order"] == "PRIORITY":
            return sorted(orders, key=lambda o: (o.prio, o.number))
        if self.params["order"] == "LARGEST":
            return sorted(orders, key=lambda o: (-o.picked(), o.number))
        return orders

    def before_step(self, step):
        if step == "SHIPPING":
            self.used = 0

    def ship_instead(self, order, units):
        if self.used < self.params["docks"]:
            return False
        self.waits += 1
        self.sim.emit("WAIT", order.name)
        return True

    def on_ship(self, order, units):
        self.used += 1

    def on_step(self, step):
        if step == "SHIPPING" and self.used >= self.params["docks"]:
            self.full += 1

    def report(self):
        return [f"DOCKS {self.full} {self.waits}"]
