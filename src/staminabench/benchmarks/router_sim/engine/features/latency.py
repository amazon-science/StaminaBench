"""Latency: the latency of every sent packet, its finish tick minus the tick at which it was created (CREATED) or
first entered a queue (QUEUED), by a parameter; per port the largest latency of the packets that it sent and, by a
parameter, their mean rounded down (MEAN) or their median (MEDIAN)."""

from ..feature import Feature


class Latency(Feature):
    NAME = "latency"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entered = {}  # packet -> the tick of its first FORWARD event
        self.latency = {}  # packet -> its latency, once sent
        self.by_port = {}  # port -> the latencies of the packets that it sent

    def on_queue(self, packet):
        self.entered.setdefault(packet, self.sim.t)

    def on_sent(self, port, packet):
        start = packet.created if self.params["start"] == "CREATED" else self.entered[packet]
        self.latency[packet] = self.sim.t - start
        self.by_port.setdefault(port, []).append(self.latency[packet])

    def packet_fields(self, packet):
        return [self.latency.get(packet, "-")]

    def port_fields(self, port):
        values = sorted(self.by_port.get(port, []))
        if not values:
            return ["-", "-"]
        if self.params["stat"] == "MEAN":
            return [values[-1], sum(values) // len(values)]
        return [values[-1], values[(len(values) + 1) // 2 - 1]]  # MEDIAN: the value at place ⌈n / 2⌉
