"""The initial spec of a scenario: the core settings, with no optional feature."""

import random

from staminabench.benchmarks.warehouse_sim.spec import CORE_LOT_POLICIES, CORE_POLICIES, FILLS, WarehouseSpec

TITLES = ("Alder Depot", "Birchfield Stores", "Cobalt Warehouse", "Dunmore Depot", "Eastgate Stores",
          "Fernhill Warehouse", "Granary Depot", "Harbor Stores", "Ironbridge Depot", "Juniper Warehouse",
          "Kestrel Stores", "Larkspur Depot", "Millbrook Warehouse", "Northgate Depot", "Oakfield Stores",
          "Pinecrest Warehouse")
MIN_PICKERS, MAX_PICKERS = 1, 3


def sample_initial_spec(rnd: random.Random) -> WarehouseSpec:
    return WarehouseSpec(
        title=rnd.choice(TITLES),
        pickers=rnd.choice((2, 2, 3)),
        pick_ticks=rnd.choice((1, 2, 2, 3)),
        policy=rnd.choice(CORE_POLICIES),
        lots=rnd.choice(CORE_LOT_POLICIES),
        fill=rnd.choice(FILLS),
        ship=rnd.choice(("COMPLETE", "PARTIAL")),
        pick_first=rnd.random() < 0.5,
        tasks=rnd.choice(("FIFO", "ORDER")),
    )
