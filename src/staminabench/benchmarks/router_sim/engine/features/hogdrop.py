"""Queue hogs: the drop rule HOG, which drops, one at a time, the last queued packet of the in port that holds the
most of the queue, by bytes or by packets; every port counts the packets of its own that were pushed out."""

from ..core_names import PUSHED
from ..feature import Feature


class Hogdrop(Feature):
    NAME = "hogdrop"
    DROPS = ("HOG",)

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.pushed = {}  # port -> packets dropped with the reason PUSHED whose in port it is

    def load(self, packets, name):
        mine = [p for p in packets if p.port_in == name]
        return len(mine) if self.params["count"] == "PACKETS" else sum(p.size for p in mine)

    def victims(self, port, packet):
        left = sorted(port.queue, key=lambda p: p.seq)
        order = []
        while left:
            names = [q.name for q in self.sim.ports]
            hog = max(names, key=lambda name: (self.load(left, name), -names.index(name)))
            victim = [p for p in left if p.port_in == hog][-1]
            order.append(victim)
            left.remove(victim)
        return order

    def on_drop(self, packet, was, reason):
        if reason == PUSHED:
            port = self.sim.port(packet.port_in)
            self.pushed[port] = self.pushed.get(port, 0) + 1

    def port_fields(self, port):
        return [self.pushed.get(port, 0)]
