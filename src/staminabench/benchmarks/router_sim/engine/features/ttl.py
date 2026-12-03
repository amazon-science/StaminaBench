"""Hop limits: a PACKET key `ttl`; the forwarding step lowers it, and a packet whose ttl reaches 0 is dropped, with a
reply to its source by a parameter."""

from ..core_names import address_text, packet_name  # noqa: F401
from ..feature import Feature

REPLY_SIZE = 64


class Ttl(Feature):
    NAME = "ttl"
    PACKET_KEYS = ("ttl",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.ttl = {}  # packet -> its ttl, for packets that have one
        self.dropped = 0
        self.replies = 0

    def on_packet(self, packet, fields):
        if "ttl" in fields:
            self.ttl[packet] = int(fields["ttl"])

    def forward_instead(self, packet):
        if packet not in self.ttl:
            return False
        self.ttl[packet] -= 1
        if self.ttl[packet] > 0:
            return False
        sim = self.sim
        sim.drop(packet, "TTL")
        self.dropped += 1
        if self.params["reply"] == "SEND":
            reply = sim.new_packet(packet.port_in, packet.dst, packet.src, REPLY_SIZE, self.params["rprio"])
            self.replies += 1
            sim.emit("REPLY", packet_name(reply), packet_name(packet))
        return True

    def packet_fields(self, packet):
        return [self.ttl[packet] if packet in self.ttl else "-"]

    def report(self):
        return [f"TTL {self.dropped} {self.replies}"]
