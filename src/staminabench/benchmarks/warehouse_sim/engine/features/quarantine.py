"""Quarantine: a received lot offers nothing for some ticks; then it is cleared, or it fails and its units are
scrapped."""

from ..core_names import lot_name
from ..feature import Feature


class Quarantine(Feature):
    NAME = "quarantine"
    RECEIVE_KEYS = ("qc",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.until = {}  # lot -> the tick at which its quarantine ends, while it is in quarantine
        self.fails = set()  # lots in quarantine whose RECEIVE command has qc=fail
        self.failed = set()  # lots that failed their quarantine
        self.cleared = 0
        self.scrapped = 0

    def on_receive(self, lot, fields):
        if self.params["which"] == "ALL" or "qc" in fields:
            self.until[lot] = self.sim.t + self.params["ticks"]
            if fields.get("qc") == "fail":
                self.fails.add(lot)

    def usable(self, lot, line):
        return lot not in self.until and lot not in self.failed

    def on_step(self, step):
        if step != "COMPLETION":
            return
        sim = self.sim
        for lot in sim.lots:
            if self.until.get(lot) != sim.t:
                continue
            del self.until[lot]
            if lot in self.fails:
                units = lot.free()
                lot.qty -= units
                self.failed.add(lot)
                self.scrapped += units
                sim.emit("FAILED", lot_name(lot), units)
            else:
                self.cleared += 1
                sim.emit("CLEARED", lot_name(lot))

    def report(self):
        return [f"QUARANTINE {self.cleared} {len(self.failed)} {self.scrapped}"]
