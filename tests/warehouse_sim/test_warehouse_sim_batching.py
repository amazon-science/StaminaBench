"""Batching on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_a_batch_of_one_lot():
    # P1 takes T1 (2 bolts of L1); T3 (4) would make 6 > 5 and is passed over, T4 (2) joins: 4 units. 1 tick plus 1
    # for T4: both are finished at 2, in number order. T2 and T3 come alone after it.
    spec = spec_of(pickers=1, features={"batching": {"by": "LOT", "max": 5, "extra": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        RECEIVE at=0 item=nut qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:1
        ORDER at=0 name=bbb prio=1 lines=bolt:4
        ORDER at=0 name=ccc prio=1 lines=bolt:2
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 RECEIVE L2 nut 9", "0 PLACED aaa 3", "0 PLACED bbb 4", "0 PLACED ccc 2",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa nut 1 L2", "0 ALLOC T3 bbb bolt 4 L1", "0 ALLOC T4 ccc bolt 2 L1",
        "0 PICK P1 T1", "0 PICK P1 T4",
        "2 PICKED P1 T1", "2 PICKED P1 T4", "2 PICK P1 T2", "2 SHIP ccc 2 0",
        "3 PICKED P1 T2", "3 PICK P1 T3", "3 SHIP aaa 3 0",
        "4 PICKED P1 T3", "4 SHIP bbb 4 0",
        "END 8", "ORDER aaa SHIPPED 3 3 3 0", "ORDER bbb SHIPPED 4 4 4 0", "ORDER ccc SHIPPED 2 2 2 0",
        "ITEM bolt 1 0 0", "ITEM nut 8 0 0", "PICKER P1 4 4 1",
    ]


def test_a_dropped_task_stops_the_batch():
    # T1 (aaa) and T2 (bbb) form a batch of L1 (3 ticks). aaa is cancelled at 1: T1 is dropped, the picker stops,
    # T2 waits again and P1 takes it alone at 1 (2 ticks).
    spec = spec_of(pickers=1, pick_ticks=2, features={"cancel": {"picking": "STOP", "restock": "NEW"},
                                                      "batching": {"by": "LOT", "max": 6, "extra": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        CANCEL at=1 name=aaa
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1", "0 PICK P1 T2",
        "1 CANCELLED aaa", "1 PICK P1 T2",
        "3 PICKED P1 T2", "3 SHIP bbb 2 0",
        "END 7", "ORDER aaa CANCELLED 0 1 1 0", "ORDER bbb SHIPPED 2 2 3 0", "ITEM bolt 7 0 0",
        "PICKER P1 1 3 1", "CANCELLED 1 0",
    ]


def test_a_batch_of_one_order_is_dropped_whole():
    # By order: T2 joins T1 (aaa, 3 units). Cancelling aaa drops T1, T2 goes back and is dropped as a waiting task.
    spec = spec_of(pickers=1, pick_ticks=2, tasks="ORDER",
                   features={"cancel": {"picking": "STOP", "restock": "NEW"},
                             "batching": {"by": "ORDER", "max": 4, "extra": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=aaa prio=1 lines=nut:1,bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        CANCEL at=1 name=aaa
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 5", "0 PLACED aaa 3", "0 PLACED bbb 1",
        "0 ALLOC T1 aaa nut 1 L2", "0 ALLOC T2 aaa bolt 2 L1", "0 ALLOC T3 bbb bolt 1 L1",
        "0 PICK P1 T1", "0 PICK P1 T2",
        "1 CANCELLED aaa", "1 PICK P1 T3",
        "3 PICKED P1 T3", "3 SHIP bbb 1 0",
        "END 6", "ORDER aaa CANCELLED 0 3 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ITEM bolt 4 0 0", "ITEM nut 5 0 0",
        "PICKER P1 1 3 1", "CANCELLED 1 0",
    ]


def test_batch_finishes_in_number_order_then_the_break():
    # PRIORITY allocates bbb first (T1), then aaa (T2). Task order ORDER: P1 takes T2 (order 1) first, T1 joins.
    # bbb is cancelled at 1 (FINISH): at 2, PICKED T1 then its line gives back 2 bolts (L2), PICKED T2, and only then
    # the pending break begins.
    spec = spec_of(pickers=1, pick_ticks=2, policy="PRIORITY", tasks="ORDER",
                   features={"cancel": {"picking": "FINISH", "restock": "NEW"}, "breaks": {"mode": "AFTER"},
                             "batching": {"by": "LOT", "max": 8, "extra": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=3 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        CANCEL at=1 name=bbb
        BREAK at=1 picker=P1 ticks=2
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 ALLOC T1 bbb bolt 2 L1",
        "0 ALLOC T2 aaa bolt 1 L1", "0 PICK P1 T2", "0 PICK P1 T1",
        "1 CANCELLED bbb",
        "2 PICKED P1 T1", "2 RESTOCK L2 bolt 2", "2 PICKED P1 T2", "2 BREAK P1 2", "2 SHIP aaa 1 0",
        "4 BACK P1",
        "END 6", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb CANCELLED 0 2 1 0", "ITEM bolt 8 0 0",
        "PICKER P1 2 2 2 1", "CANCELLED 1 2",
    ]


def test_batching_smoke_and_witnesses():
    smoke(["batching", "cancel", "breaks", "shifts", "zones", "sizes"], n_specs=10, n_workloads=10)
    found = witnessed_changes("batching")
    assert found.get("add", 0) >= 7, found
    assert found.get("A batch", 0) >= 7, found
