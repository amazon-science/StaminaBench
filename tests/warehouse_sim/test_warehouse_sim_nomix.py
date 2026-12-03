"""Single lot (nomix) on hand-derived workloads: the choice of the lot under every fill rule, and safety stock."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO_LOTS = """
    RECEIVE at=0 item=bolt qty=2
    RECEIVE at=0 item=bolt qty=5
    ORDER at=0 name=aaa prio=1 lines=bolt:4
    END at=3
"""


def test_nomix_one_takes_from_the_first_lot():
    # ONE: L1 is the first lot that offers any unit: aaa takes its 2 units, and the other 2 at 1 from L2.
    spec = spec_of(pickers=1, features={"nomix": {"mode": "ONE", "short": "MOST"}})
    assert run(spec, TWO_LOTS) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 4", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 aaa bolt 2 L2", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP aaa 4 0",
        "END 3", "ORDER aaa SHIPPED 4 4 2 1", "ITEM bolt 3 0 0", "PICKER P1 2 2",
    ]


def test_nomix_whole_takes_from_the_first_lot_with_the_whole_need():
    # WHOLE: L2 is the first lot that offers the whole need of 4.
    spec = spec_of(pickers=1, features={"nomix": {"mode": "WHOLE", "short": "MOST"}})
    assert run(spec, TWO_LOTS) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 4", "0 ALLOC T1 aaa bolt 4 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 4 0",
        "END 3", "ORDER aaa SHIPPED 4 4 1 0", "ITEM bolt 3 0 0", "PICKER P1 1 1",
    ]


SHORT = """
    RECEIVE at=0 item=bolt qty=2
    RECEIVE at=0 item=bolt qty=3
    ORDER at=0 name=aaa prio=1 lines=bolt:4
    END at=2
"""


def test_nomix_whole_short_most_and_first():
    # No lot offers 4. MOST: L2 offers the most (3); at 1 the need of 1 is offered whole by L1. FIRST: L1 (2), and
    # at 1 the need of 2 is offered whole by L2.
    spec = spec_of(pickers=1, features={"nomix": {"mode": "WHOLE", "short": "MOST"}})
    assert run(spec, SHORT) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 3", "0 PLACED aaa 4", "0 ALLOC T1 aaa bolt 3 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 aaa bolt 1 L1", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 4 - 1", "ITEM bolt 2 1 0", "PICKER P1 1 2",
    ]
    spec = spec_of(pickers=1, features={"nomix": {"mode": "WHOLE", "short": "FIRST"}})
    assert run(spec, SHORT) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 3", "0 PLACED aaa 4", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 aaa bolt 2 L2", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 4 - 1", "ITEM bolt 3 2 0", "PICKER P1 1 2",
    ]


def test_nomix_one_under_line():
    # LINE with ONE: aaa's chosen lot is L1, which offers 2 of its need of 4, so it takes nothing although L2 alone
    # has 5; bbb's need of 2 is offered whole by L1. At 1 L1 has no free unit and L2 is chosen.
    spec = spec_of(pickers=1, fill="LINE", features={"nomix": {"mode": "ONE", "short": "MOST"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:4
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        END at=3
    """) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 4", "0 PLACED bbb 2", "0 ALLOC T1 bbb bolt 2 L1",
        "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 ALLOC T2 aaa bolt 4 L2", "1 PICK P1 T2", "1 SHIP bbb 2 0",
        "2 PICKED P1 T2", "2 SHIP aaa 4 0",
        "END 3", "ORDER aaa SHIPPED 4 4 2 1", "ORDER bbb SHIPPED 2 2 1 0", "ITEM bolt 1 0 0", "PICKER P1 2 2",
    ]


def test_nomix_whole_under_order():
    # ORDER with WHOLE: aaa's bolt line finds no lot with 4, so the whole order takes nothing; bbb's lines are
    # offered whole by L3 and L1. At 1 L2 still has only 3 bolts.
    spec = spec_of(pickers=1, fill="ORDER", features={"nomix": {"mode": "WHOLE", "short": "MOST"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=nut qty=4
        ORDER at=0 name=aaa prio=1 lines=nut:2,bolt:4
        ORDER at=0 name=bbb prio=1 lines=nut:2,bolt:3
        END at=2
    """) == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 bolt 3", "0 RECEIVE L3 nut 4", "0 PLACED aaa 6", "0 PLACED bbb 5",
        "0 ALLOC T1 bbb nut 2 L3", "0 ALLOC T2 bbb bolt 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "END 2", "ORDER aaa OPEN 0 6 - 2", "ORDER bbb OPEN 0 5 - 0", "ITEM bolt 6 3 4", "ITEM nut 2 0 2",
        "PICKER P1 1 2",
    ]


def test_nomix_with_safety_splits_the_reserve_over_all_lots():
    # keep 2, LAST: L2 holds 1 and L1 holds 1, so L1 offers 2, and ONE chooses L1. At 1 each lot has 1 free unit,
    # all held by the reserve.
    spec = spec_of(pickers=1, features={"safety": {"keep": 2, "protect": "P3", "split": "LAST"},
                                        "nomix": {"mode": "ONE", "short": "MOST"}})
    assert run(spec, """
        RECEIVE at=0 item=pin qty=3
        RECEIVE at=0 item=pin qty=1
        ORDER at=0 name=aaa prio=3 lines=pin:3
        END at=2
    """) == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 1", "0 PLACED aaa 3", "0 ALLOC T1 aaa pin 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "END 2", "ORDER aaa OPEN 0 3 - 2", "ITEM pin 2 0 1", "PICKER P1 1 1",
    ]


def test_nomix_smoke_and_witnesses():
    smoke(["nomix", "safety", "cancel", "expiry"])
    found = witnessed_changes("nomix")
    assert found.get("add", 0) >= 7 and found.get("A line", 0) >= 7, found
