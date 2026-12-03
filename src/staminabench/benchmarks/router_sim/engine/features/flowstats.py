"""Flow statistics: a report line per flow of packets, by a parameter a source and a destination (ONEWAY) or two
addresses in either direction (BOTHWAYS), with its packets, those sent and dropped and the bytes sent, in the order
that a parameter gives (FIRST, ADDRESS or COUNT)."""

from dataclasses import dataclass

from ..core_names import DROPPED, SENT, address_text
from ..feature import Feature


@dataclass
class Flow:
    first: int  # the number of its first packet
    packets: int = 0
    sent: int = 0
    dropped: int = 0
    bytes: int = 0


class Flowstats(Feature):
    NAME = "flowstats"

    def addresses(self, packet):
        """The first and the second address of the flow of `packet`."""
        if self.params["pair"] == "BOTHWAYS":
            return min(packet.src, packet.dst), max(packet.src, packet.dst)
        return packet.src, packet.dst

    def report(self):
        flows = {}
        for packet in self.sim.packets:
            flow = flows.setdefault(self.addresses(packet), Flow(packet.number))
            flow.packets += 1
            if packet.state == SENT:
                flow.sent += 1
                flow.bytes += packet.size
            elif packet.state == DROPPED:
                flow.dropped += 1
        order = self.params["order"]
        if order == "FIRST":
            items = sorted(flows.items(), key=lambda item: item[1].first)
        elif order == "ADDRESS":
            items = sorted(flows.items(), key=lambda item: item[0])
        else:  # COUNT
            items = sorted(flows.items(), key=lambda item: (-item[1].packets, item[1].first))
        return [f"FLOW {address_text(a)} {address_text(b)} {f.packets} {f.sent} {f.dropped} {f.bytes}"
                for (a, b), f in items]
