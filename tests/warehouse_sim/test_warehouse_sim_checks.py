"""Checks: every n-th end of a picking is checked before the task is finished, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE_ORDERS = """
    RECEIVE at=0 item=bolt qty=5
    ORDER at=0 name=aaa prio=1 lines=bolt:1
    ORDER at=0 name=bbb prio=1 lines=bolt:1
    ORDER at=0 name=ccc prio=1 lines=bolt:1
    END at=5
"""


def test_every_second_picking_of_a_picker_is_checked():
    # The picking of T1 ends at 1 (count 1): PICKED. That of T2 ends at 2 (count 2): CHECK, 1 tick, so T2 is
    # finished at 3, and that finish does not count. T3's picking ends at 4 (count 3): PICKED. P1 is busy at 0 to 3.
    spec = spec_of(pickers=1, features={"checks": {"every": 2, "ticks": 1, "count": "PICKER"}})
    assert run(spec, THREE_ORDERS) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0",
        "2 CHECK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3", "3 SHIP bbb 1 0",
        "4 PICKED P1 T3", "4 SHIP ccc 1 0",
        "END 5", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ORDER ccc SHIPPED 1 1 4 0",
        "ITEM bolt 2 0 0", "PICKER P1 3 4 1",
    ]


FOUR_ORDERS = """
    RECEIVE at=0 item=bolt qty=5
    ORDER at=0 name=aaa prio=1 lines=bolt:1
    ORDER at=0 name=bbb prio=1 lines=bolt:1
    ORDER at=0 name=ccc prio=1 lines=bolt:1
    ORDER at=0 name=ddd prio=1 lines=bolt:1
    END at=6
"""


def test_the_warehouse_counts_in_picker_order():
    # One count for both pickers. At 1, P1's end of T1 counts 1 (PICKED), then P2's end of T2 counts 2: CHECK of 2
    # ticks, so P2 finishes T2 at 3. At 2, T3 counts 3. At 3, P1's end of T4 counts 4: CHECK, written before P2's
    # PICKED of T2, since the pickers are taken in picker order; P1 finishes T4 at 5.
    spec = spec_of(pickers=2, features={"checks": {"every": 2, "ticks": 2, "count": "WAREHOUSE"}})
    assert run(spec, FOUR_ORDERS) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 PLACED ddd 1",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1",
        "0 ALLOC T4 ddd bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 CHECK P2 T2", "1 PICK P1 T3", "1 SHIP aaa 1 0",
        "2 PICKED P1 T3", "2 PICK P1 T4", "2 SHIP ccc 1 0",
        "3 CHECK P1 T4", "3 PICKED P2 T2", "3 SHIP bbb 1 0",
        "5 PICKED P1 T4", "5 SHIP ddd 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ORDER ccc SHIPPED 1 1 2 0",
        "ORDER ddd SHIPPED 1 1 5 0", "ITEM bolt 1 0 0", "PICKER P1 3 5 1", "PICKER P2 1 3 1",
    ]


def test_each_picker_counts_alone():
    # Each picker has its own count: P1 ends T1 (1) and T3 (2: CHECK at 2, 2 ticks, finished at 4); P2 ends T2 (1)
    # and T4 (2: CHECK at 2, finished at 4).
    spec = spec_of(pickers=2, features={"checks": {"every": 2, "ticks": 2, "count": "PICKER"}})
    assert run(spec, FOUR_ORDERS) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 PLACED ddd 1",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1",
        "0 ALLOC T4 ddd bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICK P1 T3", "1 PICK P2 T4", "1 SHIP aaa 1 0", "1 SHIP bbb 1 0",
        "2 CHECK P1 T3", "2 CHECK P2 T4",
        "4 PICKED P1 T3", "4 PICKED P2 T4", "4 SHIP ccc 1 0", "4 SHIP ddd 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 1 0", "ORDER ccc SHIPPED 1 1 4 0",
        "ORDER ddd SHIPPED 1 1 4 0", "ITEM bolt 1 0 0", "PICKER P1 2 4 1", "PICKER P2 2 4 1",
    ]


def test_a_batch_is_checked_as_a_whole():
    # aaa's two tasks form a batch (by ORDER). Its picking ends at 1: T1 counts 1, T2 counts 2, so the batch is
    # checked, named after T2. Both tasks are finished at 2, after the check of 1 tick. T3's end at 3 counts 3.
    spec = spec_of(pickers=1, features={"batching": {"by": "ORDER", "max": 4, "extra": "NONE"},
                                        "checks": {"every": 2, "ticks": 1, "count": "PICKER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:1,nut:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        END at=4
    """) == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 nut 2", "0 PLACED aaa 2", "0 PLACED bbb 1",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 aaa nut 1 L2", "0 ALLOC T3 bbb bolt 1 L1",
        "0 PICK P1 T1", "0 PICK P1 T2",
        "1 CHECK P1 T2",
        "2 PICKED P1 T1", "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 2 0",
        "3 PICKED P1 T3", "3 SHIP bbb 1 0",
        "END 4", "ORDER aaa SHIPPED 2 2 2 0", "ORDER bbb SHIPPED 1 1 3 0", "ITEM bolt 1 0 0", "ITEM nut 1 0 0",
        "PICKER P1 3 3 1 1",
    ]


def test_a_break_stops_the_check():
    # T2's picking ends at 2 (count 2): CHECK of 2 ticks. The break at 3 (NOW) stops it: T2 waits again and no
    # PICKED is written. P1 is back at 4 and begins T2 anew; its end at 5 counts 3: PICKED.
    spec = spec_of(pickers=1, features={"breaks": {"mode": "NOW"},
                                        "checks": {"every": 2, "ticks": 2, "count": "PICKER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        BREAK at=3 picker=P1 ticks=1
        END at=6
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0",
        "2 CHECK P1 T2",
        "3 BREAK P1 1",
        "4 BACK P1", "4 PICK P1 T2",
        "5 PICKED P1 T2", "5 SHIP bbb 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 5 0", "ITEM bolt 3 0 0", "PICKER P1 2 4 1 1",
    ]


def test_smoke():
    smoke(["checks"])
    smoke(["checks", "batching", "sizes", "fatigue", "breaks", "shifts", "preempt", "travel", "cancel", "due"],
          n_specs=10, seed=1)


def test_changes_are_witnessed():
    found = witnessed_changes("checks")
    assert found.get("add", 0) >= 7, found
    for key in ("The ends of pickings are", "The checks", "A check"):
        assert found.get(key, 0) >= 5, (key, found)
