"""The initial spec of a scenario: the core settings, with no optional feature."""

import random

from staminabench.benchmarks.kernel_sim.spec import CORE_POLICIES, SimSpec

TITLES = ("Larch", "Quillon", "Marrow", "Tessel", "Brindle", "Ostrava", "Pellucid", "Vantor", "Kestrel", "Umbra",
          "Corvid", "Halcyon", "Sorrel", "Juniper", "Wexford", "Talon")


def sample_initial_spec(rnd: random.Random) -> SimSpec:
    return SimSpec(
        title=rnd.choice(TITLES),
        cpus=rnd.choice((1, 2, 2, 3)),
        policy=rnd.choice(CORE_POLICIES[1:] * 2 + CORE_POLICIES[:1]),
        slice=rnd.randint(2, 5),
        preempt=rnd.random() < 0.6,
        urgent=rnd.choice(("HIGH", "LOW")),
        preempted_to=rnd.choice(("HEAD", "TAIL")),
        keep_slice=rnd.random() < 0.5,
        wake_first=rnd.random() < 0.5,
        cpu_pick=rnd.choice(("LOWEST", "LAST")),
    )
