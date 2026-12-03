"""Due: an order with the ORDER key `due` that has not terminated at the tally step of its due tick is late; by a
parameter it goes on (KEEP) or it closes (CLOSE). The allocation policy DUE ranks the orders by their due ticks."""

from ..core_names import CLOSED, SHIPPED, TERMINATED
from ..feature import Feature


class Due(Feature):
    NAME = "due"
    ORDER_KEYS = ("due",)
    POLICIES = ("DUE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.due = {}  # order -> its due tick
        self.late = set()

    def on_order(self, order, fields):
        if "due" in fields:
            self.due[order] = int(fields["due"])

    def rank(self, orders):
        return sorted(orders, key=lambda o: (o not in self.due, self.due.get(o, 0), o.number))

    def on_step(self, step):
        if step != "TALLY":
            return
        sim = self.sim
        for order in sim.orders:
            if self.due.get(order) != sim.t or order.state in TERMINATED:
                continue
            self.late.add(order)
            sim.emit("LATE", order.name)
            if self.params["late"] == "CLOSE":
                self.close(order)

    def close(self, order):
        sim = self.sim
        units = {line: line.picked for line in order.lines if line.picked > 0}
        if units:
            sim.ship(order, units)
        if order.state in TERMINATED:
            return
        if order.units() == order.shipped():  # it shipped its last units while it was not OPEN
            sim.terminate(order, SHIPPED)
            return
        sim.emit("CLOSED", order.name)
        sim.terminate(order, CLOSED)
        for task in sim.tasks_of(order):
            sim.drop_task(task)

    def order_fields(self, order):
        if order not in self.late:
            return [0]
        return [(self.sim.t if order.finish is None else order.finish) - self.due[order]]
