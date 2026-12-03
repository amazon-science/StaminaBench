"""Inter-packet gaps: after a port sends a packet, it is in the state GAP and begins no packet for some ticks; by a
parameter, small packets need no gap."""

from ..core_names import IDLE
from ..feature import Feature

GAP = "GAP"
SMALL = 100  # packets of at most this many bytes need no gap under EXEMPT


class Gap(Feature):
    NAME = "gap"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ends = {}  # port -> the tick at whose start its gap ends
        self.ticks = {}  # port -> tally steps in which it was GAP

    def on_sent(self, port, packet):
        if port.state != IDLE or (self.params["small"] == "EXEMPT" and packet.size <= SMALL):
            return
        port.state = GAP
        self.ends[port] = self.sim.t + self.params["gap"]

    def before_step(self, step):
        if step != "TRANSMISSION":
            return
        for port in self.sim.ports:
            if self.ends.get(port) == self.sim.t:
                del self.ends[port]
                if port.state == GAP:
                    port.state = IDLE

    def on_step(self, step):
        if step == "TALLY":
            for port in self.sim.ports:
                if port.state == GAP:
                    self.ticks[port] = self.ticks.get(port, 0) + 1

    def port_fields(self, port):
        return [self.ticks.get(port, 0)]
