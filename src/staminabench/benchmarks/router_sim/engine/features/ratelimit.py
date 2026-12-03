"""Source limits: in a window of `window` ticks, at most `count` packets may arrive from one source (or for one pair
of source and destination); a packet beyond that is dropped right after its ARRIVE event."""

from ..core_names import address_text
from ..feature import Feature
from .linkdown import DOWN

LIMITED = "LIMITED"


class Ratelimit(Feature):
    NAME = "ratelimit"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.passed = {}  # key -> the ticks at which its packets passed the check
        self.drops = {}  # key -> its packets dropped LIMITED

    def key(self, packet):
        return (packet.src,) if self.params["scope"] == "SOURCE" else (packet.src, packet.dst)

    def first_tick(self):
        """The first tick whose passed packets count at this tick."""
        t, w = self.sim.t, self.params["window"]
        return t - t % w if self.params["windows"] == "FIXED" else t - w + 1

    def on_arrive(self, packet):
        sim = self.sim
        if sim.port(packet.port_in).state == DOWN:
            return  # the link check comes first: linkdown drops it
        key = self.key(packet)
        ticks = self.passed.setdefault(key, [])
        first = self.first_tick()
        if sum(1 for tick in ticks if tick >= first) >= self.params["count"]:
            self.drops[key] = self.drops.get(key, 0) + 1
            sim.drop(packet, LIMITED)
            return
        ticks.append(sim.t)

    def report(self):
        return [" ".join(["LIMITED"] + [address_text(a) for a in key] + [str(n)])
                for key, n in sorted(self.drops.items())]
