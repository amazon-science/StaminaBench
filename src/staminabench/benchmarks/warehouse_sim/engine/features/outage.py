"""Outage: an OUTAGE command stops the warehouse for some ticks: the allocation and picking steps do not take place,
and a busy picker keeps its task with its remaining ticks standing still (HOLD) or hands it back at once (HANDBACK).
A second OUTAGE during one extends it to the later end (LATER), adds its ticks (ADD) or fails (FAIL)."""

from ..core_names import BUSY
from ..feature import Feature


class Outage(Feature):
    NAME = "outage"
    COMMANDS = ("OUTAGE",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.until = None  # while the warehouse is down: the tick at which the outage ends
        self.outages = 0  # outages that began
        self.down = 0  # tally steps at which the warehouse was down
        self.stood = 0  # pairs of a completion step and a busy picker whose remaining ticks stood still
        self.handed = 0  # busy pickers that handed their task back

    def command(self, name, fields):
        sim = self.sim
        ticks = int(fields["ticks"])
        if self.until is None:
            self.until = sim.t + ticks
            self.outages += 1
            sim.emit("DOWN", self.until)
            if self.params["busy"] == "HANDBACK":
                for picker in sim.pickers:
                    if picker.state == BUSY:
                        self.hand_back(picker)
            return
        again = self.params["again"]
        if again == "FAIL":
            sim.emit("OUTAGE_FAILED", self.until)
            return
        self.until = max(self.until, sim.t + ticks) if again == "LATER" else self.until + ticks
        sim.emit("DOWN", self.until)

    def hand_back(self, picker):
        """`picker` hands its task back; a pending break (breaks AFTER) begins at once."""
        sim = self.sim
        sim.requeue(picker)
        self.handed += 1
        breaks = sim.feature("breaks")
        if breaks is not None and picker in breaks.pending:
            breaks.begin(picker, breaks.pending.pop(picker))

    def skips_step(self, step):
        return self.until is not None and step in ("ALLOCATION", "PICKING")

    def stands_still(self, picker):
        return self.until is not None

    def before_step(self, step):
        if step != "COMPLETION":
            return
        sim = self.sim
        if self.until == sim.t:
            self.until = None
            sim.emit("UP")
        elif self.until is not None:
            self.stood += sum(p.state == BUSY for p in sim.pickers)

    def on_step(self, step):
        if step == "TALLY" and self.until is not None:
            self.down += 1

    def report(self):
        return [f"OUTAGES {self.outages} {self.down} {self.stood} {self.handed}"]
