"""Utilization: in every tally step, when the busy ticks grow, each picker counts the tally step (from tick 0, or from
the tick of its first PICK event), and whether it was on duty (not AWAY or OFF), BUSY or IDLE. Report lines
`UTIL <picker> <ticks> <duty> <busy> <idle> <rate>` and `UTIL ALL ...`, where the rate is busy over ticks or over
duty, in percent rounded down."""

from ..core_names import BUSY, IDLE
from ..feature import Feature
from .breaks import AWAY
from .shifts import OFF

FIELDS = ("ticks", "duty", "busy", "idle")


class Utilization(Feature):
    NAME = "utilization"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.first = {}  # picker -> the tick of its first PICK event
        self.counts = {p: dict.fromkeys(FIELDS, 0) for p in sim.pickers}

    def on_pick(self, picker, task):
        self.first.setdefault(picker, self.sim.t)

    def before_step(self, step):
        if step != "TALLY":
            return
        for picker in self.sim.pickers:
            if self.params["start"] == "FIRST" and picker not in self.first:
                continue
            counts = self.counts[picker]
            counts["ticks"] += 1
            counts["duty"] += picker.state not in (AWAY, OFF)
            counts["busy"] += picker.state == BUSY
            counts["idle"] += picker.state == IDLE

    def line(self, name, counts):
        base = counts["ticks"] if self.params["base"] == "RUN" else counts["duty"]
        rate = "-" if base == 0 else counts["busy"] * 100 // base
        return " ".join(str(x) for x in ["UTIL", name] + [counts[f] for f in FIELDS] + [rate])

    def report(self):
        total = {f: sum(self.counts[p][f] for p in self.sim.pickers) for f in FIELDS}
        return [self.line(p.name, self.counts[p]) for p in self.sim.pickers] + [self.line("ALL", total)]
