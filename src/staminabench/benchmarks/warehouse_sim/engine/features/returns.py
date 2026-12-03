"""Returns: a RETURN command brings shipped units of a line of an order back to stock as a new lot. With KEEP they stay
shipped units and count as returned; with REPLACE, an open order needs them again. A qty above what the line can
return fails (FAIL) or is cut to it (CUT)."""

from ..core_names import OPEN, lot_name
from ..feature import Feature


class Returns(Feature):
    NAME = "returns"
    COMMANDS = ("RETURN",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.kept = {}  # line -> its returned units that are still shipped units
        self.total = {}  # order -> the units that returns brought back from it

    def returnable(self, line):
        return line.shipped - self.kept.get(line, 0)

    def command(self, name, fields):
        sim = self.sim
        order = sim.by_name.get(fields["name"])
        lines = [line for line in order.lines if line.item == fields["item"]] if order is not None else []
        units = min(int(fields["qty"]), self.returnable(lines[0])) if lines else 0
        if units == 0 or (units < int(fields["qty"]) and self.params["excess"] == "FAIL"):
            sim.emit("RETURN_FAILED", fields["name"], fields["item"])
            return
        line = lines[0]
        lot = sim.new_lot(line.item, units)
        sim.emit("RETURN", order.name, lot_name(lot), lot.item, units)
        self.total[order] = self.total.get(order, 0) + units
        if self.params["mode"] == "REPLACE" and order.state == OPEN:
            line.shipped -= units
        else:
            self.kept[line] = self.kept.get(line, 0) + units

    def order_fields(self, order):
        return [self.total.get(order, 0)]
