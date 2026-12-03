"""Idlework: a picker that stays idle for `after` picking steps in a row does a sweep of `ticks` ticks, in the state
SWEEP; by a parameter the sweep finds a lost unit of the item of its last task, and it stops early when tasks wait."""

from ..core_names import IDLE, lot_name
from ..feature import Feature

SWEEP = "SWEEP"


class Idlework(Feature):
    NAME = "idlework"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {p: 0 for p in sim.pickers}  # picking steps in a row at whose end the picker was IDLE
        self.began = {}  # sweeping picker -> the tick at which its sweep began
        self.item = {}  # picker -> the item of the last task it finished
        self.sweeps = {p: 0 for p in sim.pickers}

    def on_picked(self, picker, task):
        self.item[picker] = task.lot.item

    def on_step(self, step):
        sim = self.sim
        if step == "PICKING":
            for p in sim.pickers:
                self.count[p] = self.count[p] + 1 if p.state == IDLE else 0
            for p in sim.pickers:
                if p.state == IDLE and self.count[p] == self.params["after"]:
                    p.state = SWEEP
                    self.count[p] = 0
                    self.began[p] = sim.t
                    self.sweeps[p] += 1
                    sim.emit("SWEEP", p.name)
        elif step == "COMPLETION":
            for p in sim.pickers:
                if p in self.began and sim.t - self.began[p] == self.params["ticks"]:
                    self.end(p)

    def before_step(self, step):
        if step == "PICKING" and self.params["stop"] == "STOP" and self.sim.waiting_tasks():
            for p in self.sim.pickers:
                if p in self.began:
                    self.end(p)

    def before_command(self, name, fields):
        picker = self.sim.picker_by_name.get(fields["picker"]) if name == "BREAK" else None
        if picker in self.began:
            self.end(picker)

    def end(self, picker):
        sim = self.sim
        del self.began[picker]
        picker.state = IDLE
        sim.emit("SWEPT", picker.name)
        if self.params["find"] == "NONE" or picker not in self.item:
            return
        lot = max(sim.lots_of(self.item[picker]), key=lambda lot: (lot.qty, -lot.number))
        lot.qty += 1
        sim.emit("FOUND", picker.name, lot_name(lot))

    def picker_fields(self, picker):
        return [self.sweeps[picker]]
