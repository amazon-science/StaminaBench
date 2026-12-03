"""Aging on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_wait_clock_promotes_and_priority_sees_it():
    # every 3, WAIT, reset PROMOTE. PRIORITY at 0 puts bbb (prio 2) before aaa (prio 3): bbb takes L1's only unit.
    # aaa needs units at every tally: its count is 1, 2, 3 at tallies 0, 1, 2, so PROMOTE aaa 2 at 2, then 1, 2 at
    # tallies 3, 4. bbb's need is 0 at tally 0 (allocated), so its count does not grow, and it ships at 1.
    # At 4, aaa (now prio 2, number 1) comes before ccc (prio 2, number 3) and takes L2's unit. At tally 5 aaa's
    # count reaches 3 (PROMOTE aaa 1), then ccc's count, 1 at 4 and 2 at 5, reaches 3 at 6 (PROMOTE ccc 1).
    # Orders of priority 1 do not age.
    spec = spec_of(pickers=1, policy="PRIORITY",
                   features={"aging": {"every": 3, "clock": "WAIT", "reset": "PROMOTE"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=1
        ORDER at=0 name=aaa prio=3 lines=gear:2
        ORDER at=0 name=bbb prio=2 lines=gear:1
        RECEIVE at=4 item=gear qty=1
        ORDER at=4 name=ccc prio=2 lines=gear:1
        END at=9
    """)
    assert out == [
        "0 RECEIVE L1 gear 1", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 bbb gear 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP bbb 1 0",
        "2 PROMOTE aaa 2",
        "4 RECEIVE L2 gear 1", "4 PLACED ccc 1", "4 ALLOC T2 aaa gear 1 L2", "4 PICK P1 T2",
        "5 PICKED P1 T2", "5 PROMOTE aaa 1",
        "6 PROMOTE ccc 1",
        "END 9", "ORDER aaa OPEN 0 2 - 9 1", "ORDER bbb SHIPPED 1 1 1 0 2", "ORDER ccc OPEN 0 1 - 5 1",
        "ITEM gear 0 0 2", "PICKER P1 2 2",
    ]


def test_age_clock_with_reset_on_alloc():
    # every 3, AGE, reset ALLOC, pick ticks 3. aaa takes a unit at 0 (count 0, then 1 at tally 0), 2 at tally 1; it
    # takes a unit at 2 (count 0, then 1 at tally 2), 2 at 3, 3 at 4: PROMOTE aaa 2. It takes its last unit at 5
    # (count 0, then 1), and with AGE its count grows at tallies 6 and 7 although its need is 0: PROMOTE aaa 1 at 7.
    spec = spec_of(pickers=1, pick_ticks=3, features={"aging": {"every": 3, "clock": "AGE", "reset": "ALLOC"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=1
        ORDER at=0 name=aaa prio=3 lines=pin:3
        RECEIVE at=2 item=pin qty=1
        RECEIVE at=5 item=pin qty=1
        END at=9
    """)
    assert out == [
        "0 RECEIVE L1 pin 1", "0 PLACED aaa 3", "0 ALLOC T1 aaa pin 1 L1", "0 PICK P1 T1",
        "2 RECEIVE L2 pin 1", "2 ALLOC T2 aaa pin 1 L2",
        "3 PICKED P1 T1", "3 PICK P1 T2",
        "4 PROMOTE aaa 2",
        "5 RECEIVE L3 pin 1", "5 ALLOC T3 aaa pin 1 L3",
        "6 PICKED P1 T2", "6 PICK P1 T3",
        "7 PROMOTE aaa 1",
        "END 9", "ORDER aaa OPEN 0 3 - 5 1", "ITEM pin 1 1 0", "PICKER P1 2 9",
    ]


def test_aging_smoke_and_witnesses():
    smoke(["aging", "waves", "cancel"])
    found = witnessed_changes("aging")
    assert found.get("add", 0) >= 9, found
    assert found.get("The aging count of an order", 0) >= 7, found
