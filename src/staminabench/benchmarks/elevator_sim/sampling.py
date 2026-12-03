"""The initial spec of a scenario: the core settings, with no optional feature."""

import random

from staminabench.benchmarks.elevator_sim.engine.core_names import CAR_LETTERS
from staminabench.benchmarks.elevator_sim.spec import CORE_POLICIES, ElevatorSpec

TITLES = ("Alder House", "Birch Court", "Cedar Tower", "Dunmore Hall", "Elm Plaza", "Fern Building", "Granite Tower",
          "Harbor House", "Ivy Court", "Juniper Tower", "Kestrel House", "Linden Plaza", "Maple Court", "Oak Tower",
          "Pine Hall", "Quarry House")
MIN_CAPACITY, MAX_CAPACITY = 2, 5


def sample_initial_spec(rnd: random.Random) -> ElevatorSpec:
    floors = rnd.choice((6, 7, 8, 8, 9))
    return ElevatorSpec(
        title=rnd.choice(TITLES),
        floors=floors,
        cars=rnd.choice((2, 2, 3)),
        starts=tuple(rnd.choice((0, 0, rnd.randrange(floors))) for _ in CAR_LETTERS),
        capacity=rnd.randint(MIN_CAPACITY, MAX_CAPACITY - 1),
        travel=rnd.choice((1, 1, 2)),
        dwell=rnd.choice((1, 2, 2, 3)),
        policy=rnd.choice(CORE_POLICIES),
        assign_first=rnd.random() < 0.5,
        ties=rnd.choice(("ORDER", "IDLE")),
        keep=rnd.random() < 0.5,
        stop_any=rnd.random() < 0.5,
    )
