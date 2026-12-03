"""Capacity: the warehouse holds at most `cap` units; a RECEIVE command that does not fit keeps only the units that
fit, or is refused."""

from ..feature import Feature


class Capacity(Feature):
    NAME = "capacity"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.turned = 0  # OVERFLOW or REFUSED events
        self.units = 0  # units turned away

    def room(self):
        if self.params["count"] == "FREE":
            held = sum(lot.free() for lot in self.sim.lots)
        else:
            held = sum(lot.qty for lot in self.sim.lots)
        return max(0, self.params["cap"] - held)

    def receive_units(self, fields, units):
        room = self.room()
        if units <= room:
            return units
        self.turned += 1
        if self.params["mode"] == "REFUSE":
            self.units += units
            self.sim.emit("REFUSED", fields["item"], units)
            return 0
        self.units += units - room
        self.sim.emit("OVERFLOW", fields["item"], units - room)
        return room

    def report(self):
        return [f"CAPACITY {self.turned} {self.units}"]
