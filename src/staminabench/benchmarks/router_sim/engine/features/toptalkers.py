"""Top talkers: the bytes and packets of every address, as the source (SOURCE) or the destination (DESTINATION) of
the packets, by a parameter, counted at their SENT events (SENT) or their ARRIVE events (ARRIVED), by another; TOP
lines for the `top` addresses with the most bytes, ties by address value, with their share of all bytes."""

from ..core_names import address_text
from ..feature import Feature


class Toptalkers(Feature):
    NAME = "toptalkers"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.bytes = {}  # address -> its bytes
        self.packets = {}  # address -> its packets

    def count(self, packet):
        address = packet.src if self.params["key"] == "SOURCE" else packet.dst
        self.bytes[address] = self.bytes.get(address, 0) + packet.size
        self.packets[address] = self.packets.get(address, 0) + 1

    def on_packet(self, packet, fields):
        if self.params["count"] == "ARRIVED":  # its ARRIVE event comes right after this hook
            self.count(packet)

    def on_sent(self, port, packet):
        if self.params["count"] == "SENT":
            self.count(packet)

    def report(self):
        total = sum(self.bytes.values())
        ranked = sorted(self.bytes, key=lambda a: (-self.bytes[a], a))[:self.params["top"]]
        return [f"TOP {address_text(a)} {self.bytes[a]} {self.packets[a]} {100 * self.bytes[a] // total}"
                for a in ranked]
