"""Policing: each port has a bucket of tokens for the packets that arrive on it, which fills at the start of every
forwarding step; a packet that the forwarding step takes and that exceeds the bucket of its in port is dropped, or
demoted to priority 3, by a parameter."""

from ..core_names import packet_name
from ..feature import Feature


class Police(Feature):
    NAME = "police"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.tokens = {port: params["burst"] for port in sim.ports}

    def before_step(self, step):
        if step == "FORWARDING":
            for port in self.sim.ports:
                self.tokens[port] = min(self.params["burst"], self.tokens[port] + self.params["fill"])

    def forward_instead(self, packet):
        port = self.sim.port(packet.port_in)
        if packet.size <= self.tokens[port]:
            self.tokens[port] -= packet.size
            return False
        if self.params["exceed"] == "DEMOTE" and packet.prio < 3:
            packet.prio = 3
            self.sim.emit("DEMOTED", packet_name(packet))
            return False
        self.sim.drop(packet, "POLICED")
        return True

    def port_fields(self, port):
        return [self.tokens[port]]
