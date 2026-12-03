"""Reprio: a PRIO command sets the priority of an order that has not terminated. A change to a less urgent priority
fails (FAIL), takes effect (KEEP), or takes effect and drops the order's waiting tasks (DROP)."""

from ..core_names import TERMINATED, WAITING
from ..feature import Feature


class Reprio(Feature):
    NAME = "reprio"
    COMMANDS = ("PRIO",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.changes = {}  # order -> its PRIO events

    def command(self, name, fields):
        sim = self.sim
        order = sim.by_name.get(fields["name"])
        prio = int(fields["prio"])
        down = self.params["down"]
        if (order is None or order.state in TERMINATED or prio == order.prio
                or (prio > order.prio and down == "FAIL")):
            sim.emit("PRIO_FAILED", fields["name"])
            return
        lower = prio > order.prio
        order.prio = prio
        self.changes[order] = self.changes.get(order, 0) + 1
        sim.emit("PRIO", order.name, prio)
        aging = sim.feature("aging")
        if aging is not None:
            aging.count[order] = 0
        if lower and down == "DROP":
            for task in sim.tasks_of(order, (WAITING,)):
                sim.drop_task(task)

    def order_fields(self, order):
        return [self.changes.get(order, 0)]
