"""Random workload files.

A workload receives lots and places orders over the first ticks, gives the commands of the features and ends with
an END command. `focus` is a tuple of tags that steers the workload toward a feature (its NAME) or a core rule; a
feature that is in focus uses its keys and commands more often.
"""

import random
from dataclasses import dataclass, field
from typing import List, Tuple

from staminabench.benchmarks.warehouse_sim.features import active
from staminabench.benchmarks.warehouse_sim.spec import WarehouseSpec

CONSONANTS = "bcdfghjklmnprstvwz"
VOWELS = "aeiou"
ITEMS = ("bolt", "nut", "gear", "cog", "pin", "rivet", "spring", "valve", "hinge", "clamp", "washer", "screw",
         "pulley", "belt", "chain", "seal", "lamp", "fuse", "plug", "wire", "nail", "hook", "tape", "glue")
CORE_FOCUS = ("scarce", "burst", "late", "big")
MAX_LINES = 90


@dataclass
class OrderCmd:
    tick: int
    name: str
    prio: int
    lines: List[Tuple[str, int]]
    tokens: List[str] = field(default_factory=list)  # the keys that features add


@dataclass
class ReceiveCmd:
    tick: int
    item: str
    qty: int
    tokens: List[str] = field(default_factory=list)


class WorkloadGen:
    def __init__(self, spec: WarehouseSpec, rnd: random.Random, focus: Tuple[str, ...] = ()):
        self.spec = spec
        self.rnd = rnd
        self.focus = focus
        self.items: List[str] = []
        self.orders: List[OrderCmd] = []
        self.receipts: List[ReceiveCmd] = []
        self.names = set()
        self.end = 0

    def chance(self, p: float) -> bool:
        return self.rnd.random() < p

    def focused(self, tag: str) -> bool:
        return tag in self.focus

    def new_name(self) -> str:
        while True:
            name = "".join(self.rnd.choice(s) for s in (CONSONANTS, VOWELS, CONSONANTS))
            if name not in self.names and name not in ITEMS:
                self.names.add(name)
                return name

    def item(self) -> str:
        return self.rnd.choice(self.items)

    def tick(self) -> int:
        if self.focused("burst"):
            return self.rnd.choice((0, 0, 1, 2, 6, 7, 12))
        return self.rnd.randint(0, 18)

    def order_lines(self) -> List[Tuple[str, int]]:
        n = self.rnd.choice((1, 1, 2, 2, 3))
        items = self.rnd.sample(self.items, min(n, len(self.items)))
        top = 8 if self.focused("big") else 5
        return [(item, self.rnd.randint(1, top)) for item in items]

    def generate(self) -> List[str]:
        rnd = self.rnd
        self.items = rnd.sample(ITEMS, rnd.choice((2, 3, 3, 4)))
        for _ in range(rnd.randint(5, 10)):
            self.orders.append(OrderCmd(self.tick(), self.new_name(), rnd.choice((1, 2, 2, 3)), self.order_lines()))
        self.orders.sort(key=lambda o: o.tick)
        demand = {item: sum(q for o in self.orders for i, q in o.lines if i == item) for item in self.items}
        share = rnd.uniform(0.4, 0.8) if self.focused("scarce") else rnd.uniform(0.7, 1.2)
        last = 26 if self.focused("late") else 16
        for item in self.items:
            total = max(1, round(demand[item] * share))
            while total > 0:
                qty = min(total, rnd.randint(2, 9))
                tick = 0 if self.chance(0.3) else rnd.randint(0, last)
                self.receipts.append(ReceiveCmd(tick, item, qty))
                total -= qty
        self.receipts.sort(key=lambda r: r.tick)
        feats = active(self.spec)
        for d, p in feats:
            d.shape(self, p, self.focused(d.NAME))
        lines = []
        for r in self.receipts:
            for d, p in feats:
                r.tokens += d.receive_tokens(self, p, r, self.focused(d.NAME))
            tokens = [f"at={r.tick}", f"item={r.item}", f"qty={r.qty}"] + r.tokens
            if self.chance(0.3):
                rnd.shuffle(tokens)
            lines.append((r.tick, rnd.random(), "RECEIVE " + " ".join(tokens)))
        for o in self.orders:
            for d, p in feats:
                o.tokens += d.order_tokens(self, p, o, self.focused(d.NAME))
            spec_lines = ",".join(f"{item}:{qty}" for item, qty in o.lines)
            tokens = [f"at={o.tick}", f"name={o.name}", f"prio={o.prio}", f"lines={spec_lines}"] + o.tokens
            if self.chance(0.3):
                rnd.shuffle(tokens)
            lines.append((o.tick, rnd.random(), "ORDER " + " ".join(tokens)))
        last_tick = max(tick for tick, _, _ in lines)
        self.end = last_tick + rnd.randint(12, 24)
        for d, p in feats:
            for tick, line in d.extra_commands(self, p, self.focused(d.NAME)):
                assert 0 <= tick < self.end, f"{d.NAME} wrote a command at {tick}, outside 0 to the end {self.end}"
                lines.append((tick, rnd.random(), line))
        assert all(tick >= 0 for tick, _, _ in lines), "a command before tick 0"
        lines.sort(key=lambda item: (item[0], item[1]))
        body = [line for _, _, line in lines][:MAX_LINES - 1]
        return body + [f"END at={self.end}"]


def flavors(spec: WarehouseSpec) -> List[Tuple[str, ...]]:
    """The focus tags of random workloads: one per core tag and one per feature."""
    return [(tag,) for tag in CORE_FOCUS] + [(d.NAME,) for d, _ in active(spec)]


def generate_workload(spec: WarehouseSpec, rnd: random.Random, focus: Tuple[str, ...] = ()) -> List[str]:
    return WorkloadGen(spec, rnd, focus).generate()
