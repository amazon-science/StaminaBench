"""Anti-starvation: a queued packet whose age (its wait, ALL, or its queued ticks, QUEUED) is at least `limit` is
starving, and a port that may send a starving packet takes one before any other packet, whatever the scheduling
policy and the low-latency queue: the oldest first, ties by queue order. By a parameter, it does so every time
(ALWAYS), or not right after it began to send a starving packet (ALTERNATE)."""

from ..core_names import QUEUED
from ..feature import Feature


class Starve(Feature):
    NAME = "starve"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.queued = {}  # packet -> the tally steps in which it was QUEUED
        self.starved = {port: 0 for port in sim.ports}  # starving packets that the port began to send
        self.last = {}  # port -> whether the last packet that it began to send was starving

    def age(self, packet):
        return packet.wait if self.params["scope"] == "ALL" else self.queued.get(packet, 0)

    def starving(self, packet):
        return self.age(packet) >= self.params["limit"]

    def before_step(self, step):
        if step == "TALLY":
            for packet in self.sim.packets:
                if packet.state == QUEUED:
                    self.queued[packet] = self.queued.get(packet, 0) + 1

    def send_order(self, packets, port):
        if self.params["streak"] == "ALTERNATE" and self.last.get(port, False):
            return packets
        starving = sorted((p for p in packets if self.starving(p)), key=lambda p: (-self.age(p), p.seq))
        return starving + [p for p in packets if not self.starving(p)]

    def on_send(self, port, packet):
        self.last[port] = self.starving(packet)
        if self.last[port]:
            self.starved[port] += 1

    def port_fields(self, port):
        return [self.starved[port]]
