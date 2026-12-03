"""Warm-up: a port that was not busy with an empty queue in `cold` tally steps in a row is cold; a cold port's next
packet (FIRST), or every packet until a SEND leaves its queue empty (RUN), takes `extra` more ticks."""

from ..core_names import BUSY
from ..feature import Feature


class Warmup(Feature):
    NAME = "warmup"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.count = {port: 0 for port in sim.ports}  # tally steps in a row not busy with an empty queue
        self.cold = set()
        self.slowed = {port: 0 for port in sim.ports}

    def on_send(self, port, packet):
        if port not in self.cold:
            return
        port.left += self.params["extra"]
        self.slowed[port] += 1
        if self.params["which"] == "FIRST" or not port.queue:
            self.cold.remove(port)

    def on_step(self, step):
        if step != "TALLY":
            return
        for port in self.sim.ports:
            if port.state == BUSY or port.queue:
                self.count[port] = 0
                continue
            self.count[port] += 1
            if self.count[port] == self.params["cold"]:
                self.cold.add(port)

    def port_fields(self, port):
        return [self.slowed[port]]
