"""Minimum shipments on hand-derived workloads: the minimum with the two rules for the rest, and under COMPLETE."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=1
    RECEIVE at=0 item=nut qty=1
    RECEIVE at=0 item=pin qty=2
    ORDER at=0 name=aaa prio=1 lines=bolt:1,nut:1,pin:2
    RECEIVE at=3 item=gear qty=2
    ORDER at=3 name=bbb prio=1 lines=gear:2,pin:1
    RECEIVE at=6 item=pin qty=1
    END at=9
"""
HEAD = [
    "0 RECEIVE L1 bolt 1", "0 RECEIVE L2 nut 1", "0 RECEIVE L3 pin 2", "0 PLACED aaa 4", "0 ALLOC T1 aaa bolt 1 L1",
    "0 ALLOC T2 aaa nut 1 L2", "0 ALLOC T3 aaa pin 2 L3", "0 PICK P1 T1",
]


def test_rest_all():
    # min 3, ALL. aaa picks 1, then 2 units at 1 and 2 while its other units are allocated: short twice; at 3 it has
    # 4 picked units and ships them. bbb picks its 2 gears at 4 (its pin is needed): short at 4 and 5; at 6 its pin
    # is allocated, still short; at 7 it has 3 picked units and ships them.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"minship": {"min": 3, "rest": "ALL"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 RECEIVE L4 gear 2", "3 PLACED bbb 3", "3 ALLOC T4 bbb gear 2 L4", "3 PICK P1 T4",
        "3 SHIP aaa 4 0",
        "4 PICKED P1 T4",
        "6 RECEIVE L5 pin 1", "6 ALLOC T5 bbb pin 1 L5", "6 PICK P1 T5",
        "7 PICKED P1 T5", "7 SHIP bbb 3 0",
        "END 9", "ORDER aaa SHIPPED 4 4 3 0 2", "ORDER bbb SHIPPED 3 3 7 3 3",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 0", "ITEM nut 0 0 0", "ITEM pin 0 0 0", "PICKER P1 5 5",
    ]


def test_rest_need():
    # min 3, NEED: aaa's need is 0 from tick 0, so it ships whatever it picked at 1, 2 and 3. bbb is short at 4 and
    # 5 (its pin is needed); at 6 its pin is allocated, its need is 0, and it ships its 2 gears; its pin at 7.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"minship": {"min": 3, "rest": "NEED"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 3",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 1 2",
        "3 PICKED P1 T3", "3 RECEIVE L4 gear 2", "3 PLACED bbb 3", "3 ALLOC T4 bbb gear 2 L4", "3 PICK P1 T4",
        "3 SHIP aaa 2 0",
        "4 PICKED P1 T4",
        "6 RECEIVE L5 pin 1", "6 ALLOC T5 bbb pin 1 L5", "6 PICK P1 T5", "6 SHIP bbb 2 1",
        "7 PICKED P1 T5", "7 SHIP bbb 1 0",
        "END 9", "ORDER aaa SHIPPED 4 4 3 0 0", "ORDER bbb SHIPPED 3 3 7 3 2",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 0", "ITEM nut 0 0 0", "ITEM pin 0 0 0", "PICKER P1 5 5",
    ]


def test_complete_is_never_short():
    # Under COMPLETE an order ships only when all its units that it has not shipped are picked: never short.
    spec = spec_of(pickers=1, ship="COMPLETE", features={"minship": {"min": 4, "rest": "NEED"}})
    out = run(spec, WORKLOAD)
    assert "3 SHIP aaa 4 0" in out and "7 SHIP bbb 3 0" in out
    assert out[-7:-5] == ["ORDER aaa SHIPPED 4 4 3 0 0", "ORDER bbb SHIPPED 3 3 7 3 0"]


def test_minship_smoke_and_witnesses():
    smoke(["minship"], n_specs=10)
    smoke(["minship", "maxship", "packing", "expiry", "cancel"], n_specs=8, n_workloads=10)
    found = witnessed_changes("minship", n_specs=12)
    assert found.get("add", 0) >= 10, found
    # The changes show only under PARTIAL, in about half of the specs.
    assert found.get("An order with fewer picked units than the minimum", 0) >= 3, found
    assert found.get("The minimum of a shipment is", 0) >= 3, found
