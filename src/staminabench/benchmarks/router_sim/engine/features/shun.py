"""Shunning: every drop of a packet is a strike of its source address (by a parameter `count`, every drop or only the
drops FULL and PUSHED); a source with `limit` strikes in the last `window` ticks is shunned for `hold` ticks, and the
packets that arrive from it (by a parameter `block`, or to it) are dropped right after their ARRIVE event."""

from ..core_names import FULL, PUSHED, address_text
from ..feature import Feature
from .linkdown import DOWN
from .nat import original_source

SHUNNED = "SHUNNED"


class Shun(Feature):
    NAME = "shun"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.strikes = {}  # address -> the ticks of its strikes
        self.shuns = {}  # address -> times it was shunned
        self.until = {}  # shunned address -> the last tick of its shun

    def on_drop(self, packet, was, reason):
        if reason == SHUNNED or (self.params["count"] == "QUEUE" and reason not in (FULL, PUSHED)):
            return
        sim = self.sim
        source = original_source(sim, packet)
        ticks = self.strikes.setdefault(source, [])
        ticks.append(sim.t)
        recent = sum(1 for tick in ticks if tick > sim.t - self.params["window"])
        if source in self.until or recent < self.params["limit"]:
            return
        self.until[source] = sim.t + self.params["hold"] - 1
        self.shuns[source] = self.shuns.get(source, 0) + 1
        sim.emit("SHUN", address_text(source), self.until[source])

    def on_arrive(self, packet):
        sim = self.sim
        if sim.port(packet.port_in).state == DOWN:
            return  # the link check comes first: linkdown drops it
        if packet.src in self.until or (self.params["block"] == "BOTH" and packet.dst in self.until):
            sim.drop(packet, SHUNNED)

    def on_step(self, step):
        if step != "TALLY":
            return
        for address in sorted(a for a, until in self.until.items() if until == self.sim.t):
            del self.until[address]
            self.sim.emit("UNSHUN", address_text(address))

    def report(self):
        return [f"OFFENDER {address_text(a)} {len(ticks)} {self.shuns.get(a, 0)}"
                for a, ticks in sorted(self.strikes.items())]
