"""Utilization on hand-derived workloads."""

import random

from staminabench.benchmarks.warehouse_sim.changes import param_steps, telling_workload
from staminabench.benchmarks.warehouse_sim.features import BY_NAME
from staminabench.benchmarks.warehouse_sim.sampling import sample_initial_spec
from warehouse_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=5
    ORDER at=2 name=aaa prio=1 lines=bolt:2
    ORDER at=3 name=bbb prio=2 lines=bolt:3
    {extra}
    END at=8
"""
# Two pickers, 2 pick ticks. P1 begins T1 at 2 and finishes it at 4; P2 begins T2 at 3 and finishes it at 5. Busy in
# the tally steps: P1 at 2 and 3, P2 at 3 and 4.
EVENTS = ["0 RECEIVE L1 bolt 5", "2 PLACED aaa 2", "2 ALLOC T1 aaa bolt 2 L1", "2 PICK P1 T1",
          "3 PLACED bbb 3", "3 ALLOC T2 bbb bolt 3 L1", "3 PICK P2 T2",
          "4 PICKED P1 T1", "4 SHIP aaa 2 0", "5 PICKED P2 T2", "5 SHIP bbb 3 0"]
REPORT = ["END 8", "ORDER aaa SHIPPED 2 2 4 0", "ORDER bbb SHIPPED 3 3 5 0", "ITEM bolt 0 0 0"]


def util(features, extra=""):
    return run(spec_of(pickers=2, pick_ticks=2, features=features), WORKLOAD.format(extra=extra))


def test_from_tick_zero():
    # 8 tally steps each, on duty in all of them; busy 2, idle 6: ⌊200 / 8⌋ = 25. ALL: 16 16 4 12, ⌊400 / 16⌋ = 25.
    out = util({"utilization": {"start": "ZERO", "base": "RUN"}})
    assert out == EVENTS + REPORT + ["PICKER P1 1 2", "PICKER P2 1 2", "UTIL P1 8 8 2 6 25", "UTIL P2 8 8 2 6 25",
                                     "UTIL ALL 16 16 4 12 25"]


def test_from_the_first_pick():
    # P1 counts the tally steps 2 to 7 (6, busy 2, idle 4: 33), P2 those of 3 to 7 (5, busy 2, idle 3: 40). ALL: 11
    # ticks, busy 4: ⌊400 / 11⌋ = 36.
    out = util({"utilization": {"start": "FIRST", "base": "RUN"}})
    assert out == EVENTS + REPORT + ["PICKER P1 1 2", "PICKER P2 1 2", "UTIL P1 6 6 2 4 33", "UTIL P2 5 5 2 3 40",
                                     "UTIL ALL 11 11 4 7 36"]
    # A picker that never begins a task counts no tally step: P2 of a run without bbb.
    spec = spec_of(pickers=2, pick_ticks=2, features={"utilization": {"start": "FIRST", "base": "DUTY"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=2 name=aaa prio=1 lines=bolt:2
        END at=8
    """)
    assert out[-3:] == ["UTIL P1 6 6 2 4 33", "UTIL P2 0 0 0 0 -", "UTIL ALL 6 6 2 4 33"], out


def test_breaks_are_off_duty():
    # P2 finishes T2 in the completion step of 5, is IDLE when its BREAK command takes effect and is AWAY in the tally
    # steps of 5 and 6; it comes back at 7. ZERO, DUTY: P2 has 8 ticks, 6 on duty, busy 2, idle 4 (0, 1, 2 and 7):
    # ⌊200 / 6⌋ = 33. ALL: 16 ticks, 14 on duty, busy 4, idle 10: ⌊400 / 14⌋ = 28.
    features = {"breaks": {"mode": "AFTER"}, "utilization": {"start": "ZERO", "base": "DUTY"}}
    events = EVENTS[:9] + ["5 PICKED P2 T2", "5 BREAK P2 2", "5 SHIP bbb 3 0", "7 BACK P2"]
    pickers = ["PICKER P1 1 2 0", "PICKER P2 1 2 2"]
    out = util(features, "BREAK at=5 picker=P2 ticks=2")
    assert out == events + REPORT + pickers + ["UTIL P1 8 8 2 6 25", "UTIL P2 8 6 2 4 33", "UTIL ALL 16 14 4 10 28"]
    # RUN: P2 2 of 8, 25; ALL 4 of 16, 25.
    features["utilization"]["base"] = "RUN"
    out = util(features, "BREAK at=5 picker=P2 ticks=2")
    assert out == events + REPORT + pickers + ["UTIL P1 8 8 2 6 25", "UTIL P2 8 6 2 4 25", "UTIL ALL 16 14 4 10 25"]
    # FIRST, DUTY: P2 counts 3 to 7: 5 ticks, on duty at 3, 4 and 7, busy 2, idle 1: ⌊200 / 3⌋ = 66. P1: 6 6 2 4 33.
    # ALL: 11 ticks, 9 on duty, busy 4, idle 5: ⌊400 / 9⌋ = 44.
    features["utilization"] = {"start": "FIRST", "base": "DUTY"}
    out = util(features, "BREAK at=5 picker=P2 ticks=2")
    assert out == events + REPORT + pickers + ["UTIL P1 6 6 2 4 33", "UTIL P2 5 3 2 1 66", "UTIL ALL 11 9 4 5 44"]


def test_utilization_smoke_and_witnesses():
    smoke(["utilization", "cancel", "expiry", "breaks", "shifts", "putaway", "idlework", "due", "batching",
           "preempt"])
    found = witnessed_changes("utilization")
    assert found.get("add", 0) >= 7, found
    assert found.get("The utilization of a picker", 0) >= 6, found


def test_the_base_shows_with_breaks_or_shifts():
    # Without breaks and shifts the duty is the ticks, and no base change is offered; with one of them it shows.
    rnd = random.Random(0)
    changes = BY_NAME["utilization"].param_changes(spec_of(), {"start": "ZERO", "base": "RUN"}, rnd)
    assert all(c.key != "base" for c in changes)
    found = 0
    for k in range(10):
        spec = with_features(sample_initial_spec(rnd), ["breaks" if k % 2 else "shifts", "utilization"], rnd)
        for s in param_steps(spec, rnd):
            if "utilization" in s.entities and "rate" in s.summary:
                found += telling_workload(s.patch(spec), spec, ("breaks" if k % 2 else "shifts",), rnd) is not None
    assert found >= 7, found
