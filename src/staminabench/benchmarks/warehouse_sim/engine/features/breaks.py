"""Breaks: a BREAK command sends a picker on a break of some ticks; it takes no task until it comes back."""

from ..core_names import BUSY, IDLE
from ..feature import Feature

AWAY = "AWAY"


class Breaks(Feature):
    NAME = "breaks"
    COMMANDS = ("BREAK",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.back_at = {}  # picker -> the tick at which its break ends, while it is away
        self.pending = {}  # busy picker -> the ticks of the break that begins when it finishes its task
        self.away = {p: 0 for p in sim.pickers}

    def command(self, name, fields):
        sim = self.sim
        picker = sim.picker_by_name.get(fields["picker"])
        ticks = int(fields["ticks"])
        if picker is None or picker.state == AWAY or picker in self.pending:
            sim.emit("BREAK_FAILED", fields["picker"])
            return
        if picker.state == BUSY and self.params["mode"] == "AFTER":
            self.pending[picker] = ticks
            return
        if picker.state == BUSY:
            sim.requeue(picker)
        self.begin(picker, ticks)

    def begin(self, picker, ticks):
        picker.state = AWAY
        self.back_at[picker] = self.sim.t + ticks
        self.sim.emit("BREAK", picker.name, ticks)

    def on_picked(self, picker, task):
        if picker in self.pending:
            self.begin(picker, self.pending.pop(picker))

    def on_drop(self, task, was):
        picker = task.picker
        if was == "PICKING" and picker in self.pending:
            self.begin(picker, self.pending.pop(picker))

    def on_step(self, step):
        if step == "COMPLETION":
            for picker in self.sim.pickers:
                if picker.state == AWAY and self.back_at[picker] == self.sim.t:
                    del self.back_at[picker]
                    picker.state = IDLE
                    self.sim.emit("BACK", picker.name)
        elif step == "TALLY":
            for picker in self.sim.pickers:
                if picker.state == AWAY:
                    self.away[picker] += 1

    def picker_fields(self, picker):
        return [self.away[picker]]
