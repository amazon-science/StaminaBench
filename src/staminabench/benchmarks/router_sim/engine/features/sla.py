"""Service levels: a target in ticks per priority; a sent packet whose delay (from its creation, CREATED, or from its
first FORWARD event, QUEUED, by a parameter) is larger than the target of its priority is late, with a LATE event;
PORT fields with the packets that met their targets and the late ones, of the port as their out port or their in port
by a parameter; a SLA line per priority with its met, late and dropped packets."""

from ..core_names import packet_name
from ..feature import Feature

PRIOS = (1, 2, 3)


class Sla(Feature):
    NAME = "sla"

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.entered = {}  # packet -> the tick of its first FORWARD event
        self.by_port = {port: [0, 0] for port in sim.ports}  # port -> [met, late]
        self.by_prio = {prio: [0, 0, 0] for prio in PRIOS}  # priority -> [met, late, dropped]

    def on_queue(self, packet):
        self.entered.setdefault(packet, self.sim.t)

    def on_sent(self, port, packet):
        sim = self.sim
        start = packet.created if self.params["start"] == "CREATED" else self.entered[packet]
        delay = sim.t - start
        late = int(delay > self.params[f"target{packet.prio}"])
        side = port if self.params["side"] == "OUT" else sim.port(packet.port_in)
        self.by_port[side][late] += 1
        self.by_prio[packet.prio][late] += 1
        if late:
            sim.emit("LATE", packet_name(packet), delay)

    def on_drop(self, packet, was, reason):
        self.by_prio[packet.prio][2] += 1

    def port_fields(self, port):
        return list(self.by_port[port])

    def report(self):
        return [f"SLA {prio} {met} {late} {dropped}" for prio, (met, late, dropped) in self.by_prio.items()]
