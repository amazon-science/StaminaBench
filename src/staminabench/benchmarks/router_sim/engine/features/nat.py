"""Address translation: OUTSIDE and INSIDE commands mark ports as outside or not. A packet that asks to enter the
queue of an outside port gets a pool address as its source (a mapping from its inside source, made when it has none;
when the pool is full, the packet is dropped or the oldest mapping is taken over, by a parameter `full`). A packet
whose destination is a pool address in use gets the inside address back when the forwarding step takes it (by a
parameter `inbound`, only when its in port is outside). A mapping ends `idle` ticks after its last use."""

from ..core_names import address_text, packet_name, parse_address
from ..feature import Feature

POOL_BASE = parse_address("100.64.0.0")  # the pool addresses are POOL_BASE + 1 to POOL_BASE + size
NOPOOL = "NOPOOL"


def original_source(sim, packet):
    """The source address that `packet` had when it was created, before any translation."""
    nat = sim.feature("nat")
    return packet.src if nat is None else nat.inside_of.get(packet, packet.src)


class Mapping:
    def __init__(self, pool, inside, tick):
        self.pool = pool  # the pool address
        self.inside = inside  # the inside address that it stands for
        self.last = tick  # the tick of its last use


class Nat(Feature):
    NAME = "nat"
    COMMANDS = ("OUTSIDE", "INSIDE")

    def __init__(self, sim, params):
        super().__init__(sim, params)
        self.outside = set()  # the outside ports
        self.pool = [POOL_BASE + k for k in range(1, params["size"] + 1)]
        self.by_pool = {}  # pool address -> its mapping
        self.by_inside = {}  # inside address -> its mapping
        self.inside_of = {}  # translated packet -> its source address before the translation
        self.natted = {}  # port -> packets translated at its queue

    def command(self, name, fields):
        sim = self.sim
        port = sim.port(fields["port"])
        if port is None or (name == "OUTSIDE") == (port in self.outside):
            sim.emit("NAT_FAILED", fields["port"])
            return
        if name == "OUTSIDE":
            self.outside.add(port)
        else:
            self.outside.remove(port)
        sim.emit("NAT_" + name, port.name)

    def unmap(self, mapping):
        del self.by_pool[mapping.pool]
        del self.by_inside[mapping.inside]
        self.sim.emit("UNMAP", address_text(mapping.pool))

    def forward_instead(self, packet):
        mapping = self.by_pool.get(packet.dst)
        if mapping is None:
            return False
        if self.params["inbound"] == "OUTSIDE" and self.sim.port(packet.port_in) not in self.outside:
            return False
        mapping.last = self.sim.t
        packet.dst = mapping.inside
        self.sim.emit("UNNAT", packet_name(packet), address_text(packet.dst))
        return False

    def refuse(self, port, packet):
        if port not in self.outside or packet.src in self.pool:
            return None
        sim = self.sim
        mapping = self.by_inside.get(packet.src)
        if mapping is None:
            free = [a for a in self.pool if a not in self.by_pool]
            if not free:
                if self.params["full"] == "DROP":
                    return NOPOOL
                self.unmap(min(self.by_pool.values(), key=lambda m: (m.last, m.pool)))
                free = [a for a in self.pool if a not in self.by_pool]
            mapping = Mapping(free[0], packet.src, sim.t)
            self.by_pool[mapping.pool] = mapping
            self.by_inside[mapping.inside] = mapping
        mapping.last = sim.t
        self.inside_of[packet] = packet.src
        packet.src = mapping.pool
        self.natted[port] = self.natted.get(port, 0) + 1
        sim.emit("NAT", packet_name(packet), address_text(packet.src))
        return None

    def on_step(self, step):
        if step != "TALLY":
            return
        for pool in sorted(self.by_pool):
            if self.by_pool[pool].last <= self.sim.t - self.params["idle"] + 1:
                self.unmap(self.by_pool[pool])

    def port_fields(self, port):
        return [self.natted.get(port, 0)]

    def report(self):
        return [f"MAPPING {address_text(m.pool)} {address_text(m.inside)} {m.last}"
                for _, m in sorted(self.by_pool.items())]
