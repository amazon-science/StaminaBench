"""Ingress limits: an in port may have up to `limit` waiting packets; a packet that arrives on a port that has that
many is dropped, or makes one of them be dropped, by a parameter `drop`."""

from ..feature import Feature
from .linkdown import DOWN

INGRESS = "INGRESS"


class Ingresscap(Feature):
    NAME = "ingresscap"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.dropped = {}  # port name -> packets dropped INGRESS whose in port it is

    def on_arrive(self, packet):
        sim = self.sim
        if sim.port(packet.port_in).state == DOWN:
            return  # the link check comes first: linkdown drops it
        waiting = [p for p in sim.waiting_packets() if p.port_in == packet.port_in and p is not packet]
        if len(waiting) < self.params["limit"]:
            return
        self.dropped[packet.port_in] = self.dropped.get(packet.port_in, 0) + 1
        sim.drop(self.victim(packet, waiting), INGRESS)

    def victim(self, packet, waiting):
        """The packet that is dropped: the new one, or one of the waiting packets of its in port."""
        if self.params["drop"] == "HEAD":
            return min(waiting, key=lambda p: p.number)
        if self.params["drop"] == "LOWEST":
            lower = [p for p in waiting if p.prio > packet.prio]
            if lower:
                return max(lower, key=lambda p: (p.prio, p.number))
        return packet

    def port_fields(self, port):
        return [self.dropped.get(port.name, 0)]
