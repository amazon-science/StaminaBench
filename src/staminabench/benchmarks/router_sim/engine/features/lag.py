"""Link bundles: BOND and UNBOND commands bundle two ports, which keep their own queues; in the sending step a port of
a bundle also considers the queued packets of its partner (both ports, BOTH, or only the first port of the bundle,
ONEWAY), always (ALWAYS) or only when its own queue holds no packet that it may send (EMPTY)."""

from ..core_names import QUEUED
from ..feature import Feature


class Lag(Feature):
    NAME = "lag"
    COMMANDS = ("BOND", "UNBOND")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.partner = {}  # port -> the other port of its bundle
        self.first = set()  # the first ports of the bundles (the `port` of their BOND commands)
        self.home = {}  # queued packet -> the port whose queue holds it
        self.taken = {port: 0 for port in sim.ports}  # packets that it began to send from its partner's queue

    def command(self, name, fields):
        sim = self.sim
        if name == "BOND":
            a, b = sim.port(fields["port"]), sim.port(fields["with"])
            if a is None or b is None or a is b or a in self.partner or b in self.partner:
                sim.emit("BOND_FAILED", fields["port"], fields["with"])
                return
            self.partner[a], self.partner[b] = b, a
            self.first.add(a)
            sim.emit("BONDED", a.name, b.name)
            return
        a = sim.port(fields["port"])
        if a is None or a not in self.partner:
            sim.emit("UNBOND_FAILED", fields["port"])
            return
        b = self.partner.pop(a)
        del self.partner[b]
        first, second = (a, b) if a in self.first else (b, a)
        self.first.remove(first)
        sim.emit("UNBONDED", first.name, second.name)

    def send_candidates(self, port, packets):
        if port not in self.partner or (self.params["share"] == "ONEWAY" and port not in self.first):
            return packets
        if self.params["when"] == "EMPTY" and any(all(f.can_send(port, p) for f in self.sim.features)
                                                  for p in packets):
            return packets
        return packets + self.partner[port].queue

    def on_queue(self, packet):
        if packet.state == QUEUED:  # a packet that cut through (a feature before this one) left the queue already
            self.home[packet] = packet.out

    def on_requeue(self, port, packet):
        self.home[packet] = port

    def on_send(self, port, packet):
        if self.home.pop(packet, port) is not port:
            self.taken[port] += 1

    def port_fields(self, port):
        return [self.partner[port].name if port in self.partner else "-", self.taken[port]]
