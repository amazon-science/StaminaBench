"""Hand-derived tests of the shipping checks: the order in which the rules that can keep an order from shipping are
checked, the packing of an order whose shipment Maximum shipments cut, and the pointer of Minimum shipments in the
Shipping section."""

from warehouse_sim_helpers import run, spec_of

from staminabench.benchmarks.warehouse_sim.describe import spec_sections


def shipping_text(spec):
    return dict(spec_sections(spec))["Shipping"]


def test_the_first_rule_that_keeps_an_order_decides_also_at_a_tick_without_pickup():
    # Pickup ticks 0 and 4, min 2 (ALL). x has 1 picked unit from 1 on and needs 2 b: the minimum is checked before
    # the carriers and keeps it from shipping at 1, 2, 3 and also at the pickup tick 4, so it has 4 short steps and
    # no missed pickup. y has 2 picked units at 2: the minimum lets it ship, so the carriers decide at 2 and 3 (READY
    # once, 2 missed pickups), and it ships at 4.
    spec = spec_of(pickers=1, ship="PARTIAL", features={
        "carriers": {"period": 4, "first": 0, "ready": "YES", "express": "NO"},
        "minship": {"min": 2, "rest": "ALL"}})
    assert run(spec, """
        RECEIVE at=0 item=a qty=1
        RECEIVE at=0 item=c qty=2
        ORDER at=0 name=x prio=2 lines=a:1,b:2
        ORDER at=0 name=y prio=2 lines=c:2
        END at=5
    """) == [
        "0 RECEIVE L1 a 1", "0 RECEIVE L2 c 2", "0 PLACED x 3", "0 PLACED y 2", "0 ALLOC T1 x a 1 L1",
        "0 ALLOC T2 y c 2 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 READY y",
        "4 SHIP y 2 0",
        "END 5", "ORDER x OPEN 0 3 - 5 0 4", "ORDER y SHIPPED 2 2 4 0 2 0",
        "ITEM a 0 0 0", "ITEM b 0 0 2", "ITEM c 0 0 0", "PICKER P1 2 2",
    ]
    # The order of the checks is stated once, in Shipping, with the rules that are on.
    text = shipping_text(spec)
    assert text.count("are checked one after another, in this order: the shipping rule, then the rules of Minimum "
                      "shipments and Carriers.") == 1
    assert "This holds also at a tick that is not a pickup tick." in text


def test_an_order_whose_shipment_was_cut_waits_for_packing_from_the_next_step():
    # COMPLETE, max 2, one place for 1 tick. aaa is complete at 1 and packs at 1. At 2 it ships 2 of its 3 units; it
    # does not wait for packing at 2, so bbb (complete at 2, not packed) takes the place at 2 although aaa has the
    # smaller number. At 3 bbb ships and aaa waits for packing again: it packs at 3 and ships its last unit at 4.
    spec = spec_of(pickers=2, features={"packing": {"slots": 1, "ticks": 1, "order": "NUMBER"},
                                        "maxship": {"max": 2, "per": "ORDER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        ORDER at=1 name=bbb prio=1 lines=bolt:1
        END at=8
    """) == [
        "0 RECEIVE L1 bolt 6", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 1", "1 ALLOC T2 bbb bolt 1 L1", "1 PICK P1 T2", "1 PACK aaa",
        "2 PICKED P1 T2", "2 PACKED aaa", "2 SHIP aaa 2 1", "2 PACK bbb",
        "3 PACKED bbb", "3 SHIP bbb 1 0", "3 PACK aaa",
        "4 PACKED aaa", "4 SHIP aaa 1 0",
        "END 8", "ORDER aaa SHIPPED 3 3 4 0 2 1", "ORDER bbb SHIPPED 1 1 3 0 1 0", "ITEM bolt 2 0 0",
        "PICKER P1 2 2", "PICKER P2 0 0",
    ]


def test_the_pointer_of_the_minimum_follows_the_shipping_rule():
    # Under COMPLETE the minimum never keeps an order from shipping, so Shipping does not say that it can.
    minship = {"minship": {"min": 3, "rest": "ALL"}}
    complete = shipping_text(spec_of(ship="COMPLETE", features=minship))
    partial = shipping_text(spec_of(ship="PARTIAL", features=minship))
    assert "can be kept from shipping" not in complete
    assert "Orders are checked against a minimum of 3 picked units (see Minimum shipments)." in complete
    assert "An order with fewer than 3 picked units can be kept from shipping (see Minimum shipments)." in partial
