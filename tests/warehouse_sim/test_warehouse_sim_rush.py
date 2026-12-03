"""Rush: RUSH commands on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

RUSH_WORKLOAD = """
    RECEIVE at=0 item=nut qty=1
    ORDER at=0 name=aaa prio=1 lines=nut:2
    ORDER at=0 name=bbb prio=3 lines=nut:2
    ORDER at=0 name=ccc prio=2 lines=nut:2
    RUSH at=0 name=bbb
    RUSH at=0 name=ccc
    RUSH at=0 name=bbb
    RUSH at=0 name=zzz
    RECEIVE at=2 item=nut qty=3
    END at=6
"""


def test_rushed_orders_in_command_order():
    # PRIORITY would rank aaa, ccc, bbb; rushed orders come first, by COMMAND in the order bbb, ccc. So bbb gets
    # L1's unit at 0. At 2 bbb takes 1 of L2 (T2), ccc 2 (T3), and aaa nothing. P1 takes T2 first (bbb rushed
    # first), then T3. aaa waits in all 6 tally steps.
    spec = spec_of(pickers=1, policy="PRIORITY", features={"rush": {"among": "COMMAND"}})
    assert run(spec, RUSH_WORKLOAD) == [
        "0 RECEIVE L1 nut 1", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PLACED ccc 2",
        "0 RUSHED bbb", "0 RUSHED ccc", "0 RUSH_FAILED bbb", "0 RUSH_FAILED zzz",
        "0 ALLOC T1 bbb nut 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "2 RECEIVE L2 nut 3", "2 ALLOC T2 bbb nut 1 L2", "2 ALLOC T3 ccc nut 2 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3", "3 SHIP bbb 2 0",
        "4 PICKED P1 T3", "4 SHIP ccc 2 0",
        "END 6", "ORDER aaa OPEN 0 2 - 6 0", "ORDER bbb SHIPPED 2 2 3 2 1", "ORDER ccc SHIPPED 2 2 4 2 1",
        "ITEM nut 0 0 2", "PICKER P1 3 3",
    ]


def test_rushed_orders_by_the_policy():
    # POLICY: the rushed orders keep the PRIORITY order among themselves, ccc (2) before bbb (3), then aaa.
    spec = spec_of(pickers=1, policy="PRIORITY", features={"rush": {"among": "POLICY"}})
    assert run(spec, RUSH_WORKLOAD) == [
        "0 RECEIVE L1 nut 1", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 PLACED ccc 2",
        "0 RUSHED bbb", "0 RUSHED ccc", "0 RUSH_FAILED bbb", "0 RUSH_FAILED zzz",
        "0 ALLOC T1 ccc nut 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1",
        "2 RECEIVE L2 nut 3", "2 ALLOC T2 ccc nut 1 L2", "2 ALLOC T3 bbb nut 2 L2", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PICK P1 T3", "3 SHIP ccc 2 0",
        "4 PICKED P1 T3", "4 SHIP bbb 2 0",
        "END 6", "ORDER aaa OPEN 0 2 - 6 0", "ORDER bbb SHIPPED 2 2 4 2 1", "ORDER ccc SHIPPED 2 2 3 2 1",
        "ITEM nut 0 0 2", "PICKER P1 3 3",
    ]


def test_rushed_tasks_are_picked_first():
    # ccc is rushed at 1, so P1 takes T3 before T2 although the task order ORDER puts bbb first. At 2 aaa has
    # shipped (at 1), so its RUSH fails.
    spec = spec_of(pickers=1, tasks="ORDER", features={"rush": {"among": "POLICY"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:1
        RUSH at=1 name=ccc
        RUSH at=2 name=aaa
        END at=5
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RUSHED ccc", "1 PICK P1 T3", "1 SHIP aaa 1 0",
        "2 PICKED P1 T3", "2 RUSH_FAILED aaa", "2 PICK P1 T2", "2 SHIP ccc 1 0",
        "3 PICKED P1 T2", "3 SHIP bbb 1 0",
        "END 5", "ORDER aaa SHIPPED 1 1 1 0 0", "ORDER bbb SHIPPED 1 1 3 0 0", "ORDER ccc SHIPPED 1 1 2 0 1",
        "ITEM bolt 2 0 0", "PICKER P1 3 3",
    ]


def test_rush_smoke_and_witnesses():
    smoke(["rush", "holds", "credit", "due", "breaks"])
    found = witnessed_changes("rush")
    assert found.get("add", 0) >= 7, found
    assert found.get("Rushed orders are", 0) >= 4, found
