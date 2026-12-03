"""Low-latency queue: a port sends its packets of priority 1 first, whatever the scheduling policy, but after a run
of `burst` of them it sends one packet of priority 2 or 3 when it may."""

from ..feature import Feature


class Llq(Feature):
    NAME = "llq"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.run = {}  # port -> packets of priority 1 that it began to send in a row
        self.yields = {}  # port -> packets of priority 2 or 3 that it began right after a full run

    def send_order(self, packets, port):
        urgent = [p for p in packets if p.prio == 1]
        others = [p for p in packets if p.prio != 1]
        if not urgent or not others or self.run.get(port, 0) < self.params["burst"]:
            return urgent + others
        if self.params["other"] == "OLDEST":
            others = sorted(others, key=lambda p: p.seq)
        return others + urgent

    def on_send(self, port, packet):
        if packet.prio == 1:
            self.run[port] = self.run.get(port, 0) + 1
            return
        if self.run.get(port, 0) >= self.params["burst"]:
            self.yields[port] = self.yields.get(port, 0) + 1
        self.run[port] = 0

    def port_fields(self, port):
        return [self.yields.get(port, 0)]
