"""Line ranking on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_scarce_with_a_shared_cap_decides_which_line_gets_units():
    # SCARCE: nut can take 2, bolt 5, so nut goes first and uses the whole cap of 2 (LINE); bolt's target is 0.
    spec = spec_of(pickers=1, fill="LINE", features={"caps": {"cap": 2, "per": "ORDER", "scope": "STEP"},
                                                     "lineorder": {"rule": "SCARCE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:2
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 2", "0 PLACED aaa 4", "0 ALLOC T1 aaa nut 2 L2", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 4 - 1 1", "ITEM bolt 5 0 2", "ITEM nut 2 2 0", "PICKER P1 0 1",
    ]


def test_largest_breaks_ties_by_line_order():
    # LARGEST: bolt (3) and nut (3) tie and keep line order, then pin (1). ORDER fill: all can be taken.
    spec = spec_of(pickers=1, fill="ORDER", features={"lineorder": {"rule": "LARGEST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=5
        RECEIVE at=0 item=pin qty=5
        ORDER at=0 name=aaa prio=1 lines=pin:1,bolt:3,nut:3
        END at=1
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 5", "0 RECEIVE L3 pin 5", "0 PLACED aaa 7",
        "0 ALLOC T1 aaa bolt 3 L1", "0 ALLOC T2 aaa nut 3 L2", "0 ALLOC T3 aaa pin 1 L3", "0 PICK P1 T1",
        "END 1", "ORDER aaa OPEN 0 7 - 0", "ITEM bolt 5 3 0", "ITEM nut 5 3 0", "ITEM pin 5 1 0", "PICKER P1 0 1",
    ]


def test_reverse_takes_the_last_line_first():
    # REVERSE: pin (no stock), nut, then bolt at 0; at 1 only the pin line needs units.
    spec = spec_of(pickers=2, ship="PARTIAL", features={"lineorder": {"rule": "REVERSE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:1,pin:1
        RECEIVE at=1 item=pin qty=1
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 5", "0 PLACED aaa 4",
        "0 ALLOC T1 aaa nut 1 L2", "0 ALLOC T2 aaa bolt 2 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 RECEIVE L3 pin 1", "1 ALLOC T3 aaa pin 1 L3", "1 PICK P1 T3",
        "1 SHIP aaa 3 1",
        "2 PICKED P1 T3", "2 SHIP aaa 1 0",
        "END 3", "ORDER aaa SHIPPED 4 4 2 1", "ITEM bolt 3 0 0", "ITEM nut 4 0 0", "ITEM pin 0 0 0",
        "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_lineorder_smoke_and_witnesses():
    smoke(["lineorder", "cancel", "expiry", "breaks", "caps", "noskip", "reserve"], n_specs=12, n_workloads=10)
    found = witnessed_changes("lineorder")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
