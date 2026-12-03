"""The initial spec of a scenario: the core settings, with no optional feature."""

import random

from staminabench.benchmarks.router_sim.spec import CORE_DROPS, CORE_LOOKUPS, CORE_POLICIES, INGRESS, RouterSpec

TITLES = ("Aster Gateway", "Basalt Edge", "Cedar Core", "Delta Junction", "Ember Gateway", "Flint Edge",
          "Garnet Core", "Heron Junction", "Indigo Gateway", "Jasper Edge", "Kelp Core", "Lumen Junction",
          "Maple Gateway", "Nimbus Edge", "Onyx Core", "Pebble Junction")
MIN_PORTS, MAX_PORTS = 2, 4
RATES = (100, 150, 200)
BUFFERS = (600, 800, 1000, 1200)
FWDS = (2, 3, 4)


def sample_initial_spec(rnd: random.Random) -> RouterSpec:
    return RouterSpec(
        title=rnd.choice(TITLES),
        ports=rnd.choice((3, 3, 4)),
        rate=rnd.choice(RATES),
        buffer=rnd.choice(BUFFERS),
        fwd=rnd.choice(FWDS),
        policy=rnd.choice(CORE_POLICIES),
        drop=rnd.choice(CORE_DROPS),
        lookup=rnd.choice(CORE_LOOKUPS),
        ingress=rnd.choice(INGRESS),
        send_first=rnd.random() < 0.5,
    )
