"""Random workload files.

A workload creates passengers over the first ticks, with trips between floors, and gives the commands of the
features. `focus` is a tuple of tags that steers the workload toward a feature (its NAME) or a core rule; a feature
that is in focus uses its keys and commands more often.
"""

import random
from dataclasses import dataclass, field
from typing import List, Tuple

from staminabench.benchmarks.elevator_sim.features import active
from staminabench.benchmarks.elevator_sim.spec import ElevatorSpec

CONSONANTS = "bcdfghjklmnprstvwz"
VOWELS = "aeiou"
CORE_FOCUS = ("crowd", "lobby", "late", "burst")
MAX_LINES = 60


@dataclass
class Call:
    tick: int
    name: str
    origin: int
    dest: int
    tokens: List[str] = field(default_factory=list)  # the keys that features add


class WorkloadGen:
    def __init__(self, spec: ElevatorSpec, rnd: random.Random, focus: Tuple[str, ...] = ()):
        self.spec = spec
        self.rnd = rnd
        self.focus = focus
        self.calls: List[Call] = []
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

    def floor(self) -> int:
        return self.rnd.randrange(self.spec.floors)

    def other_floor(self, floor: int) -> int:
        return self.rnd.choice([f for f in range(self.spec.floors) if f != floor])

    def trip(self) -> Tuple[int, int]:
        """A random trip: from the lobby, to the lobby or between two other floors."""
        lobby = 0.6 if self.focused("lobby") else 0.3
        r = self.rnd.random()
        if r < lobby:
            return 0, self.other_floor(0)
        if r < lobby + 0.25:
            return self.other_floor(0), 0
        origin = self.floor()
        return origin, self.other_floor(origin)

    def ticks(self, n: int) -> List[int]:
        if self.focused("burst"):
            centers = [self.rnd.randint(0, 20) for _ in range(2)]
            return sorted([0] + [self.rnd.choice(centers) + self.rnd.randint(0, 2) for _ in range(n - 1)])
        last = 40 if self.focused("late") else 18
        return sorted([0] + [self.rnd.randint(0, last) for _ in range(n - 1)])

    def generate(self) -> List[str]:
        crowd = self.focused("crowd") or any(d.CROWDS and self.focused(d.NAME) for d, _ in active(self.spec))
        n = self.rnd.randint(8, 13) if crowd else self.rnd.randint(4, 9)
        n += (self.spec.cars - 2) * 2
        for tick in self.ticks(n):
            origin, dest = self.trip()
            self.calls.append(Call(tick, self.new_name(), origin, dest))
        feats = active(self.spec)
        for d, p in feats:
            d.shape_calls(self, p, self.focused(d.NAME))
        lines = []
        for call in self.calls:
            for d, p in feats:
                call.tokens += d.call_fields(self, p, call.name, self.focused(d.NAME))
            tokens = [f"at={call.tick}", f"name={call.name}", f"from={call.origin}", f"to={call.dest}"] + call.tokens
            if self.chance(0.3):
                self.rnd.shuffle(tokens)
            lines.append((call.tick, self.rnd.random(), "CALL " + " ".join(tokens)))
        for d, p in feats:
            for tick, line in d.extra_commands(self, p, self.focused(d.NAME)):
                lines.append((tick, self.rnd.random(), line))
        lines.sort(key=lambda item: (item[0], item[1]))
        return [line for _, _, line in lines][:MAX_LINES]


def flavors(spec: ElevatorSpec) -> List[Tuple[str, ...]]:
    """The focus tags of random workloads: one per core tag and one per feature."""
    return [(tag,) for tag in CORE_FOCUS] + [(d.NAME,) for d, _ in active(spec)]


def generate_workload(spec: ElevatorSpec, rnd: random.Random, focus: Tuple[str, ...] = ()) -> List[str]:
    return WorkloadGen(spec, rnd, focus).generate()
