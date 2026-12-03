"""Neighbor resolution: a port must resolve the destination address of a packet before it queues it. A packet whose
out port has not resolved its destination is parked (state PARKED) while a resolution runs for `delay` ticks; a
resolved address stays resolved for `life` ticks, counted from its last use or from its resolution by a parameter
`refresh`."""

from ..core_names import WAITING, address_text, packet_name
from ..feature import Feature
from .linkdown import DOWN

PARKED = "PARKED"
UNRESOLVED = "UNRESOLVED"


class Arp(Feature):
    NAME = "arp"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.running = {}  # (port, address) -> the tick at which its resolution ends, in the order they started
        self.since = {}  # (port, address) -> the tick from which the life of its resolution counts
        self.parked = {}  # (port, address) -> its parked packets
        self.resolves = {}  # port -> resolutions started on it

    def resolved(self, key):
        return key in self.since and self.sim.t - self.since[key] < self.params["life"]

    def out_port(self, packet, route, port):
        sim = self.sim
        key = (port, packet.dst)
        if self.resolved(key):
            if self.params["refresh"] == "USE":
                self.since[key] = sim.t
            return port
        packet.out = port
        parked = self.parked.setdefault(key, [])
        if len(parked) >= self.params["limit"]:
            sim.drop(packet, UNRESOLVED)
            return None
        packet.state = PARKED
        parked.append(packet)
        sim.emit("PARK", packet_name(packet), port.name)
        if key not in self.running:
            self.running[key] = sim.t + self.params["delay"]
            self.resolves[port] = self.resolves.get(port, 0) + 1
            sim.emit("RESOLVE", port.name, address_text(packet.dst))
        return None

    def before_step(self, step):
        if step != "FORWARDING":
            return
        sim = self.sim
        for key in [k for k, end in self.running.items() if end == sim.t]:
            del self.running[key]
            port, address = key
            packets = sorted(self.parked.pop(key, []), key=lambda p: p.number)
            failed = port.state == DOWN
            sim.emit("RESOLVE_FAILED" if failed else "RESOLVED", port.name, address_text(address))
            if not failed:
                self.since[key] = sim.t
            for packet in packets:
                packet.state = WAITING  # the core's transitions take it as a packet that leaves the ingress queue
                if failed:
                    sim.drop(packet, UNRESOLVED)
                else:
                    sim.admit(packet, port)

    def port_fields(self, port):
        return [self.resolves.get(port, 0)]
