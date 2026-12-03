"""Putaway: a lot that a RECEIVE command creates offers nothing until a picker has put it away (stored it)."""

from ..core_names import IDLE, lot_name
from ..feature import Feature

STORING = "STORING"


class Putaway(Feature):
    NAME = "putaway"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.unstored = set()  # lots of RECEIVE commands that are not yet stored
        self.waiting = []  # lots whose putaway task waits, by lot number
        self.storing = {}  # STORING picker -> [its lot, its remaining ticks]
        self.stored = {p: 0 for p in sim.pickers}

    def on_receive(self, lot, fields):
        self.unstored.add(lot)
        self.wait(lot)

    def wait(self, lot):
        self.waiting.append(lot)
        self.waiting.sort(key=lambda x: x.number)

    def usable(self, lot, line):
        return lot not in self.unstored

    def work_instead(self, picker, task):
        if not self.waiting or (task is not None and self.params["order"] == "LAST"):
            return False
        lot = self.waiting.pop(0)
        picker.state = STORING
        self.storing[picker] = [lot, self.params["ticks"]]
        self.sim.emit("PUTAWAY", picker.name, lot_name(lot))
        return True

    def before_command(self, name, fields):
        """A BREAK command that names a STORING picker stops its putaway first, so that the picker is IDLE."""
        if name != "BREAK":
            return
        picker = self.sim.picker_by_name.get(fields["picker"])
        if picker in self.storing:
            self.wait(self.storing.pop(picker)[0])
            picker.state = IDLE

    def on_step(self, step):
        if step != "COMPLETION":
            return
        for picker in self.sim.pickers:
            if picker not in self.storing:
                continue
            work = self.storing[picker]
            work[1] -= 1
            if work[1] == 0:
                del self.storing[picker]
                self.unstored.discard(work[0])
                picker.state = IDLE
                self.stored[picker] += 1
                self.sim.emit("STORED", picker.name, lot_name(work[0]))

    def picker_fields(self, picker):
        return [self.stored[picker]]
