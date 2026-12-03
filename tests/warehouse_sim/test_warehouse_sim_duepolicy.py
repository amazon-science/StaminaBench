"""Slack: the policies SLACK and CRITICAL, the work of an order and the ties, on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes, witnessed_under_policy

GROUPS = """
    ORDER at=0 name=aaa prio=1 lines=bolt:1 due=1
    ORDER at=0 name=bbb prio=1 lines=bolt:3 due=2
    ORDER at=0 name=ccc prio=1 lines=bolt:2 due=5
    ORDER at=0 name=ddd prio=1 lines=bolt:1 due=4
    ORDER at=0 name=eee prio=1 lines=bolt:3 due=6
    ORDER at=0 name=fff prio=1 lines=bolt:1
    RECEIVE at=2 item=bolt qty=7
    END at=3
"""


@pytest.mark.parametrize("policy, allocs, waits", [
    # CRITICAL at tick 2: aaa (due 1, late since the tally of 1) and bbb (due 2) are due at t or earlier: by due tick,
    # aaa then bbb. Then the critical ratios: eee ⌊4 × 10 / 3⌋ = 13, ccc ⌊3 × 10 / 2⌋ = 15, ddd ⌊2 × 10 / 1⌋ = 20.
    # fff, without a due tick, is last. The 7 units go to aaa 1, bbb 3 and eee 3.
    ("CRITICAL", ["2 ALLOC T1 aaa bolt 1 L1", "2 ALLOC T2 bbb bolt 3 L1", "2 ALLOC T3 eee bolt 3 L1"],
     (2, 2, 3, 3, 2, 3)),
    # SLACK at tick 2: bbb 2 - 2 - 3 = -3, aaa 1 - 2 - 1 = -2, then ccc, ddd and eee all 1, by number; fff last.
    # The 7 units go to bbb 3, aaa 1, ccc 2 and ddd 1.
    ("SLACK", ["2 ALLOC T1 bbb bolt 3 L1", "2 ALLOC T2 aaa bolt 1 L1", "2 ALLOC T3 ccc bolt 2 L1",
               "2 ALLOC T4 ddd bolt 1 L1"], (2, 2, 2, 2, 3, 3)),
])
def test_critical_groups_and_slack(policy, allocs, waits):
    spec = spec_of(pickers=1, policy=policy, features={"due": {"late": "KEEP"},
                                                      "duepolicy": {"work": "NEED", "ties": "NUMBER"}})
    out = run(spec, GROUPS)
    # Every order waits in the tallies of 0 and 1, and those that got no unit at 2 also then. aaa is late at 1 and
    # bbb at 2, both not terminated at the end, 3: lateness 2 and 1.
    names = ["aaa", "bbb", "ccc", "ddd", "eee", "fff"]
    units = [1, 3, 2, 1, 3, 1]
    late = [2, 1, 0, 0, 0, 0]
    assert out == [
        *[f"0 PLACED {n} {u}" for n, u in zip(names, units)], "1 LATE aaa",
        "2 RECEIVE L1 bolt 7", *allocs, "2 PICK P1 T1", "2 LATE bbb",
        "END 3", *[f"ORDER {n} OPEN 0 {u} - {w} {k}" for n, u, w, k in zip(names, units, waits, late)],
        "ITEM bolt 7 7 4", "PICKER P1 0 1",
    ]


WORK = """
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=aaa prio=2 lines=bolt:4 due=8
    ORDER at=0 name=bbb prio=1 lines=bolt:1 due=6
    ORDER at=1 name=ccc prio=1 lines=bolt:1 due=5
    RECEIVE at=1 item=bolt qty=1
    END at=2
"""


@pytest.mark.parametrize("work, ties, taker", [
    # Tick 0: aaa (slack 8 - 0 - 4 = 4) before bbb (5) takes both units. Tick 1, one unit:
    # NEED: aaa 8 - 1 - 2 = 5, bbb 6 - 1 - 1 = 4, ccc 5 - 1 - 1 = 3: ccc.
    ("NEED", "NUMBER", "ccc"),
    # UNSHIPPED: aaa has 2 needed and 2 picked units: 8 - 1 - 4 = 3, a tie with ccc. By number aaa, by priority ccc.
    ("UNSHIPPED", "NUMBER", "aaa"),
    ("UNSHIPPED", "PRIORITY", "ccc"),
])
def test_work_and_ties(work, ties, taker):
    spec = spec_of(pickers=1, policy="SLACK", features={"due": {"late": "KEEP"},
                                                       "duepolicy": {"work": work, "ties": ties}})
    out = run(spec, WORK)
    # aaa and bbb need units in both tallies; ccc waits in the tally of 1 only when it got nothing. Either way 3
    # units are needed at the end, and L2's unit is reserved.
    waits = (2, 2, 0) if taker == "ccc" else (2, 2, 1)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 4", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED ccc 1", "1 RECEIVE L2 bolt 1", f"1 ALLOC T2 {taker} bolt 1 L2", "1 PICK P1 T2",
        "END 2", f"ORDER aaa OPEN 0 4 - {waits[0]} 0", f"ORDER bbb OPEN 0 1 - {waits[1]} 0",
        f"ORDER ccc OPEN 0 1 - {waits[2]} 0", "ITEM bolt 1 1 3", "PICKER P1 1 2",
    ]


def test_critical_under_close_ranks_an_order_due_now_first():
    # due CLOSE: at tick 1, aaa (due 1) is due at t and comes first even though bbb's ratio ⌊(2 - 1) × 10 / 3⌋ = 3
    # is small; aaa takes the only unit. In the tally of 1 aaa is late and closes: its task T1 is dropped, so that
    # the unit is free again, and bbb (due at t at tick 2, first) takes it at tick 2. P1 is busy in the tallies of 1
    # and 2: the busy ticks grow before the late orders close.
    spec = spec_of(pickers=1, pick_ticks=3, policy="CRITICAL",
                   features={"due": {"late": "CLOSE"}, "duepolicy": {"work": "NEED", "ties": "NUMBER"}})
    out = run(spec, """
        ORDER at=0 name=aaa prio=1 lines=bolt:1 due=1
        ORDER at=0 name=bbb prio=1 lines=bolt:3 due=2
        RECEIVE at=1 item=bolt qty=1
        END at=3
    """)
    assert out == [
        "0 PLACED aaa 1", "0 PLACED bbb 3",
        "1 RECEIVE L1 bolt 1", "1 ALLOC T1 aaa bolt 1 L1", "1 PICK P1 T1", "1 LATE aaa", "1 CLOSED aaa",
        "2 ALLOC T2 bbb bolt 1 L1", "2 PICK P1 T2", "2 LATE bbb", "2 CLOSED bbb",
        "END 3", "ORDER aaa CLOSED 0 1 1 1 0", "ORDER bbb CLOSED 0 3 2 3 0", "ITEM bolt 1 0 0", "PICKER P1 0 2",
    ]


def test_duepolicy_smoke_and_witnesses():
    smoke(["duepolicy", "rush", "topup", "credit", "waves", "holds", "amend", "returns", "kits"], n_specs=10,
          n_workloads=10)
    found = witnessed_changes("duepolicy")
    assert found.get("add", 0) >= 8, found
    assert sum(v for k, v in found.items() if k.startswith("The work")) >= 5, found
    assert found.get("The policies `SLACK` and `CRITICAL`", 0) >= 4, found
    found = witnessed_under_policy("duepolicy", "CRITICAL", n_specs=6)
    assert sum(found.values()) >= 6, found
