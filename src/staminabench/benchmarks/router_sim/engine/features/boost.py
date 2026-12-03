"""Priority aging: in the tally step, a queued (or, by a parameter, also a waiting) packet whose wait is a multiple of
`every` moves one priority up, up to priority 1 or only to 2 by a parameter."""

from ..core_names import QUEUED, WAITING, packet_name
from ..feature import Feature


class Boost(Feature):
    NAME = "boost"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.boosts = {}  # packet -> the times it moved up
        self.top = 1 if params["reach"] == "ONE" else 2  # the highest priority that a packet moves up to

    def on_step(self, step):
        if step != "TALLY":
            return
        states = (QUEUED,) if self.params["scope"] == "QUEUED" else (WAITING, QUEUED)
        for packet in self.sim.packets:
            if (packet.state in states and packet.prio > self.top and packet.wait > 0
                    and packet.wait % self.params["every"] == 0):
                packet.prio -= 1
                self.boosts[packet] = self.boosts.get(packet, 0) + 1
                self.sim.emit("BOOST", packet_name(packet), packet.prio)

    def packet_fields(self, packet):
        return [self.boosts.get(packet, 0)]
