"""Stale tasks: tasks that wait too long are dropped in the tally step, on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_tasks_go_stale_and_are_taken_again():
    # P1 picks T1 from 0 to 3. T2 and T3 wait at the tally steps of 0, 1 and 2: their age reaches 3 at 2, and they go
    # stale in number order. At 3 bbb and ccc take a unit again (T4, T5). T5 waits at 3, 4 and 5 and goes stale at 5;
    # at 6 ccc takes it again (T6). The waits stay 0: at each tally step the wait grows before the tasks go stale.
    spec = spec_of(pickers=1, pick_ticks=3, features={"stale": {"limit": 3, "retake": "ANY"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=10
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:1
        END at=10
    """) == [
        "0 RECEIVE L1 bolt 10", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1",
        "2 STALE T2 bbb 1", "2 STALE T3 ccc 1",
        "3 PICKED P1 T1", "3 ALLOC T4 bbb bolt 1 L1", "3 ALLOC T5 ccc bolt 1 L1", "3 PICK P1 T4", "3 SHIP aaa 1 0",
        "5 STALE T5 ccc 1",
        "6 PICKED P1 T4", "6 ALLOC T6 ccc bolt 1 L1", "6 PICK P1 T6", "6 SHIP bbb 1 0",
        "9 PICKED P1 T6", "9 SHIP ccc 1 0",
        "END 10", "ORDER aaa SHIPPED 1 1 3 0", "ORDER bbb SHIPPED 1 1 6 0", "ORDER ccc SHIPPED 1 1 9 0",
        "ITEM bolt 7 0 0", "PICKER P1 3 9", "STALES 3 3",
    ]


def test_other_lots_only():
    # T2 (bbb, L2) goes stale at 2. With OTHER, bbb may not take from L2 again, and L1 is empty after T1: bbb waits
    # at the tally step of 3, and takes its 2 units from L3 at 4.
    spec = spec_of(pickers=1, pick_ticks=3, features={"stale": {"limit": 3, "retake": "OTHER"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        RECEIVE at=4 item=bolt qty=3
        END at=8
    """) == [
        "0 RECEIVE L1 bolt 2", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 2 L2", "0 PICK P1 T1",
        "2 STALE T2 bbb 2",
        "3 PICKED P1 T1", "3 SHIP aaa 2 0",
        "4 RECEIVE L3 bolt 3", "4 ALLOC T3 bbb bolt 2 L3", "4 PICK P1 T3",
        "7 PICKED P1 T3", "7 SHIP bbb 2 0",
        "END 8", "ORDER aaa SHIPPED 2 2 3 0", "ORDER bbb SHIPPED 2 2 7 1", "ITEM bolt 6 0 0", "PICKER P1 2 6",
        "STALES 1 2",
    ]


def test_the_age_starts_again_after_a_stop():
    # T2 waits at the tally steps of 0 and 1 (age 2), and P1 begins it at 2: its age is 0 again. The break at 3
    # stops it; it waits at 3, 4 and 5 and goes stale at 5. bbb takes a unit again at 6 (T3), which P1 begins when
    # it comes back at 8. P1 is busy at 0, 1, 2, 8, 9 and away at 3 to 7.
    spec = spec_of(pickers=1, pick_ticks=2, features={"breaks": {"mode": "NOW"},
                                                      "stale": {"limit": 3, "retake": "ANY"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        BREAK at=3 picker=P1 ticks=5
        END at=11
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP aaa 1 0",
        "3 BREAK P1 5",
        "5 STALE T2 bbb 1",
        "6 ALLOC T3 bbb bolt 1 L1",
        "8 BACK P1", "8 PICK P1 T3",
        "10 PICKED P1 T3", "10 SHIP bbb 1 0",
        "END 11", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 1 1 10 0", "ITEM bolt 3 0 0", "PICKER P1 2 5 5",
        "STALES 1 1",
    ]


def test_a_task_of_a_held_order_goes_stale():
    # KEEP: aaa's T2 stays in the task queue while aaa is held, no picker takes it, and it ages: stale at 2. After
    # the release at 4, aaa takes its unit again. aaa is held at the tally steps of 1, 2 and 3.
    spec = spec_of(pickers=1, pick_ticks=2, features={"holds": {"tasks": "KEEP"},
                                                      "stale": {"limit": 3, "retake": "ANY"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        HOLD at=1 name=aaa
        RELEASE at=4 name=aaa
        END at=7
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED bbb 1", "0 PLACED aaa 1", "0 ALLOC T1 bbb bolt 1 L1",
        "0 ALLOC T2 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 HELD aaa",
        "2 PICKED P1 T1", "2 SHIP bbb 1 0", "2 STALE T2 aaa 1",
        "4 RELEASED aaa", "4 ALLOC T3 aaa bolt 1 L1", "4 PICK P1 T3",
        "6 PICKED P1 T3", "6 SHIP aaa 1 0",
        "END 7", "ORDER bbb SHIPPED 1 1 2 0 0", "ORDER aaa SHIPPED 1 1 6 0 3", "ITEM bolt 3 0 0", "PICKER P1 2 4",
        "STALES 1 1",
    ]


def test_smoke():
    smoke(["stale"])
    smoke(["stale", "holds", "locks", "counts", "breaks", "preempt", "batching", "subs", "backlog", "due", "cancel"],
          n_specs=10, seed=1)


def test_changes_are_witnessed():
    found = witnessed_changes("stale")
    assert found.get("add", 0) >= 7, found
    for key in ("A task", "A line"):
        assert found.get(key, 0) >= 5, (key, found)
