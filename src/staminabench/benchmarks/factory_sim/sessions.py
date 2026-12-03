"""Random workload files.

A workload releases a few jobs over the first ticks, with routes of operations at the stations and other steps
between them, and the commands of the features. `focus` is a tuple of tags that steers the workload toward a feature
(its NAME) or a core rule; a feature that is in focus uses its steps and commands more often.
"""

import random
from typing import List, Tuple

from staminabench.benchmarks.factory_sim.features import active
from staminabench.benchmarks.factory_sim.spec import FactorySpec

CONSONANTS = "bcdfghjklmnprstvwz"
VOWELS = "aeiou"
CORE_FOCUS = ("crowd", "cure", "late", "short")
MAX_LINES = 60
SHAPERS = 3  # features out of focus that shape one route


class WorkloadGen:
    def __init__(self, spec: FactorySpec, rnd: random.Random, focus: Tuple[str, ...] = ()):
        self.spec = spec
        self.rnd = rnd
        self.focus = focus
        self.releases = []  # (tick, name, prio, route tokens)
        self.names = set()

    def chance(self, p: float) -> bool:
        return self.rnd.random() < p

    def focused(self, tag: str) -> bool:
        return tag in self.focus

    def new_name(self) -> str:
        while True:
            name = "".join(self.rnd.choice(s) for s in (CONSONANTS, VOWELS, CONSONANTS))
            if name not in self.names:
                self.names.add(name)
                return name

    def operation(self, station: str = None) -> str:
        top = 3 if self.focused("short") else 5
        station = station or self.rnd.choice(self.spec.station_names())
        return f"{station}{self.rnd.randint(1, top)}"

    def cure(self) -> str:
        return f"W{self.rnd.randint(1, 5)}"

    def insert(self, route: List[str], pos: int, step: str) -> List[str]:
        """`route` with `step` after the operation at index `pos`, followed by a new operation when `pos` is the
        last operation or the item after it is not an operation."""
        assert self.is_operation(route[pos])
        rest = route[pos + 1:]
        if not rest or not self.is_operation(rest[0]):
            rest = [self.operation()] + rest
        return route[:pos + 1] + [step] + rest

    def is_operation(self, token: str) -> bool:
        return token[0] in self.spec.station_names()

    def gaps(self, route: List[str]) -> List[int]:
        """The indexes of the operations after which a step can go: those not followed by a step other than an
        operation."""
        return [i for i, token in enumerate(route) if self.is_operation(token)
                and (i + 1 == len(route) or self.is_operation(route[i + 1]))]

    def op_positions(self, route: List[str]) -> List[int]:
        return [i for i, token in enumerate(route) if self.is_operation(token)]

    def base_route(self) -> List[str]:
        """Operations at random stations, with W steps between some of them."""
        n_ops = self.rnd.randint(2, 5)
        route = [self.operation()]
        for _ in range(n_ops - 1):
            if self.chance(0.5 if self.focused("cure") else 0.2):
                route.append(self.cure())
            route.append(self.operation())
        return route

    def route(self) -> List[str]:
        """The base route, shaped by the features in focus and by up to SHAPERS other features, so that routes stay
        short when many features are on."""
        route = self.base_route()
        feats = active(self.spec)
        others = [d.NAME for d, _ in feats if not self.focused(d.NAME)]
        chosen = set(self.rnd.sample(others, min(SHAPERS, len(others))))
        for d, p in feats:
            if self.focused(d.NAME) or d.NAME in chosen:
                route = d.shape_route(self, p, route, self.focused(d.NAME))
        return route

    def generate(self) -> List[str]:
        machines = sum(self.spec.stations)
        crowd = self.focused("crowd") or any(d.CROWDS and self.focused(d.NAME) for d, _ in active(self.spec))
        n = self.rnd.randint(5, 9) if crowd else self.rnd.randint(3, 7)
        n += max(0, machines - 4) // 2
        last = 25 if self.focused("late") else 12
        ticks = sorted([0] + [self.rnd.randint(0, last) for _ in range(n - 1)])
        lines = []
        for tick in ticks:
            name = self.new_name()
            prio = self.rnd.randint(1, 9)
            route = self.route()
            self.releases.append((tick, name, prio, route))
            extra = [tok for d, p in active(self.spec) for tok in d.release_fields(self, p, name, self.focused(d.NAME))]
            tokens = [f"at={tick}", f"name={name}", f"prio={prio}", f"route={','.join(route)}"] + extra
            if self.chance(0.3):
                self.rnd.shuffle(tokens)
            lines.append((tick, self.rnd.random(), "RELEASE " + " ".join(tokens)))
        for d, p in active(self.spec):
            for tick, line in d.extra_commands(self, p, self.focused(d.NAME)):
                lines.append((tick, self.rnd.random(), line))
        lines.sort(key=lambda item: (item[0], item[1]))
        return [line for _, _, line in lines][:MAX_LINES]


def flavors(spec: FactorySpec) -> List[Tuple[str, ...]]:
    """The focus tags of random workloads: one per core tag and one per feature."""
    return [(tag,) for tag in CORE_FOCUS] + [(d.NAME,) for d, _ in active(spec)]


def generate_workload(spec: FactorySpec, rnd: random.Random, focus: Tuple[str, ...] = ()) -> List[str]:
    return WorkloadGen(spec, rnd, focus).generate()
