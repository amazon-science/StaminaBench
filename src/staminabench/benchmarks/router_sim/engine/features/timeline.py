"""Timeline: at the end of the tally step, a TICK event with the packets (or their bytes, by a parameter) that are
waiting, queued and being sent, at every tick that wrote an ARRIVE, DROP or SENT event (ACTIVE) or whose counts
differ from those of the last TICK event (CHANGE), by a parameter; a TIMELINE line with the number of TICK events and
the largest total."""

from ..core_names import QUEUED, SENDING, WAITING
from ..feature import Feature

TRIGGERS = ("ARRIVE", "DROP", "SENT")


class Timeline(Feature):
    NAME = "timeline"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.seen = 0  # the events written before the end of the last tally step
        self.last = (0, 0, 0)  # the counts of the last TICK event
        self.lines = 0
        self.peak = 0
        self.peak_tick = "-"

    def amount(self, state):
        packets = [p for p in self.sim.packets if p.state == state]
        return len(packets) if self.params["unit"] == "PACKETS" else sum(p.size for p in packets)

    def on_step(self, step):
        if step != "TALLY":
            return
        sim = self.sim
        active = any(event.split()[1] in TRIGGERS for event in sim.events[self.seen:])
        counts = (self.amount(WAITING), self.amount(QUEUED), self.amount(SENDING))
        if active if self.params["when"] == "ACTIVE" else counts != self.last:
            sim.emit("TICK", *counts)
            self.last = counts
            self.lines += 1
            if self.peak_tick == "-" or sum(counts) > self.peak:
                self.peak, self.peak_tick = sum(counts), sim.t
        self.seen = len(sim.events)

    def report(self):
        return [f"TIMELINE {self.lines} {self.peak} {self.peak_tick}"]
