"""Last-in first-out: the scheduling policy LIFO considers the packets of a queue in reverse queue order, over all of
them (ALL) or within each priority, the best first (PRIORITY). Whatever the policy, a port counts its overtakes: the
packets that it began to send while its queue held a packet that came before them in queue order."""

from ..feature import Feature


class Lifo(Feature):
    NAME = "lifo"
    POLICIES = ("LIFO",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.overtakes = {port: 0 for port in sim.ports}

    def rank(self, packets, port):
        if self.params["prio"] == "PRIORITY":
            return sorted(packets, key=lambda p: (p.prio, -p.seq))
        return sorted(packets, key=lambda p: -p.seq)

    def on_send(self, port, packet):
        if any(p.seq < packet.seq for p in port.queue):
            self.overtakes[port] += 1

    def port_fields(self, port):
        return [self.overtakes[port]]
