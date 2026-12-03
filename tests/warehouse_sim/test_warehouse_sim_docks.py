"""Docks on hand-derived workloads: one dock by priority, two docks by picked units, and docks with Carriers."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_one_dock_by_priority():
    # All three are complete at 1. The shipping step takes them by priority: bbb ships, ccc and aaa find the dock
    # taken (WAIT). At 2 ccc ships and aaa waits again; aaa ships at 3. The dock was used in all three steps.
    spec = spec_of(pickers=3, features={"docks": {"docks": 1, "order": "PRIORITY"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=3 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        ORDER at=0 name=ccc prio=2 lines=bolt:1
        END at=5
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 2", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 2 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2", "0 PICK P3 T3",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 SHIP bbb 2 0", "1 WAIT ccc", "1 WAIT aaa",
        "2 SHIP ccc 1 0", "2 WAIT aaa",
        "3 SHIP aaa 1 0",
        "END 5", "ORDER aaa SHIPPED 1 1 3 0", "ORDER bbb SHIPPED 2 2 1 0", "ORDER ccc SHIPPED 1 1 2 0",
        "ITEM bolt 1 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1", "DOCKS 3 3",
    ]


def test_two_docks_by_picked_units():
    # Picked units at the start of the step at 1: aaa 1, bbb 3, ccc 3. By the most picked units, ties by number:
    # bbb, ccc, aaa. Two docks: bbb and ccc ship, aaa waits and ships at 2, when only one dock is used.
    spec = spec_of(pickers=3, ship="PARTIAL", features={"docks": {"docks": 2, "order": "LARGEST"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:3
        ORDER at=0 name=ccc prio=1 lines=bolt:3
        END at=4
    """)[10:] == [
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 SHIP bbb 3 0", "1 SHIP ccc 3 0", "1 WAIT aaa",
        "2 SHIP aaa 1 0",
        "END 4", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 3 3 1 0", "ORDER ccc SHIPPED 3 3 1 0",
        "ITEM bolt 2 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1", "DOCKS 1 1",
    ]


def test_an_order_without_a_carrier_takes_no_dock():
    # Pickup ticks 0, 5. At 1 aaa (priority 1, express) takes the only dock. bbb, kept by the carriers, misses the
    # pickup and writes no WAIT. ccc (priority 1) then finds the dock taken: WAIT. ccc ships at 2, bbb at 5.
    spec = spec_of(pickers=3, features={"docks": {"docks": 1, "order": "NUMBER"},
                                        "carriers": {"period": 5, "first": 0, "ready": "NO", "express": "YES"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=2 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:1
        END at=7
    """)[10:] == [
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 PICKED P3 T3", "1 SHIP aaa 1 0", "1 WAIT ccc",
        "2 SHIP ccc 1 0",
        "5 SHIP bbb 1 0",
        "END 7", "ORDER aaa SHIPPED 1 1 1 0 0", "ORDER bbb SHIPPED 1 1 5 0 4", "ORDER ccc SHIPPED 1 1 2 0 0",
        "ITEM bolt 2 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1", "DOCKS 3 1",
    ]


def test_docks_smoke_and_witnesses():
    smoke(["docks"], n_specs=10)
    smoke(["docks", "carriers", "packing", "cancel"], n_specs=8, n_workloads=10)
    found = witnessed_changes("docks")
    assert found.get("add", 0) >= 8, found
    assert found.get("The shipping step", 0) >= 12, found  # the two other shipping orders
    assert found.get("The warehouse", 0) >= 6, found
