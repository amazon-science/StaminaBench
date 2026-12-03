"""Carriers on hand-derived workloads: pickup ticks, READY once per wait, express orders of priority 1, and
carriers with Packing."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=aaa prio=2 lines=bolt:3
    RECEIVE at=5 item=bolt qty=1
    RECEIVE at=5 item=gear qty=1
    ORDER at=5 name=bbb prio=1 lines=gear:1
    END at=10
"""


def test_pickups_ready_and_express():
    # Pickup ticks 0, 4, 8. aaa picks 2 of 3 bolts at 1 and, under PARTIAL, could ship at 1, 2 and 3: it writes READY
    # once at 1 and misses 3 pickups, then ships 2 at the pickup tick 4. Its last bolt is picked at 6: READY again
    # (it shipped since its last READY), missed at 6 and 7, ships at 8. bbb (priority 1) is express: it ships at 7.
    spec = spec_of(pickers=1, ship="PARTIAL",
                   features={"carriers": {"period": 4, "first": 0, "ready": "YES", "express": "YES"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 READY aaa",
        "4 SHIP aaa 2 1",
        "5 RECEIVE L2 bolt 1", "5 RECEIVE L3 gear 1", "5 PLACED bbb 1", "5 ALLOC T2 aaa bolt 1 L2",
        "5 ALLOC T3 bbb gear 1 L3", "5 PICK P1 T2",
        "6 PICKED P1 T2", "6 PICK P1 T3", "6 READY aaa",
        "7 PICKED P1 T3", "7 SHIP bbb 1 0",
        "8 SHIP aaa 1 0",
        "END 10", "ORDER aaa SHIPPED 3 3 8 5 5", "ORDER bbb SHIPPED 1 1 7 0 0",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 0", "PICKER P1 3 3",
    ]


def test_no_ready_and_no_express():
    # The same workload without READY events and without express orders: bbb, picked at 7, misses the pickup at 7
    # and ships at 8 after aaa, in the order of their numbers.
    spec = spec_of(pickers=1, ship="PARTIAL",
                   features={"carriers": {"period": 4, "first": 0, "ready": "NO", "express": "NO"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "4 SHIP aaa 2 1",
        "5 RECEIVE L2 bolt 1", "5 RECEIVE L3 gear 1", "5 PLACED bbb 1", "5 ALLOC T2 aaa bolt 1 L2",
        "5 ALLOC T3 bbb gear 1 L3", "5 PICK P1 T2",
        "6 PICKED P1 T2", "6 PICK P1 T3",
        "7 PICKED P1 T3",
        "8 SHIP aaa 1 0", "8 SHIP bbb 1 0",
        "END 10", "ORDER aaa SHIPPED 3 3 8 5 5", "ORDER bbb SHIPPED 1 1 8 0 1",
        "ITEM bolt 0 0 0", "ITEM gear 0 0 0", "PICKER P1 3 3",
    ]


def test_first_pickup_after_tick_0():
    # first=2, period=3: pickup ticks 2, 5, 8. Under COMPLETE aaa and bbb are picked at 1, write READY and miss the
    # tick 1; they ship at 2.
    spec = spec_of(features={"carriers": {"period": 3, "first": 2, "ready": "YES", "express": "NO"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=2 lines=bolt:1
        END at=4
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 READY aaa", "1 READY bbb",
        "2 SHIP aaa 2 0", "2 SHIP bbb 1 0",
        "END 4", "ORDER aaa SHIPPED 2 2 2 0 1", "ORDER bbb SHIPPED 1 1 2 0 1", "ITEM bolt 2 0 0",
        "PICKER P1 1 1", "PICKER P2 1 1",
    ]


def test_an_order_waits_for_a_pickup_only_once_packed():
    # aaa is picked at 1 but not packed: it waits for packing, which writes no READY and misses no pickup. Packed at
    # 2, it misses the ticks 2 and 3 (READY at 2) and ships at the pickup tick 4.
    spec = spec_of(pickers=1, features={"carriers": {"period": 4, "first": 0, "ready": "YES", "express": "NO"},
                                        "packing": {"slots": 1, "ticks": 1, "order": "NUMBER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=2 lines=bolt:1
        END at=6
    """) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 1", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PACK aaa",
        "2 PACKED aaa", "2 READY aaa",
        "4 SHIP aaa 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 4 0 2 1", "ITEM bolt 1 0 0", "PICKER P1 1 1",
    ]


def test_carriers_smoke_and_witnesses():
    smoke(["carriers"], n_specs=10)
    smoke(["carriers", "packing", "docks", "minship", "maxship", "cancel", "breaks"], n_specs=8, n_workloads=10)
    found = witnessed_changes("carriers")
    assert found.get("add", 0) >= 8, found
    for key in ("An order that waits for a pickup", "Orders of priority 1", "The carriers", "The first pickup tick is"):
        assert found.get(key, 0) >= 6, (key, found)
