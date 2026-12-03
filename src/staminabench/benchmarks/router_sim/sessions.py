"""Random workload files.

A workload sets routes, sends packets over the first ticks, gives the commands of the features and ends with an END
command. `focus` is a tuple of tags that steers the workload toward a feature (its NAME) or a core rule; a feature
that is in focus uses its keys and commands more often.
"""

import random
from dataclasses import dataclass, field
from typing import List, Tuple

from staminabench.benchmarks.router_sim.engine.core_names import (PORT_NAMES, address_text, matches, net_text,
                                                                  parse_address)
from staminabench.benchmarks.router_sim.features import active
from staminabench.benchmarks.router_sim.spec import RouterSpec

CORE_FOCUS = ("burst", "big", "flap", "congest")
SIZES = (64, 100, 128, 200, 256, 300, 400, 500)
BIG_SIZES = (256, 300, 400, 500, 600, 700)
MAX_LINES = 90


@dataclass
class PacketCmd:
    tick: int
    port: str  # the in port
    src: int
    dst: int
    size: int
    prio: int
    tokens: List[str] = field(default_factory=list)  # the keys that features add


@dataclass
class RouteCmd:
    tick: int
    net: int
    length: int
    port: str
    tokens: List[str] = field(default_factory=list)

    def text(self) -> str:
        return net_text(self.net, self.length)


def network_pool(rnd: random.Random) -> List[Tuple[int, int]]:
    """Nested networks of two or three sites, and sometimes the default network."""
    a, b, c = rnd.randint(1, 9), rnd.randint(0, 9), rnd.randint(1, 9)
    sites = [
        [(f"10.{a}.0.0", 16), (f"10.{a}.{b}.0", 24), (f"10.{a}.{b}.{rnd.randint(1, 9)}", 32), (f"10.0.0.0", 8)],
        [("172.16.0.0", 12), (f"172.{16 + rnd.randint(0, 3)}.0.0", 16), (f"172.16.{c}.0", 24)],
        [(f"192.168.{c}.0", 24), (f"192.168.{c}.128", 25), ("192.168.0.0", 16)],
    ]
    pool = [net for site in rnd.sample(sites, rnd.choice((2, 3))) for net in site[:rnd.randint(2, len(site))]]
    if rnd.random() < 0.4:
        pool.append(("0.0.0.0", 0))
    return [(parse_address(addr), length) for addr, length in pool]


def outside(rnd: random.Random) -> int:
    """An address that only the default network holds."""
    return parse_address(f"{rnd.choice((8, 9, 77, 203))}.{rnd.randint(0, 255)}.{rnd.randint(0, 255)}."
                         f"{rnd.randint(1, 254)}")


def host_in(rnd: random.Random, net: int, length: int) -> int:
    """A host address of the network."""
    if length == 32:
        return net
    if length == 0:
        return outside(rnd)
    bits = min(32 - length, 16)
    return net | rnd.randint(1, (1 << bits) - 2)


class WorkloadGen:
    def __init__(self, spec: RouterSpec, rnd: random.Random, focus: Tuple[str, ...] = ()):
        self.spec = spec
        self.rnd = rnd
        self.focus = focus
        self.ports: Tuple[str, ...] = spec.port_names()
        self.nets: List[Tuple[int, int]] = []
        self.hosts: List[int] = []
        self.routes: List[RouteCmd] = []
        self.packets: List[PacketCmd] = []
        self.bursts: List[int] = []
        self.end = 0

    def chance(self, p: float) -> bool:
        return self.rnd.random() < p

    def focused(self, tag: str) -> bool:
        return tag in self.focus

    def port(self) -> str:
        """A port of the router, or rarely a port that it lacks."""
        if len(self.ports) < len(PORT_NAMES) and self.chance(0.015):
            return self.rnd.choice(PORT_NAMES[len(self.ports):])
        return self.rnd.choice(self.ports)

    def tick(self) -> int:
        """Packets come in bursts: most of them at a few burst ticks."""
        if self.chance(0.9 if self.focused("burst") else 0.6):
            return self.rnd.choice(self.bursts)
        return self.rnd.randint(0, 16)

    def address(self) -> int:
        """A host address: mostly one of the workload's hosts, so that flows repeat."""
        if self.hosts and self.chance(0.75):
            return self.rnd.choice(self.hosts)
        if self.chance(0.85):
            return host_in(self.rnd, *self.rnd.choice(self.nets))
        return outside(self.rnd)

    def matching(self, address: int) -> List[RouteCmd]:
        return [r for r in self.routes if matches(address, r.net, r.length)]

    def generate(self) -> List[str]:
        rnd = self.rnd
        self.nets = network_pool(rnd)
        routed = rnd.sample(self.nets, max(2, len(self.nets) - rnd.randint(0, 2)))
        # The hosts that repeat are mostly in routed networks, so that most packets have a route.
        self.hosts = [host_in(rnd, *rnd.choice(routed if self.chance(0.9) else self.nets))
                      for _ in range(rnd.randint(3, 6))]
        for net, length in routed:
            self.routes.append(RouteCmd(0, net, length, self.port()))
        n_later = rnd.randint(2, 5) if self.focused("flap") else rnd.choice((0, 0, 1, 2))
        for _ in range(n_later):
            net, length = rnd.choice(self.nets)
            self.routes.append(RouteCmd(rnd.randint(1, 16), net, length, self.port()))
        self.routes.sort(key=lambda r: r.tick)
        hot = rnd.choice(self.nets) if self.focused("congest") else None
        sizes = BIG_SIZES if self.focused("big") else SIZES
        self.bursts = sorted(rnd.sample(range(0, 15), rnd.randint(3, 6)))
        for _ in range(rnd.randint(18, 36)):
            if hot is not None and self.chance(0.7):
                dst = host_in(rnd, *hot)
            else:
                dst = self.address()
            self.packets.append(PacketCmd(self.tick(), self.port(), self.address(), dst, rnd.choice(sizes),
                                          rnd.choice((1, 2, 2, 3))))
        self.packets.sort(key=lambda k: k.tick)
        feats = active(self.spec)
        for d, p in feats:
            d.shape(self, p, self.focused(d.NAME))
        lines = []
        for r in self.routes:
            for d, p in feats:
                r.tokens += d.route_tokens(self, p, r, self.focused(d.NAME))
            tokens = [f"at={r.tick}", f"net={r.text()}", f"port={r.port}"] + r.tokens
            if self.chance(0.3):
                rnd.shuffle(tokens)
            lines.append((r.tick, rnd.random() - 1, "ROUTE " + " ".join(tokens)))
        for k in self.packets:
            for d, p in feats:
                k.tokens += d.packet_tokens(self, p, k, self.focused(d.NAME))
            tokens = [f"at={k.tick}", f"in={k.port}", f"src={address_text(k.src)}", f"dst={address_text(k.dst)}",
                      f"size={k.size}", f"prio={k.prio}"] + k.tokens
            if self.chance(0.3):
                rnd.shuffle(tokens)
            lines.append((k.tick, rnd.random(), "PACKET " + " ".join(tokens)))
        last_tick = max(tick for tick, _, _ in lines)
        self.end = last_tick + rnd.randint(10, 20)
        for d, p in feats:
            for tick, line in d.extra_commands(self, p, self.focused(d.NAME)):
                assert 0 <= tick < self.end, f"{d.NAME} wrote a command at {tick}, outside 0 to the end {self.end}"
                lines.append((tick, rnd.random(), line))
        lines.sort(key=lambda item: (item[0], item[1]))
        body = [line for _, _, line in lines][:MAX_LINES - 1]
        return body + [f"END at={self.end}"]


def flavors(spec: RouterSpec) -> List[Tuple[str, ...]]:
    """The focus tags of random workloads: one per core tag and one per feature."""
    return [(tag,) for tag in CORE_FOCUS] + [(d.NAME,) for d, _ in active(spec)]


def generate_workload(spec: RouterSpec, rnd: random.Random, focus: Tuple[str, ...] = ()) -> List[str]:
    return WorkloadGen(spec, rnd, focus).generate()
