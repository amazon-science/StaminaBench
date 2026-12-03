"""Snapshots on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_snapshot_at_its_command_lists_lots_tasks_and_pickers():
    # COMMAND: both snapshots of tick 1 are written in the commands step at their places in file order. P1 began T1
    # at 0 with 2 ticks; the completion step of tick 1 took them to 1. The first snapshot comes before the RECEIVE of
    # L2, the second after it; neither sees T3, which the allocation step of tick 1 creates. L1 has 3 on hand, all
    # reserved by T1 and T2; T2 is the only waiting task.
    spec = spec_of(pickers=1, pick_ticks=2, features={"snapshot": {"when": "COMMAND", "show": "TASKS",
                                                                    "lots": "ONHAND"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:1,nut:1
        SNAPSHOT at=1
        RECEIVE at=1 item=nut qty=2
        SNAPSHOT at=1
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 SNAPSHOT 1", "1 STOCK L1 bolt 3 3", "1 QUEUE T2 bbb bolt 1 L1", "1 WORKER P1 BUSY T1 1",
        "1 RECEIVE L2 nut 2",
        "1 SNAPSHOT 2", "1 STOCK L1 bolt 3 3", "1 STOCK L2 nut 2 0", "1 QUEUE T2 bbb bolt 1 L1",
        "1 WORKER P1 BUSY T1 1",
        "1 ALLOC T3 bbb nut 1 L2",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 2 0",
        "4 PICKED P1 T2", "4 PICK P1 T3",
        "END 5", "ORDER aaa SHIPPED 2 2 2 0", "ORDER bbb OPEN 0 2 - 1", "ITEM bolt 0 0 0", "ITEM nut 2 1 0",
        "PICKER P1 2 5",
    ]


def test_snapshot_after_shipping_lists_open_orders_and_lots_with_free_units():
    # SHIPPING: the snapshots are written at the end of the shipping step. At 0, L1 (2 gear, both reserved by T1)
    # has no free unit and gets no line; ccc needs 1 gear and has 3 allocated units. P2 is AWAY. At 1, P1 finished
    # T1 (L1 is empty) and began T2 with 1 tick; ccc shipped its 2 picked gear (PARTIAL), so it has 1 allocated pin
    # and 2 shipped units. The two snapshots of tick 1 are written one after the other and are the same.
    spec = spec_of(pickers=2, pick_ticks=1, ship="PARTIAL", tasks="ORDER",
                   features={"breaks": {"mode": "NOW"},
                             "snapshot": {"when": "SHIPPING", "show": "ORDERS", "lots": "FREE"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=2
        RECEIVE at=0 item=pin qty=5
        ORDER at=0 name=ccc prio=2 lines=gear:3,pin:1
        BREAK at=0 picker=P2 ticks=3
        SNAPSHOT at=0
        SNAPSHOT at=1
        SNAPSHOT at=1
        END at=4
    """)
    snap = ["1 STOCK L2 pin 5 1", "1 NEEDS ccc 1 1 0 2", "1 WORKER P1 BUSY T2 1", "1 WORKER P2 AWAY - 0"]
    assert out == [
        "0 RECEIVE L1 gear 2", "0 RECEIVE L2 pin 5", "0 PLACED ccc 4", "0 BREAK P2 3",
        "0 ALLOC T1 ccc gear 2 L1", "0 ALLOC T2 ccc pin 1 L2", "0 PICK P1 T1",
        "0 SNAPSHOT 1", "0 STOCK L2 pin 5 1", "0 NEEDS ccc 1 3 0 0", "0 WORKER P1 BUSY T1 1",
        "0 WORKER P2 AWAY - 0",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP ccc 2 2",
        "1 SNAPSHOT 2", *snap, "1 SNAPSHOT 3", *snap,
        "2 PICKED P1 T2", "2 SHIP ccc 1 1",
        "3 BACK P2",
        "END 4", "ORDER ccc OPEN 3 4 - 4", "ITEM gear 0 0 1", "ITEM pin 4 0 0", "PICKER P1 2 2 0",
        "PICKER P2 0 0 3",
    ]


def test_snapshot_lists_the_queue_in_the_task_order():
    # Task order ORDER: T3 of aaa (order 1) comes before T2 of bbb (order 2), although T2 was created first. Only L3
    # has free units (2 of its 4 are reserved by T3). P1 began T1 at 0 with 3 ticks: 1 remains at tick 2.
    spec = spec_of(pickers=1, pick_ticks=3, tasks="ORDER",
                   features={"snapshot": {"when": "COMMAND", "show": "TASKS", "lots": "FREE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=1
        ORDER at=0 name=aaa prio=1 lines=bolt:1,nut:2
        ORDER at=0 name=bbb prio=1 lines=pin:1
        RECEIVE at=0 item=pin qty=1
        RECEIVE at=1 item=nut qty=4
        SNAPSHOT at=2
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 bolt 1", "0 PLACED aaa 3", "0 PLACED bbb 1", "0 RECEIVE L2 pin 1",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb pin 1 L2", "0 PICK P1 T1",
        "1 RECEIVE L3 nut 4", "1 ALLOC T3 aaa nut 2 L3",
        "2 SNAPSHOT 1", "2 STOCK L3 nut 4 2", "2 QUEUE T3 aaa nut 2 L3", "2 QUEUE T2 bbb pin 1 L2",
        "2 WORKER P1 BUSY T1 1",
        "END 3", "ORDER aaa OPEN 0 3 - 1", "ORDER bbb OPEN 0 1 - 0", "ITEM bolt 1 1 0", "ITEM nut 4 2 0",
        "ITEM pin 1 1 0", "PICKER P1 0 3",
    ]


def test_snapshot_smoke_and_witnesses():
    smoke(["snapshot", "cancel", "expiry", "breaks"])
    found = witnessed_changes("snapshot")
    assert found.get("add", 0) >= 7, found
    for key in ("Snapshots are", "The middle part of a snapshot", "The `STOCK` lines of a snapshot"):
        assert found.get(key, 0) >= 6, (key, found)
