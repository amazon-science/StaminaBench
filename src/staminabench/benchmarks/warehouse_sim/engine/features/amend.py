"""Amend: an AMEND command sets the units ordered of a line of an open order, or adds a line to it."""

from ..core_names import OPEN, PICKING, SHIPPED, WAITING
from ..feature import Feature


class Amend(Feature):
    NAME = "amend"
    COMMANDS = ("AMEND",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.amended = 0
        self.failed = 0
        self.dropped = 0  # waiting tasks that cuts dropped

    def command(self, name, fields):
        sim = self.sim
        order = sim.by_name.get(fields["name"])
        item, qty = fields["item"], int(fields["qty"])
        if order is None or order.state != OPEN or not self.amend(order, item, qty):
            self.failed += 1
            sim.emit("AMEND_FAILED", fields["name"])
            return
        self.amended += 1
        sim.emit("AMENDED", order.name, item, qty)
        if order.units() == order.shipped():
            sim.terminate(order, SHIPPED)

    def amend(self, order, item, qty):
        """Whether the amend takes effect; when it does, the order is changed."""
        lines = [line for line in order.lines if line.item == item]
        if not lines:
            if self.params["new"] == "FAIL":
                return False
            from ..core import Line  # here, as the core imports the features
            order.lines.append(Line(order, len(order.lines), item, qty))
            self.sim.items.add(item)
            return True
        line = lines[0]
        tasks = [task for task in self.sim.tasks_of(order) if task.line is line]
        kept = (line.picked + line.shipped + sum(task.units for task in tasks if task.state == PICKING)
                + sum(f.uncut_units(line) for f in self.sim.features))
        if qty < kept:
            return False
        cut = line.qty - qty
        if cut > line.need():
            if self.params["cut"] == "REFUSE":
                return False
            for task in sorted((t for t in tasks if t.state == WAITING), key=lambda t: -t.number):
                if line.need() >= cut:
                    break
                self.sim.drop_task(task)
                self.dropped += 1
        line.qty = qty
        return True

    def report(self):
        return [f"AMENDS {self.amended} {self.failed} {self.dropped}"]
