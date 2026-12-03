"""Packing on hand-derived workloads: the station's places, the order in which waiting orders start packing, units
picked while an order is packed, and a cancelled order that leaves the station."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_one_place_by_priority():
    # All three orders are complete at 1 and wait for packing. One place, by priority: bbb (1) packs at 1 and ships at
    # 3, then ccc (2) packs at 3 and ships at 5, then aaa (3) packs at 5 and ships at 7.
    spec = spec_of(pickers=3, features={"packing": {"slots": 1, "ticks": 2, "order": "PRIORITY"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=3 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=2 lines=bolt:1
        END at=9
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2", "0 PICK P3 T3",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 PACK bbb",
        "3 PACKED bbb", "3 SHIP bbb 1 0", "3 PACK ccc",
        "5 PACKED ccc", "5 SHIP ccc 1 0", "5 PACK aaa",
        "7 PACKED aaa", "7 SHIP aaa 1 0",
        "END 9", "ORDER aaa SHIPPED 1 1 7 0 1", "ORDER bbb SHIPPED 1 1 3 0 1", "ORDER ccc SHIPPED 1 1 5 0 1",
        "ITEM bolt 2 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1",
    ]


def test_two_places_by_number():
    # Two places, in the order of their numbers: aaa and bbb pack at 1 and ship at 3; ccc packs at 3, ships at 5.
    spec = spec_of(pickers=3, features={"packing": {"slots": 2, "ticks": 2, "order": "NUMBER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=3 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=2 lines=bolt:1
        END at=6
    """)[10:] == [
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 PACK aaa", "1 PACK bbb",
        "3 PACKED aaa", "3 PACKED bbb", "3 SHIP aaa 1 0", "3 SHIP bbb 1 0", "3 PACK ccc",
        "5 PACKED ccc", "5 SHIP ccc 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 3 0 1", "ORDER bbb SHIPPED 1 1 3 0 1", "ORDER ccc SHIPPED 1 1 5 0 1",
        "ITEM bolt 2 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1",
    ]


def test_units_picked_while_packed_and_a_cancelled_order():
    # PARTIAL. aaa's 2 bolts are picked at 1: it packs at 1 (until 3); its nut, picked at 2 while it is being packed,
    # ships with it at 3. bbb (picked at 3) packs at 3 until 5, but is cancelled at 4: its place is free at once, so
    # ccc (picked at 4) packs at 4 and ships at 6. bbb's picked bolt is scrapped.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"cancel": {"picking": "STOP", "restock": "SCRAP"},
                                                        "packing": {"slots": 1, "ticks": 2, "order": "NUMBER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=4
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=2 lines=bolt:2,nut:1
        ORDER at=0 name=bbb prio=2 lines=bolt:1
        ORDER at=0 name=ccc prio=2 lines=bolt:1
        CANCEL at=4 name=bbb
        END at=8
    """) == [
        "0 RECEIVE L1 bolt 4", "0 RECEIVE L2 nut 1", "0 PLACED aaa 3", "0 PLACED bbb 1", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa nut 1 L2", "0 ALLOC T3 bbb bolt 1 L1", "0 ALLOC T4 ccc bolt 1 L1",
        "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 PACK aaa",
        "2 PICKED P1 T2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 PICK P1 T4", "3 PACKED aaa", "3 SHIP aaa 3 0", "3 PACK bbb",
        "4 PICKED P1 T4", "4 CANCELLED bbb", "4 PACK ccc",
        "6 PACKED ccc", "6 SHIP ccc 1 0",
        "END 8", "ORDER aaa SHIPPED 3 3 3 0 1", "ORDER bbb CANCELLED 0 1 4 0 1", "ORDER ccc SHIPPED 1 1 6 0 1",
        "ITEM bolt 0 0 0", "ITEM nut 0 0 0", "PICKER P1 4 4", "CANCELLED 1 1",
    ]


def test_packed_again_after_each_shipment():
    # PARTIAL, 1 tick of packing. aaa's bolt is picked at 1: it packs at 1 until 2. Its pin is picked in the
    # completion step of 2, while it is still being packed, so at 2 it ships the bolt and the pin. It is then no
    # longer packed: its nut, picked at 3, needs a new packing (PACK at 3, ships at 4).
    spec = spec_of(pickers=1, ship="PARTIAL", features={"packing": {"slots": 1, "ticks": 1, "order": "NUMBER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=1
        RECEIVE at=0 item=pin qty=1
        RECEIVE at=0 item=nut qty=1
        ORDER at=0 name=aaa prio=2 lines=bolt:1,pin:1,nut:1
        END at=6
    """) == [
        "0 RECEIVE L1 bolt 1", "0 RECEIVE L2 pin 1", "0 RECEIVE L3 nut 1", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 aaa pin 1 L2", "0 ALLOC T3 aaa nut 1 L3", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 PACK aaa",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 PACKED aaa", "2 SHIP aaa 2 1",
        "3 PICKED P1 T3", "3 PACK aaa",
        "4 PACKED aaa", "4 SHIP aaa 1 0",
        "END 6", "ORDER aaa SHIPPED 3 3 4 0 2", "ITEM bolt 0 0 0", "ITEM nut 0 0 0", "ITEM pin 0 0 0",
        "PICKER P1 3 3",
    ]


def test_packing_smoke_and_witnesses():
    smoke(["packing"], n_specs=10)
    smoke(["packing", "cancel", "expiry", "minship", "maxship"], n_specs=8, n_workloads=10)
    found = witnessed_changes("packing")
    assert found.get("add", 0) >= 8, found
    assert found.get("The packing station", 0) >= 12, found  # the order and the places
    assert found.get("Packing an order", 0) >= 6, found
