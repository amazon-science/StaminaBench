"""Largest orders: the policies LARGEST and UNITS and the place of priorities in them, on hand-derived workloads."""

import pytest

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes, witnessed_under_policy

SAME_SIZE = """
    RECEIVE at=0 item=bolt qty=4
    ORDER at=0 name=aaa prio=1 lines=bolt:1
    ORDER at=0 name=bbb prio=3 lines=bolt:3
    ORDER at=0 name=ccc prio=2 lines=bolt:3
    END at=1
"""


@pytest.mark.parametrize("prio, allocs, waits", [
    # NONE: bbb and ccc both need 3, by number bbb first: bbb takes 3 and ccc the last unit; aaa gets nothing.
    ("NONE", ["0 ALLOC T1 bbb bolt 3 L1", "0 ALLOC T2 ccc bolt 1 L1"], (1, 0, 1)),
    # TIES: equal need 3, then priority: ccc (2) before bbb (3).
    ("TIES", ["0 ALLOC T1 ccc bolt 3 L1", "0 ALLOC T2 bbb bolt 1 L1"], (1, 1, 0)),
    # FIRST: priority first: aaa (1), ccc (2), bbb (3); bbb finds no free unit.
    ("FIRST", ["0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 ccc bolt 3 L1"], (0, 1, 0)),
])
def test_largest_and_the_place_of_priorities(prio, allocs, waits):
    spec = spec_of(pickers=1, policy="LARGEST", features={"largest": {"prio": prio}})
    out = run(spec, SAME_SIZE)
    # The need of the item at the end is 3 in every case: 7 units are needed and 4 are allocated.
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 PLACED aaa 1", "0 PLACED bbb 3", "0 PLACED ccc 3", *allocs, "0 PICK P1 T1",
        "END 1", f"ORDER aaa OPEN 0 1 - {waits[0]}", f"ORDER bbb OPEN 0 3 - {waits[1]}",
        f"ORDER ccc OPEN 0 3 - {waits[2]}", "ITEM bolt 4 4 3", "PICKER P1 0 1",
    ]


def test_units_ranks_by_units_then_need():
    # Tick 0: aaa and bbb have 4 units and a need of 4, so aaa (number 1) goes first and takes one bolt and one nut;
    # ccc (3 units) finds nothing. Tick 1: aaa and bbb still have 4 units each, but bbb needs 4 and aaa only 2, so bbb
    # goes first and takes 3 nuts from L4; then aaa takes its last bolt from L3 and finds no nut; ccc (3 units) comes
    # last and takes the 2 bolts left in L3. (LARGEST would take bbb, ccc, aaa: ccc would get 3 bolts.)
    spec = spec_of(pickers=1, policy="UNITS", features={"largest": {"prio": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:2
        ORDER at=0 name=bbb prio=1 lines=nut:4
        ORDER at=0 name=ccc prio=1 lines=bolt:3
        RECEIVE at=1 item=bolt qty=3
        RECEIVE at=1 item=nut qty=3
        END at=2
    """)
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 RECEIVE L2 nut 1", "0 PLACED aaa 4", "0 PLACED bbb 4", "0 PLACED ccc 3",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L3 bolt 3", "1 RECEIVE L4 nut 3",
        "1 ALLOC T3 bbb nut 3 L4", "1 ALLOC T4 aaa bolt 1 L3", "1 ALLOC T5 ccc bolt 2 L3", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 4 - 2", "ORDER bbb OPEN 0 4 - 2", "ORDER ccc OPEN 0 3 - 2",
        "ITEM bolt 3 3 1", "ITEM nut 4 4 2", "PICKER P1 1 2",
    ]


def test_units_with_priority_first_and_a_rushed_order():
    # FIRST: priority first, then units. ccc is rushed, so it comes first whatever the policy. Then aaa (priority 1)
    # before bbb and ddd (priority 2), and among these ddd (5 units) before bbb (2 units). Stock 6: ccc 1, aaa 1,
    # ddd 4 of 5; bbb gets nothing.
    spec = spec_of(pickers=1, policy="UNITS", features={"rush": {"among": "COMMAND"}, "largest": {"prio": "FIRST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=2 lines=bolt:2
        ORDER at=0 name=ccc prio=3 lines=bolt:1
        ORDER at=0 name=ddd prio=2 lines=bolt:5
        RUSH at=0 name=ccc
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 6", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 PLACED ccc 1", "0 PLACED ddd 5", "0 RUSHED ccc",
        "0 ALLOC T1 ccc bolt 1 L1", "0 ALLOC T2 aaa bolt 1 L1", "0 ALLOC T3 ddd bolt 4 L1", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 1 - 0 0", "ORDER bbb OPEN 0 2 - 1 0", "ORDER ccc OPEN 0 1 - 0 1",
        "ORDER ddd OPEN 0 5 - 1 0", "ITEM bolt 6 6 3", "PICKER P1 0 1",
    ]


def test_largest_smoke_and_witnesses():
    smoke(["largest", "rush", "topup", "noskip", "credit", "waves", "holds", "caps", "amend", "kits"], n_specs=10,
          n_workloads=10)
    found = witnessed_changes("largest")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
    found = witnessed_under_policy("largest", "UNITS", n_specs=6)
    assert sum(found.values()) >= 6, found
