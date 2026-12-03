"""The three model features (cancel, expiry, breaks) on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_cancel_stops_the_picking_task():
    # T1 is being picked when aaa is cancelled at tick 1: with STOP it is dropped and its 3 units are free again.
    spec = spec_of(pickers=1, pick_ticks=2, features={"cancel": {"picking": "STOP", "restock": "NEW"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        CANCEL at=1 name=aaa
        CANCEL at=1 name=zzz
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 3 L1", "0 PICK P1 T1",
        "1 CANCELLED aaa", "1 CANCEL_FAILED zzz",
        "END 4", "ORDER aaa CANCELLED 0 3 1 0", "ITEM bolt 4 0 0", "PICKER P1 0 1", "CANCELLED 1 0",
    ]


def test_cancel_restocks_picked_units_as_a_new_lot():
    # aaa's 2 bolts are picked at 1; it waits for its nut. At 2 it is cancelled and the 2 picked bolts become L2.
    # bbb then takes 2 from L1 and 1 from L2 (FIFO).
    spec = spec_of(pickers=1, features={"cancel": {"picking": "FINISH", "restock": "NEW"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=4
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:1
        CANCEL at=2 name=aaa
        ORDER at=2 name=bbb prio=1 lines=bolt:3
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 4", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "2 CANCELLED aaa", "2 RESTOCK L2 bolt 2", "2 PLACED bbb 3", "2 ALLOC T2 bbb bolt 2 L1",
        "2 ALLOC T3 bbb bolt 1 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 SHIP bbb 3 0",
        "END 5", "ORDER aaa CANCELLED 0 3 2 2", "ORDER bbb SHIPPED 3 3 4 0",
        "ITEM bolt 1 0 0", "ITEM nut 0 0 0", "PICKER P1 3 3", "CANCELLED 1 2",
    ]


def test_expiry_drops_waiting_tasks_and_scraps_free_units():
    # L1 expires at 1, after P1 finished T1: T2 (bbb, waiting) is dropped and L1's free unit, now 1, is scrapped.
    # bbb and ccc wait until L2 arrives at 3.
    spec = spec_of(pickers=1, features={"expiry": {"waiting": "DROP"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=3 exp=1
        ORDER at=0 name=aaa prio=1 lines=pin:2
        ORDER at=0 name=bbb prio=1 lines=pin:1
        ORDER at=1 name=ccc prio=1 lines=pin:2
        RECEIVE at=3 item=pin qty=4
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 pin 3", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa pin 2 L1",
        "0 ALLOC T2 bbb pin 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 EXPIRE L1 1", "1 PLACED ccc 2", "1 SHIP aaa 2 0",
        "3 RECEIVE L2 pin 4", "3 ALLOC T3 bbb pin 1 L2", "3 ALLOC T4 ccc pin 2 L2", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 PICK P1 T4", "4 SHIP bbb 1 0",
        "5 PICKED P1 T4", "5 SHIP ccc 2 0",
        "END 6", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 1 1 4 2", "ORDER ccc SHIPPED 2 2 5 2",
        "ITEM pin 1 0 0 1", "PICKER P1 3 3",
    ]


def test_break_after_the_task():
    # P1 is busy at 1, so its break is pending; it begins right after PICKED at 2 and ends at 4. P3 does not exist.
    spec = spec_of(pick_ticks=2, features={"breaks": {"mode": "AFTER"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:1
        ORDER at=0 name=bbb prio=1 lines=gear:1
        BREAK at=1 picker=P1 ticks=2
        BREAK at=1 picker=P3 ticks=2
        ORDER at=1 name=ccc prio=1 lines=gear:1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 gear 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 ALLOC T1 aaa gear 1 L1",
        "0 ALLOC T2 bbb gear 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 BREAK_FAILED P3", "1 PLACED ccc 1", "1 ALLOC T3 ccc gear 1 L1",
        "2 PICKED P1 T1", "2 BREAK P1 2", "2 PICKED P2 T2", "2 PICK P2 T3", "2 SHIP aaa 1 0", "2 SHIP bbb 1 0",
        "4 PICKED P2 T3", "4 BACK P1", "4 SHIP ccc 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 1 1 2 0", "ORDER ccc SHIPPED 1 1 4 0",
        "ITEM gear 2 0 0", "PICKER P1 1 2 2", "PICKER P2 2 4 0",
    ]


def test_break_now_puts_the_task_back():
    # With NOW, T1 goes back to the task queue at 1; P1 comes back at 2 and picks it again for 3 ticks.
    spec = spec_of(pickers=1, pick_ticks=3, features={"breaks": {"mode": "NOW"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:2
        BREAK at=1 picker=P1 ticks=1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 gear 5", "0 PLACED aaa 2", "0 ALLOC T1 aaa gear 2 L1", "0 PICK P1 T1",
        "1 BREAK P1 1",
        "2 BACK P1", "2 PICK P1 T1",
        "5 PICKED P1 T1", "5 SHIP aaa 2 0",
        "END 6", "ORDER aaa SHIPPED 2 2 5 0", "ITEM gear 3 0 0", "PICKER P1 1 4 1",
    ]


def test_models_smoke_and_witnesses():
    smoke(["cancel", "expiry", "breaks"])
    for name in ("cancel", "expiry", "breaks"):
        found = witnessed_changes(name)
        assert found.get("add", 0) >= 7, (name, found)
