"""Picking turns on hand-derived workloads: the order in which the picking step takes the pickers."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_longest_idle_first():
    # Idle ticks: tally 0: P1 busy (0), P2 idle (1); tally 1: P1 1, P2 2. At tick 2, P2 has been idle longer and takes
    # T2, so P1 has 2 idle ticks at tick 3 against P2's 0 and takes T3. In picker order, P1 would take both.
    spec = spec_of(pickers=2, features={"pickorder": {"turn": "LONGEST", "ties": "FIRST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=2 name=bbb prio=1 lines=bolt:1
        ORDER at=3 name=ccc prio=1 lines=bolt:1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 PLACED aaa 1", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 1 0",
        "2 PLACED bbb 1", "2 ALLOC T2 bbb bolt 1 L1", "2 PICK P2 T2",
        "3 PICKED P2 T2", "3 PLACED ccc 1", "3 ALLOC T3 ccc bolt 1 L1", "3 PICK P1 T3", "3 SHIP bbb 1 0",
        "4 PICKED P1 T3", "4 SHIP ccc 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ORDER ccc SHIPPED 1 1 4 0",
        "ITEM bolt 6 0 0", "PICKER P1 2 2", "PICKER P2 1 1",
    ]


def test_ties_in_reverse_picker_order():
    # LAST: at tick 0 both pickers have 0 idle ticks and P2 comes first, so P2 takes T1. Tally 0: P1 1, P2 0; tally
    # 1: P1 2, P2 1, so P1 takes T2 at 2. Tally 2: P1 0, P2 2, so P2 takes T3 at 3.
    spec = spec_of(pickers=2, features={"pickorder": {"turn": "LONGEST", "ties": "LAST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=2 name=bbb prio=1 lines=bolt:1
        ORDER at=3 name=ccc prio=1 lines=bolt:1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 PLACED aaa 1", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P2 T1",
        "1 PICKED P2 T1", "1 SHIP aaa 1 0",
        "2 PLACED bbb 1", "2 ALLOC T2 bbb bolt 1 L1", "2 PICK P1 T2",
        "3 PICKED P1 T2", "3 PLACED ccc 1", "3 ALLOC T3 ccc bolt 1 L1", "3 PICK P2 T3", "3 SHIP bbb 1 0",
        "4 PICKED P2 T3", "4 SHIP ccc 1 0",
        "END 6", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 3 0", "ORDER ccc SHIPPED 1 1 4 0",
        "ITEM bolt 6 0 0", "PICKER P1 1 1", "PICKER P2 2 2",
    ]


WORKLOAD = """
    RECEIVE at=0 item=cog qty=9
    ORDER at=0 name=aaa prio=1 lines=cog:1
    ORDER at=0 name=bbb prio=1 lines=cog:1
    ORDER at=2 name=ccc prio=1 lines=cog:1
    END at=5
"""


def test_fewest_finished_first():
    # At tick 0 no picker has finished a task: picker order, P1 takes T1 and P2 T2. At tick 2, P3 has finished 0 tasks
    # and P1 and P2 one each, so P3 takes T3.
    out = run(spec_of(pickers=3, features={"pickorder": {"turn": "FEWEST", "ties": "FIRST"}}), WORKLOAD)
    assert out == [
        "0 RECEIVE L1 cog 9", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 ALLOC T1 aaa cog 1 L1",
        "0 ALLOC T2 bbb cog 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 SHIP aaa 1 0", "1 SHIP bbb 1 0",
        "2 PLACED ccc 1", "2 ALLOC T3 ccc cog 1 L1", "2 PICK P3 T3",
        "3 PICKED P3 T3", "3 SHIP ccc 1 0",
        "END 5", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 1 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ITEM cog 6 0 0", "PICKER P1 1 1", "PICKER P2 1 1", "PICKER P3 1 1",
    ]


def test_most_finished_first():
    # With MOST, at tick 2 P1 and P2 have finished one task each, P3 none: P1 comes first in picker order.
    out = run(spec_of(pickers=3, features={"pickorder": {"turn": "MOST", "ties": "FIRST"}}), WORKLOAD)
    assert "2 PICK P1 T3" in out and out[-3:] == ["PICKER P1 2 2", "PICKER P2 1 1", "PICKER P3 0 0"]


def test_longest_with_a_break():
    # P1 is AWAY in the tally steps 0 and 1 (idle ticks 0), P2 is idle (1, then 2). P1 comes back at 2; at tick 2
    # P2 has 2 idle ticks and P1 0, so P2 takes T1.
    spec = spec_of(pickers=2, features={"breaks": {"mode": "NOW"}, "pickorder": {"turn": "LONGEST", "ties": "FIRST"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=3
        BREAK at=0 picker=P1 ticks=2
        ORDER at=2 name=aaa prio=1 lines=nut:1
        END at=4
    """)
    assert out == [
        "0 RECEIVE L1 nut 3", "0 BREAK P1 2",
        "2 BACK P1", "2 PLACED aaa 1", "2 ALLOC T1 aaa nut 1 L1", "2 PICK P2 T1",
        "3 PICKED P2 T1", "3 SHIP aaa 1 0",
        "END 4", "ORDER aaa SHIPPED 1 1 3 0", "ITEM nut 2 0 0", "PICKER P1 0 0 2", "PICKER P2 1 1 0",
    ]


def test_pickorder_smoke_and_witnesses():
    smoke(["pickorder"])
    smoke(["pickorder", "breaks", "preempt", "travel", "idlework"], n_specs=10)
    found = witnessed_changes("pickorder", n_specs=6)
    assert found.get("add", 0) >= 4, found
    assert sum(found.values()) - found["add"] >= 10, found
