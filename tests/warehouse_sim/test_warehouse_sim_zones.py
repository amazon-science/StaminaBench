"""Zones on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_fixed_zones_without_help():
    # bolt is in zone 1, nut in zone 2. P1 (zone 1) can take no nut task at 0; P2 (zone 2) and P3 (no zone) take
    # T1 and T2. At 1 P1 takes T4 (bolt), P2 T3.
    spec = spec_of(pickers=3, features={"zones": {"mode": "FIXED", "help": "NO"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=5
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=nut:1
        ORDER at=0 name=bbb prio=1 lines=nut:1
        ORDER at=0 name=ccc prio=1 lines=nut:1
        ORDER at=1 name=ddd prio=1 lines=bolt:1
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 nut 5", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1",
        "0 ALLOC T1 aaa nut 1 L1", "0 ALLOC T2 bbb nut 1 L1", "0 ALLOC T3 ccc nut 1 L1",
        "0 PICK P2 T1", "0 PICK P3 T2",
        "1 PICKED P2 T1", "1 PICKED P3 T2", "1 PLACED ddd 1", "1 ALLOC T4 ddd bolt 1 L2", "1 PICK P1 T4",
        "1 PICK P2 T3", "1 SHIP aaa 1 0", "1 SHIP bbb 1 0",
        "2 PICKED P1 T4", "2 PICKED P2 T3", "2 SHIP ccc 1 0", "2 SHIP ddd 1 0",
        "END 4", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 1 0", "ORDER ccc SHIPPED 1 1 2 0",
        "ORDER ddd SHIPPED 1 1 2 0", "ITEM bolt 4 0 0", "ITEM nut 2 0 0",
        "PICKER P1 1 1 0", "PICKER P2 2 2 0", "PICKER P3 1 1 0",
    ]


def test_fixed_zones_with_help():
    # At 0 P1 takes T3 (bolt, its zone) and P2 T1. At 1 no zone-1 task waits, so P1 helps with T2 (nut): a switch.
    spec = spec_of(pickers=2, features={"zones": {"mode": "FIXED", "help": "YES"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=5
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=nut:1
        ORDER at=0 name=bbb prio=1 lines=nut:1,bolt:1
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 nut 5", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 2",
        "0 ALLOC T1 aaa nut 1 L1", "0 ALLOC T2 bbb nut 1 L1", "0 ALLOC T3 bbb bolt 1 L2",
        "0 PICK P1 T3", "0 PICK P2 T1",
        "1 PICKED P1 T3", "1 PICKED P2 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0",
        "2 PICKED P1 T2", "2 SHIP bbb 2 0",
        "END 3", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 2 2 2 0", "ITEM bolt 4 0 0", "ITEM nut 3 0 0",
        "PICKER P1 2 2 1", "PICKER P2 1 1 0",
    ]


def test_prefer_the_zone_of_the_last_task():
    # P1 first takes T1 (nut, zone 2, the first in task order). At 1 it prefers zone 2: T4 before T2 and T3. At 2 no
    # zone-2 task waits: T2 (bolt), one switch; then T3 in zone 1.
    spec = spec_of(pickers=1, features={"zones": {"mode": "PREFER", "help": "NO"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=aaa prio=1 lines=nut:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=1 name=ccc prio=1 lines=bolt:1
        ORDER at=1 name=ddd prio=1 lines=nut:1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 5", "0 PLACED aaa 1", "0 PLACED bbb 1",
        "0 ALLOC T1 aaa nut 1 L2", "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED ccc 1", "1 PLACED ddd 1", "1 ALLOC T3 ccc bolt 1 L1", "1 ALLOC T4 ddd nut 1 L2",
        "1 PICK P1 T4", "1 SHIP aaa 1 0",
        "2 PICKED P1 T4", "2 PICK P1 T2", "2 SHIP ddd 1 0",
        "3 PICKED P1 T2", "3 PICK P1 T3", "3 SHIP bbb 1 0",
        "4 PICKED P1 T3", "4 SHIP ccc 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ORDER ccc SHIPPED 1 1 4 0",
        "ORDER ddd SHIPPED 1 1 2 0", "ITEM bolt 3 0 0", "ITEM nut 3 0 0", "PICKER P1 4 4 1",
    ]


def test_zones_smoke_and_witnesses():
    smoke(["zones", "shifts", "breaks", "batching"], n_specs=10, n_workloads=10)
    found = witnessed_changes("zones")
    assert found.get("add", 0) >= 7, found
    assert found.get("The pickers", 0) >= 5, found
