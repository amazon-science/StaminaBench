"""Holds: a HOLD command puts an open order on hold (the state HELD, not terminal) and a RELEASE command opens it
again. A held order takes no part in the allocation step, does not ship and no picker takes its waiting tasks."""

from ..core_names import OPEN, WAITING
from ..feature import Feature

HELD = "HELD"


class Holds(Feature):
    NAME = "holds"
    COMMANDS = ("HOLD", "RELEASE")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.held = {}  # order -> tally steps in which it was HELD

    def command(self, name, fields):
        sim = self.sim
        order = sim.by_name.get(fields["name"])
        before = OPEN if name == "HOLD" else HELD
        if order is None or order.state != before:
            sim.emit("HOLD_FAILED", fields["name"])
            return
        if name == "RELEASE":
            order.state = OPEN
            sim.emit("RELEASED", order.name)
            return
        order.state = HELD
        sim.emit("HELD", order.name)
        if self.params["tasks"] == "DROP":
            for task in sim.tasks_of(order, (WAITING,)):
                sim.drop_task(task)

    def can_take(self, picker, task):
        return task.order.state != HELD

    def on_step(self, step):
        if step == "TALLY":
            for order in self.sim.orders:
                if order.state == HELD:
                    self.held[order] = self.held.get(order, 0) + 1

    def order_fields(self, order):
        return [self.held.get(order, 0)]
