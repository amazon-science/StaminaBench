"""Round robin: the scheduling policy RR, in which the priorities take turns at each port, from the priority after
that of the last packet that the port began to send; within a priority by queue order or by size."""

from ..feature import Feature


def turn_order(start):
    """The priorities in the order 1, 2, 3, 1, ... from `start`."""
    return [start, start % 3 + 1, (start + 1) % 3 + 1]


class Roundrobin(Feature):
    NAME = "roundrobin"
    POLICIES = ("RR",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.last = {}  # port -> the priority of the last packet that it began to send, whatever the policy

    def rank(self, packets, port):
        order = turn_order(self.last[port] % 3 + 1 if port in self.last else 1)
        if self.params["within"] == "SHORTEST":
            return sorted(packets, key=lambda p: (order.index(p.prio), p.size, p.seq))
        return sorted(packets, key=lambda p: (order.index(p.prio), p.seq))

    def on_send(self, port, packet):
        self.last[port] = packet.prio

    def port_fields(self, port):
        return [self.last.get(port, "-")]
