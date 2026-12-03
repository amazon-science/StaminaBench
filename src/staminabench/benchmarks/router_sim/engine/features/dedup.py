"""Duplicates: a packet that arrives with the source, destination and size of a packet that arrived in the last
`window` ticks (by a parameter `scope`, on any port or on the same in port) is dropped right after its ARRIVE event;
by a parameter `count`, every earlier packet counts or only one that is not dropped."""

from ..core_names import DROPPED
from ..feature import Feature
from .linkdown import DOWN

DUPLICATE = "DUPLICATE"


class Arrival:
    def __init__(self, packet, tick):
        self.packet = packet
        self.tick = tick
        self.key = (packet.src, packet.dst, packet.size)  # as they were when it arrived
        self.port_in = packet.port_in


class Dedup(Feature):
    NAME = "dedup"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.arrivals = []  # one per packet that arrived on a port of the router, in the order of their ARRIVE events
        self.dups = {}  # port -> packets dropped DUPLICATE whose in port it is

    def counts(self, earlier, arrival):
        """Whether the earlier arrival makes `arrival` a duplicate."""
        return (earlier.key == arrival.key and earlier.tick > self.sim.t - self.params["window"]
                and (self.params["ports"] == "ANY" or earlier.port_in == arrival.port_in)
                and (self.params["count"] == "ANY" or earlier.packet.state != DROPPED))

    def on_arrive(self, packet):
        sim = self.sim
        arrival = Arrival(packet, sim.t)
        earlier = list(self.arrivals)
        self.arrivals.append(arrival)
        port = sim.port(packet.port_in)
        if port.state == DOWN:
            return  # the link check comes first: linkdown drops it
        if any(self.counts(e, arrival) for e in earlier):
            self.dups[port] = self.dups.get(port, 0) + 1
            sim.drop(packet, DUPLICATE)

    def port_fields(self, port):
        return [self.dups.get(port, 0)]
