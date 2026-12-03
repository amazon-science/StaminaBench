"""Reservations on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def reserve(hold, short, split):
    return {"reserve": {"hold": hold, "short": short, "split": split}}


def test_a_reservation_for_an_order_placed_later():
    # bbb is not placed yet: 4 bolts are held, 3 in L1 and 1 in L2 (FIRST). aaa is offered only L2's unheld unit.
    # At 1 bbb takes 3 from L1 (FIFO), all held for it; its reservation still holds L2's unit, so aaa gets nothing
    # until bbb ships at 2 and its reservation ends.
    spec = spec_of(pickers=1, features=reserve(3, "PART", "FIRST"))
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=bolt qty=2
        RESERVE at=0 item=bolt qty=4 for=bbb
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=1 name=bbb prio=1 lines=bolt:3
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 bolt 2", "0 RESERVED bbb bolt 4", "0 PLACED aaa 2",
        "0 ALLOC T1 aaa bolt 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 3", "1 ALLOC T2 bbb bolt 3 L1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP bbb 3 0",
        "3 ALLOC T3 aaa bolt 1 L2", "3 PICK P1 T3",
        "4 PICKED P1 T3", "4 SHIP aaa 2 0",
        "END 5", "ORDER aaa SHIPPED 2 2 4 3", "ORDER bbb SHIPPED 3 3 2 0", "ITEM bolt 0 0 0 0", "PICKER P1 3 3",
    ]


def test_failures_and_the_end_of_a_hold():
    # FAIL: 6 > 5 unheld units fails; 4 is held, 3 in L2 and 1 in L1 (LAST); a second one for zed and gear fails;
    # aaa has no nut line. aaa gets L1's unheld unit. The hold ends at 0 + 2: EXPIRED_RESERVE, then aaa takes 2.
    spec = spec_of(pickers=1, features=reserve(2, "FAIL", "LAST"))
    out = run(spec, """
        RECEIVE at=0 item=gear qty=2
        RECEIVE at=0 item=gear qty=3
        RESERVE at=0 item=gear qty=6 for=zed
        RESERVE at=0 item=gear qty=4 for=zed
        RESERVE at=0 item=gear qty=1 for=zed
        ORDER at=0 name=aaa prio=1 lines=gear:3
        RESERVE at=0 item=nut qty=1 for=aaa
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 gear 2", "0 RECEIVE L2 gear 3", "0 RESERVE_FAILED zed gear", "0 RESERVED zed gear 4",
        "0 RESERVE_FAILED zed gear", "0 PLACED aaa 3", "0 RESERVE_FAILED aaa nut", "0 ALLOC T1 aaa gear 1 L1",
        "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "2 EXPIRED_RESERVE zed gear 4", "2 ALLOC T2 aaa gear 1 L1", "2 ALLOC T3 aaa gear 1 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3",
        "END 4", "ORDER aaa OPEN 0 3 - 2", "ITEM gear 3 1 0 0", "PICKER P1 2 3",
    ]


def test_an_expired_lot_loses_its_held_units():
    # 3 pins are held for bbb: 2 in L1, 1 in L2. L1 expires at 2 and its 2 free units are scrapped, held ones too.
    # At 3 ccc gets L2's only unheld unit (PART); L1 is expired and gives nothing.
    spec = spec_of(pickers=1, features={"expiry": {"waiting": "DROP"}, **reserve(8, "PART", "FIRST")})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2 exp=2
        RECEIVE at=0 item=pin qty=2
        RESERVE at=0 item=pin qty=3 for=bbb
        RESERVE at=3 item=pin qty=2 for=ccc
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 pin 2", "0 RESERVED bbb pin 3", "2 EXPIRE L1 2", "3 RESERVED ccc pin 1",
        "END 4", "ITEM pin 2 0 0 2 2", "PICKER P1 0 0",
    ]


def test_reserve_smoke_and_witnesses():
    smoke(["reserve", "cancel", "expiry", "breaks", "noskip", "lineorder"], n_specs=12, n_workloads=10)
    found = witnessed_changes("reserve")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
