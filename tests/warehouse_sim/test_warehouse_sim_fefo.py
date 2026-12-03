"""Fefo: the lot policy FEFO and short-dated lots, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=pin qty=3
    RECEIVE at=0 item=pin qty=2 exp=9
    RECEIVE at=0 item=pin qty=4 exp=5
    ORDER at=0 name=aaa prio=1 lines=pin:2
    ORDER at=3 name=bbb prio=3 lines=pin:3
    ORDER at=3 name=ccc prio=2 lines=pin:1
    END at=8
"""


def fefo_spec(short):
    return spec_of(pickers=1, lots="FEFO", features={"expiry": {"waiting": "KEEP"},
                                                     "fefo": {"margin": 2, "short": short}})


def test_fefo_order_and_short_dated_lots_kept_from_priority_3():
    # FEFO takes L3 (exp 5), then L2 (exp 9), then L1 (never expires). At tick 0 a short-dated lot expires at 1 or 2:
    # none, so aaa takes 2 from L3. At tick 3 L3 (exp 5) is short-dated: bbb (priority 3) may not use it and takes 2
    # from L2 and 1 from L1; ccc (priority 2) takes 1 from L3. At 5, after PICKED, L3 expires with KEEP: T4 stays and
    # its free unit (2 on hand - 1 reserved) is scrapped. ITEM pin: L1 2 on hand, expired 1.
    out = run(fefo_spec("URGENT"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 2", "0 RECEIVE L3 pin 4", "0 PLACED aaa 2",
        "0 ALLOC T1 aaa pin 2 L3", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 0",
        "3 PLACED bbb 3", "3 PLACED ccc 1", "3 ALLOC T2 bbb pin 2 L2", "3 ALLOC T3 bbb pin 1 L1",
        "3 ALLOC T4 ccc pin 1 L3", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T3",
        "5 PICKED P1 T3", "5 EXPIRE L3 1", "5 PICK P1 T4", "5 SHIP bbb 3 0",
        "6 PICKED P1 T4", "6 SHIP ccc 1 0",
        "END 8", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 5 0", "ORDER ccc SHIPPED 1 1 6 0",
        "ITEM pin 2 0 0 1", "PICKER P1 4 4",
    ]


def test_short_dated_lots_only_for_priority_3():
    # LOW: at tick 3 the short-dated L3 is kept for bbb (priority 3), which takes its 2 free units first (FEFO), then 1
    # from L2; ccc (priority 2) may not use L3 and takes the last unit of L2. L3 has nothing left when it expires.
    out = run(fefo_spec("LOW"), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 pin 3", "0 RECEIVE L2 pin 2", "0 RECEIVE L3 pin 4", "0 PLACED aaa 2",
        "0 ALLOC T1 aaa pin 2 L3", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 2 0",
        "3 PLACED bbb 3", "3 PLACED ccc 1", "3 ALLOC T2 bbb pin 2 L3", "3 ALLOC T3 bbb pin 1 L2",
        "3 ALLOC T4 ccc pin 1 L2", "3 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T3",
        "5 PICKED P1 T3", "5 EXPIRE L3 0", "5 PICK P1 T4", "5 SHIP bbb 3 0",
        "6 PICKED P1 T4", "6 SHIP ccc 1 0",
        "END 8", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 5 0", "ORDER ccc SHIPPED 1 1 6 0",
        "ITEM pin 3 0 0 0", "PICKER P1 4 4",
    ]


def test_short_dated_rule_under_lifo():
    # LIFO with margin 1: at tick 0 L2 (exp 1) is short-dated, so aaa (priority 3) skips it and takes L1; bbb
    # (priority 1) takes L2 first (LIFO), then L1. L2 expires at 1 with nothing free.
    spec = spec_of(pickers=2, lots="LIFO", features={"expiry": {"waiting": "DROP"},
                                                     "fefo": {"margin": 1, "short": "URGENT"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=4
        RECEIVE at=0 item=pin qty=2 exp=1
        ORDER at=0 name=aaa prio=3 lines=pin:2
        ORDER at=0 name=bbb prio=1 lines=pin:3
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 pin 4", "0 RECEIVE L2 pin 2", "0 PLACED aaa 2", "0 PLACED bbb 3",
        "0 ALLOC T1 aaa pin 2 L1", "0 ALLOC T2 bbb pin 2 L2", "0 ALLOC T3 bbb pin 1 L1",
        "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 EXPIRE L2 0", "1 PICK P1 T3", "1 SHIP aaa 2 0",
        "2 PICKED P1 T3", "2 SHIP bbb 3 0",
        "END 3", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 2 0",
        "ITEM pin 1 0 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_fefo_smoke_and_witnesses():
    smoke(["fefo", "cancel", "reorder", "quarantine"], n_specs=10, n_workloads=10)
    found = witnessed_changes("fefo")
    assert found.get("add", 0) >= 7, found
    assert found.get("A short-dated lot", 0) >= 7, found
    assert found.get("A lot is", 0) >= 6, found
