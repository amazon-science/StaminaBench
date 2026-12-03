"""Affinity: the orders of the tasks that a picker finished change which waiting task it takes first, on
hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

LATE_NUT = """
    RECEIVE at=0 item=bolt qty=5
    ORDER at=0 name=aaa prio=1 lines=bolt:1,nut:1
    ORDER at=0 name=bbb prio=1 lines=bolt:1
    RECEIVE at=1 item=nut qty=2
    END at=4
"""


def test_stay_takes_the_order_of_the_last_task_first():
    # At 0, T1 (aaa bolt) and T2 (bbb bolt); the nut is short. P1 has no affinity order yet and takes T1. At 1 it
    # finished T1 (aaa), the nut arrives and T3 (aaa nut) is created: STAY puts aaa's T3 before T2. Same picks:
    # the PICK of T3 (aaa, after T1 of aaa).
    spec = spec_of(pickers=1, features={"affinity": {"mode": "STAY", "memory": "LAST"}})
    assert run(spec, LATE_NUT) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L2 nut 2", "1 ALLOC T3 aaa nut 1 L2", "1 PICK P1 T3",
        "2 PICKED P1 T3", "2 PICK P1 T2", "2 SHIP aaa 2 0",
        "3 PICKED P1 T2", "3 SHIP bbb 1 0",
        "END 4", "ORDER aaa SHIPPED 2 2 2 1", "ORDER bbb SHIPPED 1 1 3 0", "ITEM bolt 3 0 0", "ITEM nut 1 0 0",
        "PICKER P1 3 3 1",
    ]


def test_spread_takes_the_order_of_the_last_task_last():
    # SPREAD: at 1 aaa's T3 goes after T2 (bbb). At 2 the affinity order is bbb, and T3 is the only waiting task.
    # No PICK follows a finished task of the same order.
    spec = spec_of(pickers=1, features={"affinity": {"mode": "SPREAD", "memory": "LAST"}})
    assert run(spec, LATE_NUT) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L2 nut 2", "1 ALLOC T3 aaa nut 1 L2", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP bbb 1 0",
        "3 PICKED P1 T3", "3 SHIP aaa 2 0",
        "END 4", "ORDER aaa SHIPPED 2 2 3 1", "ORDER bbb SHIPPED 1 1 2 0", "ITEM bolt 3 0 0", "ITEM nut 1 0 0",
        "PICKER P1 3 3 0",
    ]


THREE_ORDERS = """
    RECEIVE at=0 item=bolt qty=5
    ORDER at=0 name=yyy prio=1 lines=bolt:1,nut:1
    ORDER at=0 name=xxx prio=1 lines=bolt:1
    ORDER at=1 name=zzz prio=1 lines=bolt:1
    RECEIVE at=2 item=nut qty=2
    END at=5
"""
THREE_HEAD = [
    "0 RECEIVE L1 bolt 5", "0 PLACED yyy 2", "0 PLACED xxx 1", "0 ALLOC T1 yyy bolt 1 L1", "0 ALLOC T2 xxx bolt 1 L1",
    "0 PICK P1 T1",
    "1 PICKED P1 T1", "1 PLACED zzz 1", "1 ALLOC T3 zzz bolt 1 L1", "1 PICK P1 T2",
    "2 PICKED P1 T2", "2 RECEIVE L2 nut 2", "2 ALLOC T4 yyy nut 1 L2",
]


def test_recent_keeps_the_older_orders():
    # At 1, yyy (T1) has no waiting task, so FIFO gives T2 (xxx) before T3 (zzz). At 2 the list is xxx, yyy: xxx
    # has no waiting task, yyy has T4, which comes before T3 (zzz, not in the list).
    spec = spec_of(pickers=1, features={"affinity": {"mode": "STAY", "memory": "RECENT"}})
    assert run(spec, THREE_ORDERS) == THREE_HEAD + [
        "2 PICK P1 T4", "2 SHIP xxx 1 0",
        "3 PICKED P1 T4", "3 PICK P1 T3", "3 SHIP yyy 2 0",
        "4 PICKED P1 T3", "4 SHIP zzz 1 0",
        "END 5", "ORDER yyy SHIPPED 2 2 3 2", "ORDER xxx SHIPPED 1 1 2 0", "ORDER zzz SHIPPED 1 1 4 0",
        "ITEM bolt 2 0 0", "ITEM nut 1 0 0", "PICKER P1 4 4 0",
    ]


def test_last_forgets_the_older_orders():
    # LAST: at 2 the affinity order is xxx, which has no waiting task, so FIFO gives T3 (zzz) before T4 (yyy).
    spec = spec_of(pickers=1, features={"affinity": {"mode": "STAY", "memory": "LAST"}})
    assert run(spec, THREE_ORDERS) == THREE_HEAD + [
        "2 PICK P1 T3", "2 SHIP xxx 1 0",
        "3 PICKED P1 T3", "3 PICK P1 T4", "3 SHIP zzz 1 0",
        "4 PICKED P1 T4", "4 SHIP yyy 2 0",
        "END 5", "ORDER yyy SHIPPED 2 2 4 2", "ORDER xxx SHIPPED 1 1 2 0", "ORDER zzz SHIPPED 1 1 3 0",
        "ITEM bolt 2 0 0", "ITEM nut 1 0 0", "PICKER P1 4 4 0",
    ]


def test_affinity_comes_before_task_priorities():
    # At 1, P1 finished T1 of aaa (prio 3); T2 (aaa nut) and T3 (bbb, prio 1) wait. Affinity comes before the
    # priorities: T2 first. TASKPRIO: T1 and T2 of priority 3, T3 of priority 1.
    spec = spec_of(pickers=1, features={"affinity": {"mode": "STAY", "memory": "LAST"},
                                        "taskprio": {"levels": "ALL", "ties": "CORE"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=3 lines=bolt:1,nut:1
        RECEIVE at=1 item=nut qty=1
        ORDER at=1 name=bbb prio=1 lines=bolt:1
        END at=4
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 2", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L2 nut 1", "1 PLACED bbb 1", "1 ALLOC T2 aaa nut 1 L2",
        "1 ALLOC T3 bbb bolt 1 L1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 2 0",
        "3 PICKED P1 T3", "3 SHIP bbb 1 0",
        "END 4", "ORDER aaa SHIPPED 2 2 2 1", "ORDER bbb SHIPPED 1 1 3 0", "ITEM bolt 3 0 0", "ITEM nut 0 0 0",
        "PICKER P1 3 3 1", "TASKPRIO 1 0 2",
    ]


def test_smoke():
    smoke(["affinity"])
    smoke(["affinity", "taskprio", "rush", "zones", "travel", "preempt", "batching", "splitpick", "cancel"],
          n_specs=10, seed=1)


def test_changes_are_witnessed():
    found = witnessed_changes("affinity")
    assert found.get("add", 0) >= 7, found
    assert found.get("A picker", 0) >= 12, found  # the mode and the memory changes share this key
