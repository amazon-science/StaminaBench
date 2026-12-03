"""Amend: AMEND commands on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

CUT_WORKLOAD = """
    RECEIVE at=0 item=bolt qty=2
    RECEIVE at=0 item=bolt qty=2
    RECEIVE at=0 item=bolt qty=3
    ORDER at=0 name=aaa prio=1 lines=bolt:6
    AMEND at=1 name=aaa item=bolt qty=2
    AMEND at=1 name=aaa item=nut qty=2
    AMEND at=1 name=zzz item=bolt qty=1
    END at=5
"""


def test_cut_drops_waiting_tasks_largest_first():
    # aaa takes 2 + 2 + 2 units (T1, T2, T3); P1 picks T1 for 2 ticks. At 1, qty 2: never cut are the 2 units of
    # T1, being picked, so 2 is allowed; the cut is 4 and the need is 0, so T3 is dropped (need 2), then T2 (need
    # 4), which covers the cut. The line orders 2 units, all allocated (T1). nut has no line: FAIL. zzz: no order.
    # At 2 P1 finishes T1, and under COMPLETE aaa ships its 2 units. L2 and L3 keep their 5 units.
    spec = spec_of(pickers=1, pick_ticks=2, features={"amend": {"new": "FAIL", "cut": "DROP"}})
    assert run(spec, CUT_WORKLOAD) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 2", "0 RECEIVE L3 bolt 3", "0 PLACED aaa 6",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa bolt 2 L2", "0 ALLOC T3 aaa bolt 2 L3", "0 PICK P1 T1",
        "1 AMENDED aaa bolt 2", "1 AMEND_FAILED aaa", "1 AMEND_FAILED zzz",
        "2 PICKED P1 T1", "2 SHIP aaa 2 0",
        "END 5", "ORDER aaa SHIPPED 2 2 2 0", "ITEM bolt 5 0 0", "PICKER P1 1 2", "AMENDS 1 2 2",
    ]


def test_cut_refused_when_the_need_is_too_small():
    # Same workload with REFUSE: the cut of 4 is larger than the need of 0, so the amend fails and the three tasks
    # are picked one after another, T3 being picked at the end (2 reserved units of L3).
    spec = spec_of(pickers=1, pick_ticks=2, features={"amend": {"new": "FAIL", "cut": "REFUSE"}})
    assert run(spec, CUT_WORKLOAD) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 2", "0 RECEIVE L3 bolt 3", "0 PLACED aaa 6",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa bolt 2 L2", "0 ALLOC T3 aaa bolt 2 L3", "0 PICK P1 T1",
        "1 AMEND_FAILED aaa", "1 AMEND_FAILED aaa", "1 AMEND_FAILED zzz",
        "2 PICKED P1 T1", "2 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T3",
        "END 5", "ORDER aaa OPEN 0 6 - 0", "ITEM bolt 3 2 0", "PICKER P1 2 5", "AMENDS 0 3 0",
    ]


def test_add_a_line_and_ship_after_a_cut():
    # aaa picks its 2 bolts and 1 nut by tick 2; its nut line needs 2 more. At 2, bolt 1 is below its 2 picked
    # units: fails. At 3, nut 1: the 1 picked unit stays, the cut of 2 takes the 2 needed units, so aaa is complete
    # and ships 3 units in the shipping step of tick 3. bbb is not placed yet at 3 (fails); at 4 it gets a new last
    # line pin:2, so pin is reported. At 5 aaa is SHIPPED: fails. bbb never gets stock and waits from 4 to 9.
    spec = spec_of(pickers=1, features={"amend": {"new": "ADD", "cut": "REFUSE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:3
        AMEND at=2 name=aaa item=bolt qty=1
        AMEND at=3 name=aaa item=nut qty=1
        AMEND at=3 name=bbb item=gear qty=2
        ORDER at=4 name=bbb prio=1 lines=bolt:1
        AMEND at=4 name=bbb item=pin qty=2
        AMEND at=5 name=aaa item=pin qty=1
        END at=10
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 nut 1", "0 PLACED aaa 5", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 AMEND_FAILED aaa",
        "3 AMENDED aaa nut 1", "3 AMEND_FAILED bbb", "3 SHIP aaa 3 0",
        "4 PLACED bbb 1", "4 AMENDED bbb pin 2",
        "5 AMEND_FAILED aaa",
        "END 10", "ORDER aaa SHIPPED 3 3 3 3", "ORDER bbb OPEN 0 3 - 6",
        "ITEM bolt 0 0 1", "ITEM nut 0 0 0", "ITEM pin 0 0 2", "PICKER P1 2 2", "AMENDS 2 3 0",
    ]


def test_amend_to_the_shipped_units_ships_the_order():
    # PARTIAL: aaa ships 2 of 5 at 1 and needs 3 more. At 3, qty 2: never cut are its 2 shipped units; the cut of 3
    # takes its 3 needed units, every unit is shipped, so aaa is SHIPPED at 3 without a SHIP event. Wait: 0 to 2.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"amend": {"new": "FAIL", "cut": "DROP"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:5
        AMEND at=3 name=aaa item=bolt qty=2
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 5", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 3",
        "3 AMENDED aaa bolt 2",
        "END 6", "ORDER aaa SHIPPED 2 2 3 3", "ITEM bolt 0 0 0", "PICKER P1 1 1", "AMENDS 1 0 0",
    ]


def test_amend_smoke_and_witnesses():
    smoke(["amend", "cancel", "holds", "expiry", "breaks"])
    found = witnessed_changes("amend")
    assert found.get("add", 0) >= 7, found
    assert found.get("An AMEND command of an item that the order has no line of", 0) >= 6, found
    assert found.get("An AMEND command that cuts more units than its line needs", 0) >= 6, found
