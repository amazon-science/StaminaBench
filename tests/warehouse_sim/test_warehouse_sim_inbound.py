"""Inbound on hand-derived workloads: ORDER and LAST, ALL and URGENT, the arrival, a lot that never arrives and the
ITEM field."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    EXPECT at=0 item=gear qty=3 eta=3
    RECEIVE at=1 item=gear qty=2
    ORDER at=1 name=aaa prio=2 lines=gear:4
    END at=6
"""


def test_inbound_in_lot_order():
    # ORDER: aaa takes the 3 expected units of L1 first (FIFO), then 1 of L2. P1 passes over T1 until L1 arrives
    # at 3, before the picking step of 3.
    spec = spec_of(pickers=1, features={"inbound": {"use": "ORDER", "who": "ALL"}})
    assert run(spec, WORKLOAD) == [
        "0 EXPECT L1 gear 3 3",
        "1 RECEIVE L2 gear 2", "1 PLACED aaa 4", "1 ALLOC T1 aaa gear 3 L1", "1 ALLOC T2 aaa gear 1 L2",
        "1 PICK P1 T2",
        "2 PICKED P1 T2",
        "3 ARRIVE L1", "3 PICK P1 T1",
        "4 PICKED P1 T1", "4 SHIP aaa 4 0",
        "END 6", "ORDER aaa SHIPPED 4 4 4 0", "ITEM gear 1 0 0 0", "PICKER P1 2 2",
    ]


def test_inbound_last():
    # LAST: aaa takes both units of L2 first, then 2 expected units of L1.
    spec = spec_of(pickers=1, features={"inbound": {"use": "LAST", "who": "ALL"}})
    assert run(spec, WORKLOAD) == [
        "0 EXPECT L1 gear 3 3",
        "1 RECEIVE L2 gear 2", "1 PLACED aaa 4", "1 ALLOC T1 aaa gear 2 L2", "1 ALLOC T2 aaa gear 2 L1",
        "1 PICK P1 T1",
        "2 PICKED P1 T1",
        "3 ARRIVE L1", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 SHIP aaa 4 0",
        "END 6", "ORDER aaa SHIPPED 4 4 4 0", "ITEM gear 1 0 0 0", "PICKER P1 2 2",
    ]


def test_inbound_urgent_and_a_lot_that_never_arrives():
    # URGENT: aaa (priority 2) may not take the expected units; bbb (priority 1) takes 2 of them. L1's eta is
    # after the end, so T1 is never picked, and the report counts the 4 units of L1 as expected.
    spec = spec_of(pickers=1, features={"inbound": {"use": "ORDER", "who": "URGENT"}})
    assert run(spec, """
        EXPECT at=0 item=nut qty=4 eta=9
        ORDER at=0 name=aaa prio=2 lines=nut:1
        ORDER at=0 name=bbb prio=1 lines=nut:2
        END at=4
    """) == [
        "0 EXPECT L1 nut 4 9", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 ALLOC T1 bbb nut 2 L1",
        "END 4", "ORDER aaa OPEN 0 1 - 4", "ORDER bbb OPEN 0 2 - 0", "ITEM nut 4 2 1 4", "PICKER P1 0 0",
    ]


def test_inbound_arrives_after_the_reorder_units():
    # aaa takes 1 expected unit of L1 at 0; the position of gear is then 1, below the point 2, so 5 units are
    # ordered, which arrive at 3, the eta of L1: the RECEIVE of L2 comes first, then ARRIVE L1, and P1 picks T1.
    spec = spec_of(pickers=1, features={"reorder": {"point": 2, "batch": 5, "lead": 3, "need": "IGNORE",
                                                    "size": "FIXED"},
                                        "inbound": {"use": "ORDER", "who": "ALL"}})
    assert run(spec, """
        ORDER at=0 name=aaa prio=1 lines=gear:1
        EXPECT at=0 item=gear qty=2 eta=3
        END at=5
    """) == [
        "0 PLACED aaa 1", "0 EXPECT L1 gear 2 3", "0 ALLOC T1 aaa gear 1 L1", "0 REORDER gear 5",
        "3 RECEIVE L2 gear 5", "3 ARRIVE L1", "3 PICK P1 T1",
        "4 PICKED P1 T1", "4 SHIP aaa 1 0",
        "END 5", "ORDER aaa SHIPPED 1 1 4 0", "ITEM gear 6 0 0 0 0", "PICKER P1 1 1",
    ]


def test_inbound_smoke_and_witnesses():
    smoke(["inbound", "expiry", "fefo", "quarantine", "capacity", "putaway", "reorder", "subs", "nomix", "safety",
           "batching", "preempt", "damage"], n_specs=12, n_workloads=12)
    found = witnessed_changes("inbound")
    assert found.get("add", 0) >= 8, found
    assert sum(v for k, v in found.items() if k != "add") >= 15, found
