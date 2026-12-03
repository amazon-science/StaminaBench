"""Counts on hand-derived workloads: the three modes, a second COUNT (FAIL and EXTEND) and the end of a count."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=nut qty=6
    ORDER at=0 name=aaa prio=1 lines=nut:2
    ORDER at=0 name=bbb prio=1 lines=nut:2
    COUNT at=1 item=nut ticks=2
    COUNT at=2 item=nut ticks=1
    ORDER at=2 name=ccc prio=1 lines=nut:1
    COUNT at=2 item=rope ticks=1
    END at=7
"""


def test_counts_full_and_fail():
    # FULL: from 1 to 2 T2 is frozen and ccc takes nothing; the second COUNT of nut fails. Both counts end at 3, in
    # alphabetical order, nut with 4 units on hand (6 - 2) and rope with none; then ccc takes its unit and P1 picks.
    spec = spec_of(pickers=1, features={"counts": {"mode": "FULL", "again": "FAIL"}})
    assert run(spec, WORKLOAD.replace("END at=7", "END at=6")) == [
        "0 RECEIVE L1 nut 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa nut 2 L1",
        "0 ALLOC T2 bbb nut 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 COUNTING nut 3", "1 SHIP aaa 2 0",
        "2 COUNT_FAILED nut", "2 PLACED ccc 1", "2 COUNTING rope 3",
        "3 COUNTED nut 4", "3 COUNTED rope 0", "3 ALLOC T3 ccc nut 1 L1", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T3", "4 SHIP bbb 2 0",
        "5 PICKED P1 T3", "5 SHIP ccc 1 0",
        "END 6", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 2 2 4 0", "ORDER ccc SHIPPED 1 1 5 1",
        "ITEM nut 1 0 0 1", "PICKER P1 3 3",
    ]


def test_counts_tasks_and_extend():
    # TASKS: ccc takes its unit at 2 while nut is counted, but T2 and T3 wait until the count, extended at 2 from 3
    # to 4, ends.
    spec = spec_of(pickers=1, features={"counts": {"mode": "TASKS", "again": "EXTEND"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 nut 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa nut 2 L1",
        "0 ALLOC T2 bbb nut 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 COUNTING nut 3", "1 SHIP aaa 2 0",
        "2 COUNTING nut 4", "2 PLACED ccc 1", "2 COUNTING rope 3", "2 ALLOC T3 ccc nut 1 L1",
        "3 COUNTED rope 0",
        "4 COUNTED nut 4", "4 PICK P1 T2",
        "5 PICKED P1 T2", "5 PICK P1 T3", "5 SHIP bbb 2 0",
        "6 PICKED P1 T3", "6 SHIP ccc 1 0",
        "END 7", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 2 2 5 0", "ORDER ccc SHIPPED 1 1 6 0",
        "ITEM nut 1 0 0 1", "PICKER P1 3 3",
    ]


def test_counts_lots_picks_the_waiting_tasks():
    # LOTS: T2 is picked at 1 as usual, but ccc takes nothing until the count ends at 3 (nut has 2 units on hand).
    spec = spec_of(pickers=1, features={"counts": {"mode": "LOTS", "again": "FAIL"}})
    assert run(spec, WORKLOAD.replace("END at=7", "END at=5")) == [
        "0 RECEIVE L1 nut 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa nut 2 L1",
        "0 ALLOC T2 bbb nut 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 COUNTING nut 3", "1 PICK P1 T2", "1 SHIP aaa 2 0",
        "2 PICKED P1 T2", "2 COUNT_FAILED nut", "2 PLACED ccc 1", "2 COUNTING rope 3", "2 SHIP bbb 2 0",
        "3 COUNTED nut 2", "3 COUNTED rope 0", "3 ALLOC T3 ccc nut 1 L1", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 SHIP ccc 1 0",
        "END 5", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 2 2 2 0", "ORDER ccc SHIPPED 1 1 4 1",
        "ITEM nut 1 0 0 1", "PICKER P1 3 3",
    ]


def test_counts_do_not_stop_putaways():
    # nut is counted from 0 to 2, but P1 still puts L1 away at 0 (stored at 1); aaa takes its unit only at 2, after
    # COUNTED.
    spec = spec_of(pickers=1, features={"putaway": {"order": "FIRST", "ticks": 1},
                                        "counts": {"mode": "FULL", "again": "FAIL"}})
    assert run(spec, """
        RECEIVE at=0 item=nut qty=3
        COUNT at=0 item=nut ticks=2
        ORDER at=0 name=aaa prio=1 lines=nut:1
        END at=4
    """) == [
        "0 RECEIVE L1 nut 3", "0 COUNTING nut 2", "0 PLACED aaa 1", "0 PUTAWAY P1 L1",
        "1 STORED P1 L1",
        "2 COUNTED nut 3", "2 ALLOC T1 aaa nut 1 L1", "2 PICK P1 T1",
        "3 PICKED P1 T1", "3 SHIP aaa 1 0",
        "END 4", "ORDER aaa SHIPPED 1 1 3 2", "ITEM nut 2 0 0 1", "PICKER P1 1 1 1",
    ]


def test_counts_smoke_and_witnesses():
    smoke(["counts", "putaway", "locks", "cancel", "expiry", "breaks"])
    found = witnessed_changes("counts")
    assert found.get("add", 0) >= 8 and found.get("While an item is counted, its lots", 0) >= 12, found
    assert found.get("A COUNT command for an item that is being counted", 0) >= 5, found
