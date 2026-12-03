"""Fatigue: a picker that has finished `tasks` tasks since it was last rested is tired and takes longer to pick; it
is rested by a break, an off-duty stretch or `rest` idle ticks in a row."""

from ..core_names import IDLE
from ..feature import Feature
from .breaks import AWAY
from .shifts import OFF


class Fatigue(Feature):
    NAME = "fatigue"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.base = {p: 0 for p in sim.pickers}  # the tasks the picker had finished when it was last rested
        self.tired = set()
        self.idle = {p: 0 for p in sim.pickers}  # tally steps in a row in which the picker was IDLE
        self.before = {}  # picker -> its state at the start of the completion step
        self.times = {p: 0 for p in sim.pickers}  # TIRED events

    def count(self, picker):
        return picker.done - self.base[picker]

    def pick_ticks(self, picker, task, ticks):
        if picker not in self.tired:
            return ticks
        if self.params["mode"] == "ONE":
            return ticks + 1
        return ticks + self.count(picker) - self.params["tasks"] + 1

    def rest(self, picker):
        self.base[picker] = picker.done
        if picker in self.tired:
            self.tired.discard(picker)
            self.sim.emit("RESTED", picker.name)

    def before_step(self, step):
        if step == "COMPLETION":
            self.before = {p: p.state for p in self.sim.pickers}

    def on_step(self, step):
        sim = self.sim
        if step == "COMPLETION":
            for picker in sim.pickers:
                was = self.before[picker]
                if was in (AWAY, OFF) and picker.state != was:  # came back from a break, or on duty
                    self.rest(picker)
                elif picker not in self.tired and self.count(picker) >= self.params["tasks"]:
                    self.tired.add(picker)
                    self.times[picker] += 1
                    sim.emit("TIRED", picker.name)
        elif step == "TALLY":
            for picker in sim.pickers:
                if picker.state != IDLE:
                    self.idle[picker] = 0
                    continue
                self.idle[picker] += 1
                if self.idle[picker] == self.params["rest"]:
                    self.rest(picker)

    def picker_fields(self, picker):
        return [self.times[picker]]
