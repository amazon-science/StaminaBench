"""Order log: at the end, a LIFE line per order with the ticks of its PLACED event, its first ALLOC event, the last
allocation step that left its need at 0, its first SHIP event and its finish, and its number of SHIP events; as ticks
or as ticks since its ORDER command, in order number order or by finish tick."""

from ..feature import Feature


class Orderlog(Feature):
    NAME = "orderlog"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.placed = {}  # order -> the tick of its PLACED event
        self.first_alloc = {}  # order -> the tick of its first ALLOC event
        self.allocated = {}  # order -> the tick of the last allocation step that left its need at 0
        self.first_ship = {}  # order -> the tick of its first SHIP event
        self.ships = {}  # order -> its SHIP events

    def on_placed(self, order):
        self.placed[order] = self.sim.t

    def on_alloc(self, task):
        self.first_alloc.setdefault(task.order, self.sim.t)

    def on_allocated(self, order):
        if order.need() == 0:
            self.allocated[order] = self.sim.t

    def on_ship(self, order, units):
        self.first_ship.setdefault(order, self.sim.t)
        self.ships[order] = self.ships.get(order, 0) + 1

    def line(self, order):
        base = order.created if self.params["times"] == "SPAN" else 0

        def tick(t):
            return "-" if t is None else str(t - base)
        placed = self.placed.get(order)
        fields = [order.name, "-" if placed is None else str(placed), tick(self.first_alloc.get(order)),
                  tick(self.allocated.get(order)), tick(self.first_ship.get(order)), tick(order.finish),
                  str(self.ships.get(order, 0))]
        return "LIFE " + " ".join(fields)

    def report(self):
        orders = list(self.sim.orders)
        if self.params["order"] == "FINISH":
            orders.sort(key=lambda o: (o.finish is None, o.finish or 0, o.number))
        return [self.line(o) for o in orders]
