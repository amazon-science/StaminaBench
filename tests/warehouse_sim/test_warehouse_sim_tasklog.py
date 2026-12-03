"""Task log: the TASK lines of the report, derived by hand from the text of the section Task log."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def tasks(out):
    return [line for line in out if line.startswith("TASK ")]


def test_task_log_with_a_cancelled_task_and_tasks_left_at_the_end():
    # At 0, T1 (aaa) and T2 (bbb) are created and P1 begins T1 for 2 ticks. At 1, aaa is cancelled and, with STOP,
    # T1 is dropped while being picked (ended 1); ccc and ddd take T3 and T4. P1 begins T2 at 1 and finishes it at
    # 3, then begins T3 at 3, which it still picks at the end (4). T4 still waits.
    spec = spec_of(pickers=1, pick_ticks=2, features={"cancel": {"picking": "STOP", "restock": "NEW"},
                                                      "tasklog": {"order": "NUMBER", "times": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        ORDER at=1 name=ccc prio=1 lines=bolt:1
        ORDER at=1 name=ddd prio=1 lines=bolt:1
        CANCEL at=1 name=aaa
        END at=4
    """)
    assert tasks(out) == [
        "TASK T1 aaa L1 2 DROPPED 0 0 1 P1 1",
        "TASK T2 bbb L1 2 PICKED 0 1 3 P1 1",
        "TASK T3 ccc L1 1 PICKING 1 3 - P1 1",
        "TASK T4 ddd L1 1 WAITING 1 - - - 0",
    ]


def test_task_log_by_order_with_spans_and_a_task_begun_twice():
    # ccc (order 1) waits for nut until L2 arrives at 2 (T3). bbb (order 2) and aaa (order 3) take T1 and T2 at 0;
    # P1 begins T1 and P2 T2, for 2 ticks. At 1, P1 goes on a break at once: T1 waits again. P2 finishes T2 at 2 and
    # begins T1 (its second PICK), finishing it at 4; P1 comes back at 4 and begins T3. By order: T3, T1, T2. Spans:
    # T3 created at 2, begun at 4: began 2; T1 created at 0, first begun at 0, finished at 4.
    spec = spec_of(pickers=2, pick_ticks=2, features={"breaks": {"mode": "NOW"},
                                                      "tasklog": {"order": "ORDER", "times": "SPAN"}})
    out = run(spec, """
        ORDER at=0 name=ccc prio=1 lines=nut:1
        RECEIVE at=0 item=gear qty=4
        ORDER at=0 name=bbb prio=1 lines=gear:1
        ORDER at=0 name=aaa prio=1 lines=gear:2
        BREAK at=1 picker=P1 ticks=3
        RECEIVE at=2 item=nut qty=1
        END at=6
    """)
    assert "2 PICK P2 T1" in out and "4 PICK P1 T3" in out
    assert tasks(out) == [
        "TASK T3 ccc L2 1 PICKING 2 2 - P1 1",
        "TASK T1 bbb L1 1 PICKED 0 0 4 P2 2",
        "TASK T2 aaa L1 2 PICKED 0 0 2 P2 1",
    ]


def test_task_log_with_a_batch_that_stops():
    # P1 takes T1 at 0 and T2 of the same lot joins its batch (2 + 2 <= 6): two PICK events at 0. At 1 aaa is
    # cancelled with STOP: T1 is dropped (ended 1) and T2 waits again; P1 begins it again at 1 (its second PICK) and
    # finishes it at 3.
    spec = spec_of(pickers=1, pick_ticks=2,
                   features={"cancel": {"picking": "STOP", "restock": "SCRAP"},
                             "batching": {"by": "LOT", "max": 6, "extra": "NONE"},
                             "tasklog": {"order": "NUMBER", "times": "TICK"}})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=6
        ORDER at=0 name=aaa prio=1 lines=cog:2
        ORDER at=0 name=bbb prio=1 lines=cog:2
        CANCEL at=1 name=aaa
        END at=5
    """)
    assert tasks(out) == ["TASK T1 aaa L1 2 DROPPED 0 0 1 P1 1", "TASK T2 bbb L1 2 PICKED 0 0 3 P1 2"]


def test_tasklog_smoke_and_witnesses():
    smoke(["tasklog", "cancel", "expiry", "breaks", "batching", "splitpick", "preempt", "shifts", "holds", "damage"])
    found = witnessed_changes("tasklog")
    assert found.get("add", 0) >= 8, found
    for key in ("The `TASK` lines of the report", "The began and ended fields of the `TASK` lines are"):
        assert found.get(key, 0) >= 7, (key, found)
