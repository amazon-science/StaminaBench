"""Merges on hand-derived workloads: SKIP and DROP, NEW and OLDEST, expiry of the merged lot, failures and the report
line."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_merge_skip_into_a_new_lot():
    # At 1, L1 has no unit on hand and L2 has the waiting task T2, so only L3 and L4 merge, into the new lot L5 with
    # 4 + 1 units. There is no lot of nut. bbb then takes 2 units from L2 and 4 from L5 (FIFO).
    spec = spec_of(pickers=1, features={"merge": {"tasks": "SKIP", "into": "NEW"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=2
        RECEIVE at=0 item=gear qty=3
        RECEIVE at=0 item=gear qty=4
        RECEIVE at=0 item=gear qty=1
        ORDER at=0 name=aaa prio=1 lines=gear:3
        MERGE at=1 item=gear
        MERGE at=1 item=nut
        ORDER at=1 name=bbb prio=1 lines=gear:6
        END at=6
    """) == [
        "0 RECEIVE L1 gear 2", "0 RECEIVE L2 gear 3", "0 RECEIVE L3 gear 4", "0 RECEIVE L4 gear 1", "0 PLACED aaa 3",
        "0 ALLOC T1 aaa gear 2 L1", "0 ALLOC T2 aaa gear 1 L2", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 MERGED L5 gear 5 2", "1 MERGE_FAILED nut", "1 PLACED bbb 6", "1 ALLOC T3 bbb gear 2 L2",
        "1 ALLOC T4 bbb gear 4 L5", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 3 0",
        "3 PICKED P1 T3", "3 PICK P1 T4",
        "4 PICKED P1 T4", "4 SHIP bbb 6 0",
        "END 6", "ORDER aaa SHIPPED 3 3 2 0", "ORDER bbb SHIPPED 6 6 4 0", "ITEM gear 1 0 0", "PICKER P1 4 4",
        "MERGES 1 2 5",
    ]


def test_merge_drop_into_the_oldest_lot_with_expiry():
    # At 1, L1 has T1 being picked and is not merged. L2 has the waiting task T3, which is dropped (DROP); L3 merges
    # into L2, which gets L3's expiry tick 6, the earliest. bbb takes its unit again from L2. At 6, L2 expires with
    # its 3 free units, and L3, empty, expires with 0.
    spec = spec_of(pickers=1, pick_ticks=2, features={"expiry": {"waiting": "KEEP"},
                                                      "merge": {"tasks": "DROP", "into": "OLDEST"}})
    assert run(spec, """
        RECEIVE at=0 item=pin qty=3 exp=9
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=pin qty=2 exp=6
        ORDER at=0 name=aaa prio=1 lines=pin:1
        ORDER at=0 name=bbb prio=1 lines=pin:3
        MERGE at=1 item=pin
        END at=9
    """) == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 2", "0 RECEIVE L3 pin 2", "0 PLACED aaa 1", "0 PLACED bbb 3",
        "0 ALLOC T1 aaa pin 1 L1", "0 ALLOC T2 bbb pin 2 L1", "0 ALLOC T3 bbb pin 1 L2", "0 PICK P1 T1",
        "1 MERGED L2 pin 4 2", "1 ALLOC T4 bbb pin 1 L2",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 1 0",
        "4 PICKED P1 T2", "4 PICK P1 T4",
        "6 PICKED P1 T4", "6 EXPIRE L2 3", "6 EXPIRE L3 0", "6 SHIP bbb 3 0",
        "END 9", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 3 3 6 0", "ITEM pin 0 0 0 3", "PICKER P1 3 6",
        "MERGES 1 2 4",
    ]


def test_merge_passes_over_a_locked_lot():
    # L2 is locked, so the MERGE at 1 merges L1 and L3 only, into L1, the oldest. L2 keeps its 3 locked units.
    spec = spec_of(pickers=1, features={"locks": {"waiting": "KEEP"}, "merge": {"tasks": "SKIP", "into": "OLDEST"}})
    assert run(spec, """
        RECEIVE at=0 item=nut qty=2
        RECEIVE at=0 item=nut qty=3
        RECEIVE at=0 item=nut qty=1
        LOCK at=0 lot=2
        MERGE at=1 item=nut
        END at=3
    """) == [
        "0 RECEIVE L1 nut 2", "0 RECEIVE L2 nut 3", "0 RECEIVE L3 nut 1", "0 LOCKED L2",
        "1 MERGED L1 nut 3 2",
        "END 3", "ITEM nut 6 0 0 3", "PICKER P1 0 0", "MERGES 1 2 3",
    ]


def test_merge_smoke_and_witnesses():
    smoke(["merge", "expiry", "fefo", "quarantine", "putaway", "locks", "reserve", "recall", "inbound", "travel",
           "lotreport", "counts", "capacity"], n_specs=12, n_workloads=12)
    found = witnessed_changes("merge")
    assert found.get("add", 0) >= 8, found
    assert sum(v for k, v in found.items() if k != "add") >= 15, found
