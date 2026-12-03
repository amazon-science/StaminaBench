"""The initial spec of a scenario: the core settings, with no optional feature."""

import random

from staminabench.benchmarks.factory_sim.spec import CORE_RULES, FactorySpec

TITLES = ("Ashgrove", "Brackwater", "Coldharbour", "Dunmore", "Elmstead", "Fernhill", "Greywell", "Holloway",
          "Ironbridge", "Kelso", "Larkfield", "Millbrook", "Northgate", "Oakhurst", "Redfern", "Stonecross")


def sample_initial_spec(rnd: random.Random) -> FactorySpec:
    n_stations = rnd.choice((3, 3, 4))
    return FactorySpec(
        title=rnd.choice(TITLES),
        stations=tuple(rnd.choice((1, 2, 2, 3)) for _ in range(n_stations)),
        rule=rnd.choice(CORE_RULES[1:] * 2 + CORE_RULES[:1]),
        preempt=rnd.random() < 0.6,
        urgent=rnd.choice(("HIGH", "LOW")),
        preempted_to=rnd.choice(("HEAD", "TAIL")),
        resume=rnd.random() < 0.5,
        wake_first=rnd.random() < 0.5,
        machine_pick=rnd.choice(("LOWEST", "IDLE")),
        transfer=rnd.choice((0, 1, 1, 2)),
        ties=rnd.choice(("QUEUE", "CREATION")),
    )
