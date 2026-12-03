"""Top-ups on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=2
    ORDER at=0 name=aaa prio=3 lines=bolt:3
    ORDER at=1 name=bbb prio=1 lines=bolt:2
    RECEIVE at=1 item=bolt qty=2
    END at=3
"""


def test_started_orders_go_first():
    # PRIORITY ranks bbb before aaa at 1, but aaa has started (2 of 3 bolts picked): it takes the first unit of L2.
    # At 2 bbb has started too (topups 1 each).
    spec = spec_of(pickers=1, policy="PRIORITY", features={"topup": {"among": "ALL", "started": "ANY"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 2", "1 RECEIVE L2 bolt 2", "1 ALLOC T2 aaa bolt 1 L2",
        "1 ALLOC T3 bbb bolt 1 L2", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP aaa 3 0",
        "END 3", "ORDER aaa SHIPPED 3 3 2 1 1", "ORDER bbb OPEN 0 2 - 2 1", "ITEM bolt 1 1 1", "PICKER P1 2 3",
    ]


def test_alloc_counts_only_allocated_units():
    # With ALLOC, aaa has no allocated unit at 1 (T1 is picked), so it has not started and bbb goes first. Both
    # lots end empty.
    spec = spec_of(pickers=1, policy="PRIORITY", features={"topup": {"among": "ALL", "started": "ALLOC"}})
    assert run(spec, WORKLOAD) == [
        "0 RECEIVE L1 bolt 2", "0 PLACED aaa 3", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PLACED bbb 2", "1 RECEIVE L2 bolt 2", "1 ALLOC T2 bbb bolt 2 L2", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 SHIP bbb 2 0",
        "END 3", "ORDER aaa OPEN 0 3 - 3 0", "ORDER bbb SHIPPED 2 2 2 0 0", "ITEM bolt 0 0 1", "PICKER P1 2 2",
    ]


def test_same_keeps_the_places_of_each_priority():
    # At 0 nobody has started: ccc and ddd take a pin each. At 1 the FIFO ranking is aaa (1), bbb (2), ccc (2,
    # started), ddd (1, started). SAME: priority 1 holds places 1 and 4 -> ddd, aaa; priority 2 places 2 and 3 ->
    # ccc, bbb: ddd, ccc, bbb, aaa. bbb gets the last bolt. With ALL: ccc, ddd, aaa, bbb, and aaa gets it.
    workload = """
        RECEIVE at=0 item=pin qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=2 lines=bolt:2
        ORDER at=0 name=ccc prio=2 lines=pin:1,bolt:1
        ORDER at=0 name=ddd prio=1 lines=pin:1,bolt:1
        RECEIVE at=1 item=bolt qty=3
        END at=2
    """
    head = ["0 RECEIVE L1 pin 2", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PLACED ccc 2", "0 PLACED ddd 2",
            "0 ALLOC T1 ccc pin 1 L1", "0 ALLOC T2 ddd pin 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
            "1 PICKED P1 T1", "1 PICKED P2 T2", "1 RECEIVE L2 bolt 3"]
    spec = spec_of(features={"topup": {"among": "SAME", "started": "ANY"}})
    assert run(spec, workload) == head + [
        "1 ALLOC T3 ddd bolt 1 L2", "1 ALLOC T4 ccc bolt 1 L2", "1 ALLOC T5 bbb bolt 1 L2",
        "1 PICK P1 T3", "1 PICK P2 T4",
        "END 2", "ORDER aaa OPEN 0 2 - 2 0", "ORDER bbb OPEN 0 2 - 2 0", "ORDER ccc OPEN 0 2 - 1 1",
        "ORDER ddd OPEN 0 2 - 1 1", "ITEM bolt 3 3 3", "ITEM pin 0 0 0", "PICKER P1 1 2", "PICKER P2 1 2",
    ]
    spec = spec_of(features={"topup": {"among": "ALL", "started": "ANY"}})
    assert run(spec, workload) == head + [
        "1 ALLOC T3 ccc bolt 1 L2", "1 ALLOC T4 ddd bolt 1 L2", "1 ALLOC T5 aaa bolt 1 L2",
        "1 PICK P1 T3", "1 PICK P2 T4",
        "END 2", "ORDER aaa OPEN 0 2 - 2 0", "ORDER bbb OPEN 0 2 - 2 0", "ORDER ccc OPEN 0 2 - 1 1",
        "ORDER ddd OPEN 0 2 - 1 1", "ITEM bolt 3 3 3", "ITEM pin 0 0 0", "PICKER P1 1 2", "PICKER P2 1 2",
    ]


def test_topup_smoke_and_witnesses():
    smoke(["topup", "cancel", "expiry", "breaks", "caps", "noskip"], n_specs=12, n_workloads=10)
    found = witnessed_changes("topup")
    assert found.get("add", 0) >= 8, found
    assert all(v >= 3 for v in found.values()), found
