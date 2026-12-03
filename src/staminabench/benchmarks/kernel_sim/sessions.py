"""Random workload files.

A workload spawns a few processes over the first ticks, with programs of C instructions and other instructions
between them, and the commands of the features. `focus` is a tuple of tags that steers the workload toward a
feature (its NAME) or a core rule; a feature that is in focus uses its instructions and commands more often.
"""

import random
from typing import List, Tuple

from staminabench.benchmarks.kernel_sim.features import active
from staminabench.benchmarks.kernel_sim.spec import SimSpec

CONSONANTS = "bcdfghjklmnprstvwz"
VOWELS = "aeiou"
CORE_FOCUS = ("crowd", "io", "late", "short")
MAX_LINES = 60
SHAPERS = 3  # features out of focus that shape one program


class WorkloadGen:
    def __init__(self, spec: SimSpec, rnd: random.Random, focus: Tuple[str, ...] = ()):
        self.spec = spec
        self.rnd = rnd
        self.focus = focus
        self.spawns = []  # (tick, name, prio, program tokens)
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

    def burst(self) -> str:
        top = 3 if self.focused("short") else 6
        return f"C{self.rnd.randint(1, top)}"

    def io(self) -> str:
        return f"I{self.rnd.randint(1, 6)}"

    def insert(self, prog: List[str], pos: int, op: str) -> List[str]:
        """`prog` with `op` and a new C instruction after the C instruction at index `pos`."""
        assert prog[pos].startswith("C")
        return prog[:pos + 1] + [op, self.burst()] + prog[pos + 1:]

    def c_positions(self, prog: List[str]) -> List[int]:
        return [i for i, op in enumerate(prog) if op.startswith("C")]

    def base_program(self) -> List[str]:
        """C (I C)*: bursts with I/O between them."""
        n_io = self.rnd.randint(0, 4 if self.focused("io") else 3)
        prog = [self.burst()]
        for _ in range(n_io):
            prog += [self.io(), self.burst()]
        return prog

    def program(self) -> List[str]:
        """The base program, shaped by the features in focus and by up to SHAPERS other features, so that programs
        stay short when many features are on."""
        prog = self.base_program()
        feats = active(self.spec)
        others = [d.NAME for d, _ in feats if not self.focused(d.NAME)]
        chosen = set(self.rnd.sample(others, min(SHAPERS, len(others))))
        for d, p in feats:
            if self.focused(d.NAME) or d.NAME in chosen:
                prog = d.shape_program(self, p, prog, self.focused(d.NAME))
        return prog

    def generate(self) -> List[str]:
        n = self.rnd.randint(5, 9) if self.focused("crowd") else self.rnd.randint(3, 7)
        n += self.spec.cpus - 1
        last = 25 if self.focused("late") else 12
        ticks = sorted([0] + [self.rnd.randint(0, last) for _ in range(n - 1)])
        lines = []
        for tick in ticks:
            name = self.new_name()
            prio = self.rnd.randint(1, 9)
            prog = self.program()
            self.spawns.append((tick, name, prio, prog))
            extra = [tok for d, p in active(self.spec) for tok in d.spawn_fields(self, p, name, self.focused(d.NAME))]
            tokens = [f"at={tick}", f"name={name}", f"prio={prio}", f"prog={','.join(prog)}"] + extra
            if self.chance(0.3):
                self.rnd.shuffle(tokens)
            lines.append((tick, self.rnd.random(), "SPAWN " + " ".join(tokens)))
        for d, p in active(self.spec):
            for tick, line in d.extra_commands(self, p, self.focused(d.NAME)):
                lines.append((tick, self.rnd.random(), line))
        lines.sort(key=lambda item: (item[0], item[1]))
        return [line for _, _, line in lines][:MAX_LINES]


def flavors(spec: SimSpec) -> List[Tuple[str, ...]]:
    """The focus tags of random sessions: one per core tag and one per feature."""
    return [(tag,) for tag in CORE_FOCUS] + [(d.NAME,) for d, _ in active(spec)]


def generate_workload(spec: SimSpec, rnd: random.Random, focus: Tuple[str, ...] = ()) -> List[str]:
    return WorkloadGen(spec, rnd, focus).generate()
