"""Fair sources: the scheduling policy FAIR, in which the sources (SOURCE) or the flows, pairs of source and
destination (FLOW), of the queued packets take turns at each port in the order of their values, from the one after
that of the last packet that the port began to send."""

from ..core_names import address_text
from ..feature import Feature


class Fairsrc(Feature):
    NAME = "fairsrc"
    POLICIES = ("FAIR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = {}  # port -> the last packet that it began to send, whatever the policy

    def key(self, packet):
        return packet.src if self.params["key"] == "SOURCE" else (packet.src, packet.dst)

    def rank(self, packets, port):
        keys = sorted({self.key(p) for p in packets})
        start = 0
        if port in self.last:
            last = self.key(self.last[port])
            start = next((n for n, k in enumerate(keys) if k > last), 0)
        turn = {k: (n - start) % len(keys) for n, k in enumerate(keys)}
        return sorted(packets, key=lambda p: (turn[self.key(p)], p.seq))

    def on_send(self, port, packet):
        self.last[port] = packet

    def port_fields(self, port):
        return [address_text(self.last[port].src) if port in self.last else "-"]
