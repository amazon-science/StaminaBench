"""Byte quotas: the packets of a source address may enter queues with at most `quota` bytes over the run. When the
forwarding step takes a packet whose source would go beyond (by a parameter `edge`, or whose source is at the quota
already), it is dropped. By a parameter `count`, every packet that entered a queue counts, or only those that were
not dropped after that."""

from ..core_names import DROPPED, address_text
from ..feature import Feature
from .nat import original_source

QUOTA = "QUOTA"


class Quota(Feature):
    NAME = "quota"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entered = {}  # source -> (packet, its size then) of its packets that entered a queue
        self.dropped = {}  # source -> its packets dropped QUOTA

    def used(self, source):
        return sum(size for packet, size in self.entered.get(source, [])
                   if self.params["count"] == "FORWARD" or packet.state != DROPPED)

    def forward_instead(self, packet):
        source = original_source(self.sim, packet)
        used = self.used(source)
        over = used + packet.size > self.params["quota"] if self.params["edge"] == "HARD" else (
            used >= self.params["quota"])
        if not over:
            return False
        self.dropped[source] = self.dropped.get(source, 0) + 1
        self.sim.drop(packet, QUOTA)
        return True

    def on_queue(self, packet):
        self.entered.setdefault(original_source(self.sim, packet), []).append((packet, packet.size))

    def report(self):
        sources = sorted(set(self.entered) | set(self.dropped))
        return [f"QUOTA {address_text(s)} {self.used(s)} {self.dropped.get(s, 0)}" for s in sources]
