"""Picker statistics: at the end, a PICKS line per picker with its PICK events, the units of the tasks it finished,
the different orders (or items) of those tasks, its idle tally steps and its longest run of idle (or busy) tally
steps. The states are counted at the start of the tally step, with the busy ticks."""

from ..core_names import BUSY, IDLE
from ..feature import Feature


class Pickerstats(Feature):
    NAME = "pickerstats"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.begun = {p: 0 for p in sim.pickers}  # PICK events of the picker
        self.units = {p: 0 for p in sim.pickers}  # units of the tasks it finished
        self.kinds = {p: set() for p in sim.pickers}  # the orders (or items) of the tasks it finished
        self.idle = {p: 0 for p in sim.pickers}  # tally steps in which it was IDLE
        self.run = {p: 0 for p in sim.pickers}  # tally steps in a row, up to the last one, in the state of the run
        self.longest = {p: 0 for p in sim.pickers}

    def on_pick(self, picker, task):
        self.begun[picker] += 1

    def on_task_picked(self, task):
        picker = task.picker
        self.units[picker] += task.units
        self.kinds[picker].add(task.order if self.params["count"] == "ORDERS" else task.lot.item)

    def before_step(self, step):
        if step != "TALLY":
            return
        state = IDLE if self.params["run"] == "IDLE" else BUSY
        for p in self.sim.pickers:
            if p.state == IDLE:
                self.idle[p] += 1
            self.run[p] = self.run[p] + 1 if p.state == state else 0
            self.longest[p] = max(self.longest[p], self.run[p])

    def report(self):
        return [f"PICKS {p.name} {self.begun[p]} {self.units[p]} {len(self.kinds[p])} {self.idle[p]} {self.longest[p]}"
                for p in self.sim.pickers]
