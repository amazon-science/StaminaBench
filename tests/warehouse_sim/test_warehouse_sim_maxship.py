"""Maximum shipments on hand-derived workloads: per order and per line, under COMPLETE, with Packing and with the
minimum of Minimum shipments."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=4
    RECEIVE at=0 item=nut qty=2
    ORDER at=0 name=aaa prio=1 lines=bolt:4,nut:2
    END at=5
"""
HEAD = ["0 RECEIVE L1 bolt 4", "0 RECEIVE L2 nut 2", "0 PLACED aaa 6", "0 ALLOC T1 aaa bolt 4 L1",
        "0 ALLOC T2 aaa nut 2 L2", "0 PICK P1 T1", "1 PICKED P1 T1", "1 PICK P1 T2", "2 PICKED P1 T2"]
TAIL = ["ITEM bolt 0 0 0", "ITEM nut 0 0 0", "PICKER P1 2 2"]


def test_per_order_in_line_order():
    # COMPLETE: aaa is complete at 2 with 6 picked units. max 3 per order, in line order: 3 bolts ship (cut). At 3
    # it is still complete: 1 bolt and 2 nuts, 3 units, ship without a cut.
    spec = spec_of(pickers=1, features={"maxship": {"max": 3, "per": "ORDER"}})
    assert run(spec, WORKLOAD) == HEAD + ["2 SHIP aaa 3 3", "3 SHIP aaa 3 0", "END 5",
                                          "ORDER aaa SHIPPED 6 6 3 0 1"] + TAIL


def test_per_line():
    # max 3 per line: at 2 the bolt line ships 3 of its 4 and the nut line its 2; the last bolt ships at 3.
    spec = spec_of(pickers=1, features={"maxship": {"max": 3, "per": "LINE"}})
    assert run(spec, WORKLOAD) == HEAD + ["2 SHIP aaa 5 1", "3 SHIP aaa 1 0", "END 5",
                                          "ORDER aaa SHIPPED 6 6 3 0 1"] + TAIL


def test_a_cut_shipment_is_packed_again():
    # COMPLETE, max 2, packing of 1 tick. aaa is complete at 1: packs at 1, ships 2 of 3 at 2 and is no longer
    # packed; at 3 it waits for packing again (it was not reached at 2 after it shipped), packs, and ships at 4.
    spec = spec_of(pickers=1, features={"packing": {"slots": 1, "ticks": 1, "order": "NUMBER"},
                                        "maxship": {"max": 2, "per": "ORDER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=1 lines=bolt:3
        END at=6
    """) == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PACK aaa",
        "2 PACKED aaa", "2 SHIP aaa 2 1",
        "3 PACK aaa",
        "4 PACKED aaa", "4 SHIP aaa 1 0",
        "END 6", "ORDER aaa SHIPPED 3 3 4 0 2 1", "ITEM bolt 0 0 0", "PICKER P1 1 1",
    ]


def test_the_minimum_counts_all_picked_units():
    # PARTIAL, min 4, max 3. aaa picks 5 bolts at 1: 5 is at least 4, so it ships, 3 of them. At 2 and 3 it has 2
    # picked units and a needed nut: short. The nut arrives at 3 and is picked at 4: all its units that it has not
    # shipped are picked, and it ships them, 3 units, without a cut.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"minship": {"min": 4, "rest": "ALL"},
                                                        "maxship": {"max": 3, "per": "ORDER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:5,nut:1
        RECEIVE at=3 item=nut qty=1
        END at=6
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 6", "0 ALLOC T1 aaa bolt 5 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 3 3",
        "3 RECEIVE L2 nut 1", "3 ALLOC T2 aaa nut 1 L2", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 SHIP aaa 3 0",
        "END 6", "ORDER aaa SHIPPED 6 6 4 3 2 1", "ITEM bolt 0 0 0", "ITEM nut 0 0 0", "PICKER P1 2 2",
    ]


def test_maxship_smoke_and_witnesses():
    smoke(["maxship"], n_specs=10)
    smoke(["maxship", "minship", "packing", "docks", "carriers", "cancel"], n_specs=8, n_workloads=10)
    found = witnessed_changes("maxship")
    assert found.get("add", 0) >= 8, found
    assert found.get("The maximum of a shipment", 0) >= 6, found
    assert found.get("The maximum of a shipment is", 0) >= 6, found
