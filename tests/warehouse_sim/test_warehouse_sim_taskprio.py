"""Task priorities: the task order by the priorities of the orders, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

FOUR_ORDERS = """
    RECEIVE at=0 item=bolt qty=10
    ORDER at=0 name=aaa prio=2 lines=bolt:1
    ORDER at=0 name=bbb prio=3 lines=bolt:3
    ORDER at=0 name=ccc prio=1 lines=bolt:1
    ORDER at=0 name=ddd prio=2 lines=bolt:2
    END at=6
"""


def test_all_levels_with_the_core_order():
    # FIFO allocation makes T1 aaa (prio 2, 1 unit), T2 bbb (prio 3, 3 units), T3 ccc (prio 1), T4 ddd (prio 2).
    # ALL, CORE: ranks 1, 2, 2, 3 -> T3, then T1 and T4 by number, then T2. One picker, 1 tick per task. The PICK
    # events count by priority: T3 (1), T1 and T4 (2), T2 (3).
    spec = spec_of(pickers=1, features={"taskprio": {"levels": "ALL", "ties": "CORE"}})
    assert run(spec, FOUR_ORDERS) == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 1", "0 PLACED bbb 3", "0 PLACED ccc 1", "0 PLACED ddd 2",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 3 L1", "0 ALLOC T3 ccc bolt 1 L1",
        "0 ALLOC T4 ddd bolt 2 L1", "0 PICK P1 T3",
        "1 PICKED P1 T3", "1 PICK P1 T1", "1 SHIP ccc 1 0",
        "2 PICKED P1 T1", "2 PICK P1 T4", "2 SHIP aaa 1 0",
        "3 PICKED P1 T4", "3 PICK P1 T2", "3 SHIP ddd 2 0",
        "4 PICKED P1 T2", "4 SHIP bbb 3 0",
        "END 6", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 3 3 4 0", "ORDER ccc SHIPPED 1 1 1 0",
        "ORDER ddd SHIPPED 2 2 3 0", "ITEM bolt 3 0 0", "PICKER P1 4 4", "TASKPRIO 1 2 1",
    ]


def test_urgent_levels_with_units():
    # URGENT: ccc (prio 1) has rank 1, the others rank 2. UNITS: among rank 2, the order with the most units
    # first: bbb (3), ddd (2), aaa (1). So T3, T2, T4, T1.
    spec = spec_of(pickers=1, tasks="ORDER", features={"taskprio": {"levels": "URGENT", "ties": "UNITS"}})
    assert run(spec, FOUR_ORDERS) == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 1", "0 PLACED bbb 3", "0 PLACED ccc 1", "0 PLACED ddd 2",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 3 L1", "0 ALLOC T3 ccc bolt 1 L1",
        "0 ALLOC T4 ddd bolt 2 L1", "0 PICK P1 T3",
        "1 PICKED P1 T3", "1 PICK P1 T2", "1 SHIP ccc 1 0",
        "2 PICKED P1 T2", "2 PICK P1 T4", "2 SHIP bbb 3 0",
        "3 PICKED P1 T4", "3 PICK P1 T1", "3 SHIP ddd 2 0",
        "4 PICKED P1 T1", "4 SHIP aaa 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 4 0", "ORDER bbb SHIPPED 3 3 2 0", "ORDER ccc SHIPPED 1 1 1 0",
        "ORDER ddd SHIPPED 2 2 3 0", "ITEM bolt 3 0 0", "PICKER P1 4 4", "TASKPRIO 1 2 1",
    ]


def test_units_ties_keep_the_tasks_of_one_order_by_number():
    # aaa and bbb both have prio 2 and 3 units, so the task order ORDER decides between them: aaa (order 1) first.
    # At 0, T1 (aaa) before T2 (bbb). At 1 the nut arrives and T3 (aaa) is created: it comes before T2 too. At 2
    # ccc (prio 1) is placed, T4 is created and comes before T2. TASKPRIO: T1, T3, T2 of prio 2 and T4 of prio 1.
    spec = spec_of(pickers=1, tasks="ORDER", features={"taskprio": {"levels": "ALL", "ties": "UNITS"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=2 lines=bolt:2,nut:1
        ORDER at=0 name=bbb prio=2 lines=bolt:3
        RECEIVE at=1 item=nut qty=1
        ORDER at=2 name=ccc prio=1 lines=bolt:1
        END at=5
    """) == [
        "0 RECEIVE L1 bolt 6", "0 PLACED aaa 3", "0 PLACED bbb 3", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 3 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 RECEIVE L2 nut 1", "1 ALLOC T3 aaa nut 1 L2", "1 PICK P1 T3",
        "2 PICKED P1 T3", "2 PLACED ccc 1", "2 ALLOC T4 ccc bolt 1 L1", "2 PICK P1 T4", "2 SHIP aaa 3 0",
        "3 PICKED P1 T4", "3 PICK P1 T2", "3 SHIP ccc 1 0",
        "4 PICKED P1 T2", "4 SHIP bbb 3 0",
        "END 5", "ORDER aaa SHIPPED 3 3 2 1", "ORDER bbb SHIPPED 3 3 4 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ITEM bolt 0 0 0", "ITEM nut 0 0 0", "PICKER P1 4 4", "TASKPRIO 1 3 0",
    ]


def test_rush_comes_before_the_task_priorities():
    # bbb (prio 3) is rushed: Rush orders comes on top of the task order, so P1 takes T2 (bbb) before T1 (aaa,
    # prio 1). The allocation also puts bbb first: FIFO policy with rushed orders first gives T1 to bbb.
    spec = spec_of(pickers=1, features={"taskprio": {"levels": "ALL", "ties": "CORE"},
                                        "rush": {"among": "POLICY"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=3 lines=bolt:1
        RUSH at=0 name=bbb
        END at=4
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 RUSHED bbb",
        "0 ALLOC T1 bbb bolt 1 L1", "0 ALLOC T2 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP bbb 1 0",
        "2 PICKED P1 T2", "2 SHIP aaa 1 0",
        "END 4", "ORDER aaa SHIPPED 1 1 2 0 0", "ORDER bbb SHIPPED 1 1 1 0 1", "ITEM bolt 3 0 0", "PICKER P1 2 2",
        "TASKPRIO 1 0 1",
    ]


def test_smoke():
    smoke(["taskprio"])
    smoke(["taskprio", "rush", "zones", "travel", "preempt", "batching", "aging", "holds"], n_specs=10, seed=1)


def test_changes_are_witnessed():
    found = witnessed_changes("taskprio")
    assert found.get("add", 0) >= 7, found
    for key in ("The task order", "Among tasks of the same rank, the task order"):
        assert found.get(key, 0) >= 5, (key, found)
