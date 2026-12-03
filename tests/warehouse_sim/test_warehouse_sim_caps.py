"""Caps on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def caps(cap, per, scope):
    return {"caps": {"cap": cap, "per": per, "scope": scope}}


def test_shared_cap_per_step_partial():
    # Cap 3 shared by the lines, per step. At 0 the bolt line's target is 2 (its need), leaving 1, so the nut line's
    # target is 1 < 3 (capped 1). At 1 the nut line has its full cap again: target 2. COMPLETE ships at 3.
    spec = spec_of(pickers=1, features=caps(3, "ORDER", "STEP"))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=10
        RECEIVE at=0 item=nut qty=10
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:3
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 10", "0 RECEIVE L2 nut 10", "0 PLACED aaa 5",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T3 aaa nut 2 L2", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 SHIP aaa 5 0",
        "END 5", "ORDER aaa SHIPPED 5 5 3 1 1", "ITEM bolt 8 0 0", "ITEM nut 7 0 0", "PICKER P1 3 3",
    ]


def test_shared_cap_on_allocated_units_line_fill():
    # Cap 3 on allocated units, LINE. At 0: bolt target 3 but only 2 can be taken, so nothing; gear target 2 is
    # taken (T1). At 1: 3 - 2 allocated leaves 1, bolt target 1 (T2). At 2 and 3 T1 is picked, 1 allocated: bolt
    # target 2 > the 1 unit left in L1, nothing. At 4 nothing is allocated: target 3 = need (not capped), still 1
    # unit. At 5 L3 arrives: target 3 taken from L1 (1) and L3 (2). Capped at 0, 1, 2, 3.
    spec = spec_of(pickers=1, pick_ticks=2, fill="LINE", features=caps(3, "ORDER", "HELD"))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=gear qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:4,gear:2
        RECEIVE at=5 item=bolt qty=5
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 gear 9", "0 PLACED aaa 6", "0 ALLOC T1 aaa gear 2 L2", "0 PICK P1 T1",
        "1 ALLOC T2 aaa bolt 1 L1",
        "2 PICKED P1 T1", "2 PICK P1 T2",
        "4 PICKED P1 T2",
        "5 RECEIVE L3 bolt 5", "5 ALLOC T3 aaa bolt 1 L1", "5 ALLOC T4 aaa bolt 2 L3", "5 PICK P1 T3",
        "7 PICKED P1 T3", "7 PICK P1 T4",
        "END 8", "ORDER aaa OPEN 0 6 - 5 4", "ITEM bolt 5 2 0", "ITEM gear 7 0 0", "PICKER P1 3 7",
    ]


def test_cap_per_line_order_fill():
    # Cap 2 per line and step, ORDER: aaa's targets are bolt 2 (capped) and nut 2, both can be taken, so aaa takes
    # them; bbb then takes its 2 bolts. At 1 aaa's last bolt (target 1). Shared, the nut target would have been 0.
    spec = spec_of(pickers=1, fill="ORDER", features=caps(2, "LINE", "STEP"))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:3,nut:2
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 2", "0 PLACED aaa 5", "0 PLACED bbb 2",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa nut 2 L2", "0 ALLOC T3 bbb bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T4 aaa bolt 1 L1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 PICK P1 T4", "3 SHIP bbb 2 0",
        "4 PICKED P1 T4", "4 SHIP aaa 5 0",
        "END 5", "ORDER aaa SHIPPED 5 5 4 1 1", "ORDER bbb SHIPPED 2 2 3 0 0", "ITEM bolt 0 0 0", "ITEM nut 0 0 0",
        "PICKER P1 4 4",
    ]


def test_shared_cap_order_fill_targets_in_turn():
    # Cap 3 shared, ORDER: targets bolt 2, nut 1 (3 - 2), pin 0. All can be taken; pin takes nothing and does not
    # stop the others.
    spec = spec_of(pickers=1, fill="ORDER", features=caps(3, "ORDER", "STEP"))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:2,pin:1
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 1", "0 PLACED aaa 5",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa nut 1 L2", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 5 - 1 1", "ITEM bolt 5 2 0", "ITEM nut 1 1 1", "ITEM pin 0 0 1", "PICKER P1 0 1",
    ]


def test_caps_smoke_and_witnesses():
    smoke(["caps", "cancel", "expiry", "breaks", "lineorder", "noskip"], n_specs=12, n_workloads=10)
    found = witnessed_changes("caps")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
