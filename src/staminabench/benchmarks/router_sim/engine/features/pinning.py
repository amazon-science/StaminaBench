"""Flow pinning: a packet that takes a route pins its flow (its source and destination addresses) to its out port;
later packets of the flow go to that port without a lookup while the pin is fresh. By parameters, a pin lasts from
its last use or from when it was made, and a ROUTE_SET removes every pin, the pins whose destination matches its
network, or none."""

from ..core_names import matches, packet_name
from ..feature import Feature
from .ecmp import avoided
from .pbr import to_port


class Pinning(Feature):
    NAME = "pinning"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pins = {}  # (source, destination) -> [port, the last tick of the pin]
        self.made = 0
        self.pinned = 0  # packets that went to the port of a pin

    def forward_instead(self, packet):
        sim = self.sim
        flow = (packet.src, packet.dst)
        if flow not in self.pins:
            return False
        port, last = self.pins[flow]
        if sim.t >= last + self.params["idle"] or avoided(sim, port):
            del self.pins[flow]
            return False
        if self.params["refresh"] == "USE":
            self.pins[flow][1] = sim.t
        self.pinned += 1
        sim.emit("PIN", packet_name(packet), port.name)
        to_port(sim, packet, None, port)
        return True

    def out_port(self, packet, route, port):
        if route is not None:  # only a packet that took a route pins its flow
            self.pins[(packet.src, packet.dst)] = [port, self.sim.t]
            self.made += 1
        return port

    def on_route(self, route, fields):
        if self.params["change"] == "ALL":
            self.pins = {}
        elif self.params["change"] == "MATCH":
            self.pins = {flow: pin for flow, pin in self.pins.items()
                         if not matches(flow[1], route.net, route.length)}

    def report(self):
        return [f"PINNED {self.made} {self.pinned}"]
