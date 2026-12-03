"""Shifts: every picker works shifts of `length` ticks with `gap` ticks off duty after each; a picker that is off
duty takes no task."""

from ..core_names import BUSY, IDLE, PICKING
from ..feature import Feature

OFF = "OFF"


class Shifts(Feature):
    NAME = "shifts"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        # on-duty picker -> the tick at which its shift ends; the first shift of picker k is longer by k x stagger
        self.ends = {p: params["length"] + p.index * params["stagger"] for p in sim.pickers}
        self.due = set()  # pickers whose shift ended and that go off duty once they are idle
        self.back = {}  # off-duty picker -> the tick at which it comes back on duty
        self.off = {p: 0 for p in sim.pickers}

    def go_off(self, picker):
        self.due.discard(picker)
        picker.state = OFF
        self.back[picker] = self.sim.t + self.params["gap"]
        self.sim.emit("OFF", picker.name)

    def end_shift(self, picker):
        del self.ends[picker]
        if picker.state == IDLE:
            self.go_off(picker)
            return
        if picker.state == BUSY and self.params["busy"] == "HANDBACK":
            self.sim.requeue(picker)
            breaks = self.sim.feature("breaks")
            if breaks is not None and picker in breaks.pending:  # the pending break comes first
                self.due.add(picker)
                breaks.begin(picker, breaks.pending.pop(picker))
            else:
                self.go_off(picker)
            return
        self.due.add(picker)  # busy and finishing its task, or away on a break

    def before_command(self, name, fields):
        """A break of an off-duty picker ends its off-duty stretch and begins a new shift."""
        if name != "BREAK":
            return
        picker = self.sim.picker_by_name.get(fields["picker"])
        if picker is not None and picker.state == OFF:
            del self.back[picker]
            self.ends[picker] = self.sim.t + self.params["length"]

    def on_picked(self, picker, task):
        if picker in self.due and picker.state == IDLE:
            self.go_off(picker)

    def on_drop(self, task, was):
        if was == PICKING and task.picker in self.due and task.picker.state == IDLE:
            self.go_off(task.picker)

    def on_step(self, step):
        sim = self.sim
        if step == "COMPLETION":
            for picker in sim.pickers:
                if picker.state == OFF:
                    if self.back[picker] == sim.t:
                        del self.back[picker]
                        picker.state = IDLE
                        self.ends[picker] = sim.t + self.params["length"]
                        sim.emit("ON", picker.name)
                elif picker in self.due:
                    if picker.state == IDLE:
                        self.go_off(picker)
                elif self.ends[picker] == sim.t:
                    self.end_shift(picker)
        elif step == "TALLY":
            for picker in sim.pickers:
                if picker.state == OFF:
                    self.off[picker] += 1

    def picker_fields(self, picker):
        return [self.off[picker]]
