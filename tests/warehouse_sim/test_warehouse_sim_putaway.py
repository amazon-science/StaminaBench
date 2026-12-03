"""Putaway on hand-derived workloads: putaway tasks before or after pick tasks, the completion step, breaks and
expiry."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=4
    ORDER at=0 name=aaa prio=1 lines=bolt:2
    RECEIVE at=1 item=bolt qty=3
    ORDER at=1 name=bbb prio=1 lines=bolt:3
    END at=8
"""


def test_putaway_first_comes_before_pick_tasks():
    # FIRST, 2 ticks: P1 puts L1 away at 0 and stores it at 2; aaa takes 2 of L1 and bbb the other 2. P1 then takes
    # the putaway of L2 although T1 and T2 wait; L2 is stored at 4 and bbb takes its last unit from it.
    spec = spec_of(pickers=1, features={"putaway": {"order": "FIRST", "ticks": 2}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 bolt 4", "0 PLACED aaa 2", "0 PUTAWAY P1 L1",
        "1 RECEIVE L2 bolt 3", "1 PLACED bbb 3",
        "2 STORED P1 L1", "2 ALLOC T1 aaa bolt 2 L1", "2 ALLOC T2 bbb bolt 2 L1", "2 PUTAWAY P1 L2",
        "4 STORED P1 L2", "4 ALLOC T3 bbb bolt 1 L2", "4 PICK P1 T1",
        "5 PICKED P1 T1", "5 PICK P1 T2", "5 SHIP aaa 2 0",
        "6 PICKED P1 T2", "6 PICK P1 T3",
        "7 PICKED P1 T3", "7 SHIP bbb 3 0",
        "END 8", "ORDER aaa SHIPPED 2 2 5 2", "ORDER bbb SHIPPED 3 3 7 3", "ITEM bolt 2 0 0", "PICKER P1 3 3 2",
    ]


def test_putaway_last_waits_for_the_pick_tasks():
    # LAST, 1 tick: L1 is stored at 1. At 1 and 2 P1 picks T1 and T2 instead of putting L2 away; at 3 it finds no
    # pick task and puts L2 away, which is stored at 4.
    spec = spec_of(pickers=1, features={"putaway": {"order": "LAST", "ticks": 1}})
    assert run(spec, WORKLOAD.replace("END at=8", "END at=7")) == [
        "0 RECEIVE L1 bolt 4", "0 PLACED aaa 2", "0 PUTAWAY P1 L1",
        "1 STORED P1 L1", "1 RECEIVE L2 bolt 3", "1 PLACED bbb 3", "1 ALLOC T1 aaa bolt 2 L1",
        "1 ALLOC T2 bbb bolt 2 L1", "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 2 0",
        "3 PICKED P1 T2", "3 PUTAWAY P1 L2",
        "4 STORED P1 L2", "4 ALLOC T3 bbb bolt 1 L2", "4 PICK P1 T3",
        "5 PICKED P1 T3", "5 SHIP bbb 3 0",
        "END 7", "ORDER aaa SHIPPED 2 2 2 1", "ORDER bbb SHIPPED 3 3 5 3", "ITEM bolt 2 0 0", "PICKER P1 3 3 2",
    ]


def test_putaway_stops_for_a_break():
    # The BREAK at 1 stops the putaway of L1 (no event); P1 is IDLE, so its break begins at once whatever the mode,
    # and it comes back at 3, puts L1 away again for the full 2 ticks and stores it at 5.
    spec = spec_of(pickers=1, features={"putaway": {"order": "FIRST", "ticks": 2}, "breaks": {"mode": "AFTER"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=3
        ORDER at=0 name=aaa prio=1 lines=gear:1
        BREAK at=1 picker=P1 ticks=2
        END at=7
    """) == [
        "0 RECEIVE L1 gear 3", "0 PLACED aaa 1", "0 PUTAWAY P1 L1",
        "1 BREAK P1 2",
        "3 BACK P1", "3 PUTAWAY P1 L1",
        "5 STORED P1 L1", "5 ALLOC T1 aaa gear 1 L1", "5 PICK P1 T1",
        "6 PICKED P1 T1", "6 SHIP aaa 1 0",
        "END 7", "ORDER aaa SHIPPED 1 1 6 5", "ITEM gear 2 0 0", "PICKER P1 1 1 1 2",
    ]


def test_putaway_order_of_the_completion_step_and_expiry():
    # P1 and P2 put L1 and L2 away at 0. At 1, L1 expires (2 units scrapped) before the pickers store their lots.
    # aaa takes 3 of L2; P1 puts L3 away (FIRST) and P2 picks T1. At 2 the busy P2 finishes before P1 stores L3.
    spec = spec_of(features={"putaway": {"order": "FIRST", "ticks": 1}, "expiry": {"waiting": "DROP"}})
    assert run(spec, """
        RECEIVE at=0 item=nut qty=2 exp=1
        RECEIVE at=0 item=nut qty=5
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=1 lines=nut:3
        END at=4
    """) == [
        "0 RECEIVE L1 nut 2", "0 RECEIVE L2 nut 5", "0 RECEIVE L3 nut 1", "0 PLACED aaa 3", "0 PUTAWAY P1 L1",
        "0 PUTAWAY P2 L2",
        "1 EXPIRE L1 2", "1 STORED P1 L1", "1 STORED P2 L2", "1 ALLOC T1 aaa nut 3 L2", "1 PUTAWAY P1 L3",
        "1 PICK P2 T1",
        "2 PICKED P2 T1", "2 STORED P1 L3", "2 SHIP aaa 3 0",
        "END 4", "ORDER aaa SHIPPED 3 3 2 1", "ITEM nut 3 0 0 2", "PICKER P1 0 0 2", "PICKER P2 1 1 1",
    ]


def test_putaway_smoke_and_witnesses():
    smoke(["putaway", "cancel", "expiry", "breaks"])
    found = witnessed_changes("putaway")
    assert found.get("add", 0) >= 8 and found.get("Putaway tasks", 0) >= 6 and found.get("A putaway", 0) >= 6, found
