"""Waiting time: the policies STARVED and WAIT, the waiting streak and held orders, on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes, witnessed_under_policy

STARVING = """
    ORDER at=0 name=aaa prio=3 lines=bolt:1
    ORDER at=2 name=bbb prio=1 lines=bolt:1
    ORDER at=2 name=ccc prio=2 lines=bolt:1
    RECEIVE at=3 item=bolt qty=2
    END at=4
"""


@pytest.mark.parametrize("limit, takers, waits", [
    # At tick 3, aaa has waited in the tallies of 0, 1 and 2, bbb and ccc in that of 2. With a limit of 3 aaa is
    # starved and comes first; bbb (priority 1) takes the other unit.
    (3, ("aaa", "bbb"), (3, 1, 2)),
    # With a limit of 4 nobody is starved: by priority bbb, ccc, then aaa, which gets nothing.
    (4, ("bbb", "ccc"), (4, 1, 1)),
])
def test_starved_orders_come_first(limit, takers, waits):
    spec = spec_of(pickers=1, policy="STARVED", features={"waitpolicy": {"limit": limit, "measure": "TOTAL"}})
    out = run(spec, STARVING)
    assert out == [
        "0 PLACED aaa 1", "2 PLACED bbb 1", "2 PLACED ccc 1", "3 RECEIVE L1 bolt 2",
        f"3 ALLOC T1 {takers[0]} bolt 1 L1", f"3 ALLOC T2 {takers[1]} bolt 1 L1", "3 PICK P1 T1",
        "END 4", f"ORDER aaa OPEN 0 1 - {waits[0]}", f"ORDER bbb OPEN 0 1 - {waits[1]}",
        f"ORDER ccc OPEN 0 1 - {waits[2]}", "ITEM bolt 2 2 1", "PICKER P1 0 1",
    ]


STREAK = """
    RECEIVE at=0 item=bolt qty=1
    ORDER at=0 name=aaa prio=1 lines=bolt:3
    ORDER at=1 name=bbb prio=1 lines=bolt:1
    RECEIVE at=2 item=bolt qty=1
    RECEIVE at=3 item=bolt qty=1
    END at=4
"""


@pytest.mark.parametrize("measure, taker, waits", [
    # Tick 0: aaa takes 1. Tick 2: aaa (wait 2) before bbb (wait 1) takes 1 more, with both measures: aaa's streak
    # since tick 0 is 2. Tick 3: aaa's wait is 3 and bbb's 2, so TOTAL gives the unit to aaa; aaa's streak since
    # tick 2 is 1 (the tally of 2), and bbb's is 2, so STREAK gives it to bbb.
    ("TOTAL", "aaa", (3, 3)),
    ("STREAK", "bbb", (4, 2)),
])
def test_wait_with_total_and_streak(measure, taker, waits):
    spec = spec_of(pickers=1, policy="WAIT", features={"waitpolicy": {"limit": 3, "measure": measure}})
    out = run(spec, STREAK)
    # The order that gets the unit at 3 has no need in the tally of 3; the other one waits once more. P1 is busy in
    # the tallies of 0, 2 and 3 and finished T1 and T2.
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 1",
        "2 RECEIVE L2 bolt 1", "2 ALLOC T2 aaa bolt 1 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 RECEIVE L3 bolt 1", f"3 ALLOC T3 {taker} bolt 1 L3", "3 PICK P1 T3",
        "END 4", f"ORDER aaa OPEN 0 3 - {waits[0]}", f"ORDER bbb OPEN 0 1 - {waits[1]}", "ITEM bolt 1 1 1",
        "PICKER P1 2 3",
    ]


def test_held_ticks_do_not_count():
    # aaa is HELD in the tallies of 0, 1 and 2 and waits only in that of 3: wait 1 at tick 4. bbb waits in the
    # tallies of 1, 2 and 3: wait 3, starved. So bbb (priority 3) comes before aaa (priority 1).
    spec = spec_of(pickers=1, policy="STARVED", features={"holds": {"tasks": "KEEP"},
                                                         "waitpolicy": {"limit": 3, "measure": "STREAK"}})
    out = run(spec, """
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        HOLD at=0 name=aaa
        ORDER at=1 name=bbb prio=3 lines=bolt:1
        RELEASE at=3 name=aaa
        RECEIVE at=4 item=bolt qty=1
        END at=5
    """)
    assert out == [
        "0 PLACED aaa 1", "0 HELD aaa", "1 PLACED bbb 1", "3 RELEASED aaa",
        "4 RECEIVE L1 bolt 1", "4 ALLOC T1 bbb bolt 1 L1", "4 PICK P1 T1",
        "END 5", "ORDER aaa OPEN 0 1 - 2 3", "ORDER bbb OPEN 0 1 - 3 0", "ITEM bolt 1 1 1", "PICKER P1 0 1",
    ]


def test_waitpolicy_smoke_and_witnesses():
    smoke(["waitpolicy", "holds", "aging", "rush", "topup", "credit", "waves", "cancel", "amend"], n_specs=10,
          n_workloads=10)
    found = witnessed_changes("waitpolicy")
    assert found.get("add", 0) >= 8, found
    assert sum(v for k, v in found.items() if k.startswith("The waiting time")) >= 5, found
    assert found.get("An order is", 0) >= 5, found
    found = witnessed_under_policy("waitpolicy", "WAIT", n_specs=6)
    assert sum(found.values()) >= 4, found
