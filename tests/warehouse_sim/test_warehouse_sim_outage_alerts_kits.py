"""Hand-derived tests of rules where features meet: the checks that Stock alerts counts across an outage, the ticks
of the KIT commands of generated workloads, and the texts of Top-ups, Batching, Holds, Reservations and Outage with
many features on. Each expected output follows from the rendered texts, as the comments derive it."""

import random

from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from staminabench.benchmarks.warehouse_sim.sessions import generate_workload
from warehouse_sim_helpers import run, spec_of, with_features

ALERTS = {"level": 1, "check": "ALLOCATION", "count": "FREE"}
OUTAGE = {"again": "FAIL", "busy": "HOLD"}


def test_recovered_counts_the_checks_of_the_stretch_not_its_ticks():
    # bolt has no lot and a needs 2: short at the checks of ticks 0 and 1 (SHORT at 0). The warehouse is down at ticks
    # 2 and 3, so no allocation step and no check takes place; it is up again at tick 4, where bolt is still short
    # (third check). At tick 5, a takes the 2 units of L1, its need is 0, and the stretch ends after 3 checks.
    spec = spec_of(pickers=1, features={"outage": OUTAGE, "alerts": ALERTS})
    out = run(spec, """
        ORDER at=0 name=a prio=2 lines=bolt:2
        OUTAGE at=2 ticks=2
        RECEIVE at=5 item=bolt qty=2
        END at=8
    """)
    assert "5 RECOVERED bolt 3" in out
    assert "ALERTS 1 3 0" in out


def test_kit_commands_are_never_before_tick_0():
    # The Workload file section says that numeric values are non-negative. A KIT command is defined a few ticks before
    # the first order of its kit, and it must not get a negative `at` when that order is at tick 0.
    rnd = random.Random(16)
    for _ in range(10):
        spec = with_features(spec_of(), ["kits"], rnd)
        for _ in range(60):
            for line in generate_workload(spec, rnd, ("kits",)):
                at = next(token for token in line.split() if token.startswith("at="))
                assert int(at[3:]) >= 0, line


def test_texts_of_topups_batching_holds_and_outages():
    rnd = random.Random(3)
    spec = with_features(spec_of(), ["topup", "dropship", "batching", "holds", "safety", "reserve", "outage"], rnd)
    spec = spec.with_param("topup", "started", "ALLOC")
    text = describe_spec(spec)
    assert "picked, or units on the way (see Drop shipping); an order whose units" in text
    assert "A task joins only when the picker may take it at that moment" in text
    assert "a task of an order in the state `HELD` (see Holds)" in text
    assert "minus the units that it holds for reservations whose name is not the name of the line's order" in text
    completion = next(line for line in text.splitlines() if "Completion." in line)
    # the outage ends before the busy pickers: its note comes first among the notes of the step
    assert completion.index("First, before the busy pickers") < completion.index("Then ")
