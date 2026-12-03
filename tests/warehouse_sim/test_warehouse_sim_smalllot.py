"""Smalllot: the lot policy SMALL, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def small_spec(count="FREE", ties="OLDEST", pickers=1, pick_ticks=1, **features):
    return spec_of(pickers=pickers, pick_ticks=pick_ticks, lots="SMALL",
                   features={**features, "smalllot": {"count": count, "ties": ties}})


def test_fewest_free_units_first_and_ranked_when_the_line_begins():
    # aaa (need 4) ranks L2 (2 free), L3 (3), L1 (5): it takes 2 from L2 and 2 from L3. bbb (need 3) ranks the lots
    # when it begins, after aaa's tasks: L2 has no free unit, L3 has 1 and L1 5, so it takes 1 from L3, then 2 from
    # L1. One picker picks T1 to T4 at ticks 0 to 3; aaa ships when T2 is picked (tick 2), bbb at tick 4.
    out = run(small_spec(), """
        RECEIVE at=0 item=pin qty=5
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=pin qty=3
        ORDER at=0 name=aaa prio=1 lines=pin:4
        ORDER at=0 name=bbb prio=2 lines=pin:3
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 pin 5", "0 RECEIVE L2 pin 2", "0 RECEIVE L3 pin 3", "0 PLACED aaa 4", "0 PLACED bbb 3",
        "0 ALLOC T1 aaa pin 2 L2", "0 ALLOC T2 aaa pin 2 L3", "0 ALLOC T3 bbb pin 1 L3", "0 ALLOC T4 bbb pin 2 L1",
        "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 4 0",
        "3 PICKED P1 T3", "3 PICK P1 T4",
        "4 PICKED P1 T4", "4 SHIP bbb 3 0",
        "END 6", "ORDER aaa SHIPPED 4 4 2 0", "ORDER bbb SHIPPED 3 3 4 0", "ITEM pin 3 0 0", "PICKER P1 4 4",
    ]


TIES_WORKLOAD = """
    RECEIVE at=0 item=pin qty=6
    ORDER at=0 name=aaa prio=1 lines=pin:5
    RECEIVE at=1 item=pin qty=3
    RECEIVE at=1 item=pin qty=1
    ORDER at=1 name=bbb prio=1 lines=pin:2
    END at=10
"""


def ties_expected(first, second):
    # aaa takes 5 of L1 at tick 0 and P1 picks T1 for 3 ticks (ticks 0 to 2, PICKED at 3). At tick 1, bbb (need 2)
    # takes 1 unit from each of the first two lots in the order of the policy (`first`, then `second`); T2 is picked
    # from tick 3 to 5 and T3 from 6 to 8. The units on hand left are 3 in every case: 10 received, 7 picked.
    return [
        "0 RECEIVE L1 pin 6", "0 PLACED aaa 5", "0 ALLOC T1 aaa pin 5 L1", "0 PICK P1 T1",
        "1 RECEIVE L2 pin 3", "1 RECEIVE L3 pin 1", "1 PLACED bbb 2", f"1 ALLOC T2 bbb pin 1 {first}",
        f"1 ALLOC T3 bbb pin 1 {second}",
        "3 PICKED P1 T1", "3 PICK P1 T2", "3 SHIP aaa 5 0",
        "6 PICKED P1 T2", "6 PICK P1 T3",
        "9 PICKED P1 T3", "9 SHIP bbb 2 0",
        "END 10", "ORDER aaa SHIPPED 5 5 3 0", "ORDER bbb SHIPPED 2 2 9 0", "ITEM pin 3 0 0", "PICKER P1 3 9",
    ]


def test_ties_by_number_and_units_on_hand():
    # At tick 1: L1 has 6 on hand, 5 reserved, so 1 free; L2 3 free; L3 1 free. FREE: L1 and L3 have 1 free unit
    # each: OLDEST takes L1 then L3, NEWEST L3 then L1. ONHAND: L3 (1 on hand), L2 (3), L1 (6): bbb takes 1 from L3
    # and 1 from L2.
    assert run(small_spec(pick_ticks=3), TIES_WORKLOAD) == ties_expected("L1", "L3")
    assert run(small_spec(ties="NEWEST", pick_ticks=3), TIES_WORKLOAD) == ties_expected("L3", "L1")
    assert run(small_spec(count="ONHAND", pick_ticks=3), TIES_WORKLOAD) == ties_expected("L3", "L2")


def test_lots_of_a_substitute_ranked_together_under_mixed():
    # MIXED: the lots of pin and of its substitute nut are ranked together by free units: L2 (nut, 2) before L1
    # (pin, 4). aaa takes 2 from L2 and 1 from L1. The ITEM line of nut counts the 2 units picked for pin.
    spec = small_spec(subs={"order": "MIXED", "way": "ONE"})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=4
        RECEIVE at=0 item=nut qty=2
        SUB at=0 item=pin with=nut
        ORDER at=0 name=aaa prio=1 lines=pin:3
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 pin 4", "0 RECEIVE L2 nut 2", "0 SUB pin nut", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa nut 2 L2", "0 ALLOC T2 aaa pin 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP aaa 3 0",
        "END 4", "ORDER aaa SHIPPED 3 3 2 0", "ITEM nut 0 0 0 2", "ITEM pin 3 0 0 0", "PICKER P1 2 2",
    ]


def test_safety_reserve_held_by_the_smallest_lot():
    # aaa (priority 3) is protected. The reserve of 1 unit is held by the first lot in the order of the lot policy:
    # L2 (1 free) holds it and offers 0, L1 (3 free) offers 3, so aaa takes its 3 units from L1 alone. Under FIFO, L1
    # would hold the reserve and aaa would take 2 from L1 and 1 from L2.
    spec = small_spec(safety={"keep": 1, "protect": "P3", "split": "FIRST"})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=3
        RECEIVE at=0 item=pin qty=1
        ORDER at=0 name=aaa prio=3 lines=pin:3
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 1", "0 PLACED aaa 3", "0 ALLOC T1 aaa pin 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 3 0",
        "END 3", "ORDER aaa SHIPPED 3 3 1 0", "ITEM pin 1 0 0", "PICKER P1 1 1",
    ]


def test_smalllot_smoke_and_witnesses():
    smoke(["smalllot", "subs", "safety", "reserve", "nomix", "fefo", "splitpick"], n_specs=8, n_workloads=10)
    found = witnessed_changes("smalllot")
    assert found.get("add", 0) >= 8, found
    assert found.get("The lot policy `SMALL`", 0) >= 7, found
    assert found.get("Under the lot policy `SMALL`, lots with equally many units are", 0) >= 6, found
