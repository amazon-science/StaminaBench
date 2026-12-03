"""Stateful firewall: GUARD and UNGUARD commands guard ports. A packet that enters the queue of a guarded port opens
a connection (by a parameter `scope`, from its source to its destination, or to its destination only); a packet whose
in port is guarded is dropped when the forwarding step takes it, unless an open connection leads back to it. A
connection is open for `idle` ticks after it was last opened or, by a parameter `refresh`, used."""

from ..core_names import address_text
from ..feature import Feature
from .nat import original_source

BLOCKED = "BLOCKED"


class Conntrack(Feature):
    NAME = "conntrack"
    COMMANDS = ("GUARD", "UNGUARD")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.guarded = set()
        self.last = {}  # connection -> the tick at which it was last opened or refreshed
        self.blocked = 0

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None or (name == "GUARD") == (port in self.guarded):
            sim.emit("GUARD_FAILED", fields["port"])
            return
        if name == "GUARD":
            self.guarded.add(port)
        else:
            self.guarded.remove(port)
        sim.emit(name + "ED", port.name)

    def is_open(self, connection):
        return connection in self.last and self.sim.t <= self.last[connection] + self.params["idle"] - 1

    def forward_instead(self, packet):
        if self.sim.port(packet.port_in) not in self.guarded:
            return False
        back = (packet.dst, packet.src) if self.params["scope"] == "PAIR" else (packet.src,)
        if self.is_open(back):
            if self.params["refresh"] == "BOTH":
                self.last[back] = self.sim.t
            return False
        self.blocked += 1
        self.sim.drop(packet, BLOCKED)
        return True

    def on_queue(self, packet):
        if packet.out in self.guarded:
            pair = (original_source(self.sim, packet), packet.dst)
            self.last[pair if self.params["scope"] == "PAIR" else (packet.dst,)] = self.sim.t

    def report(self):
        live = sorted(c for c in self.last if self.is_open(c))
        return [f"CONNS {len(live)} {self.blocked}"] + [
            " ".join(["CONN"] + [address_text(a) for a in c] + [str(self.last[c])]) for c in live]
