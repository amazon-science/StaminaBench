"""Preemption on hand-derived workloads: urgent tasks stop busy pickers of less urgent orders."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_urgent_task_preempts_and_the_stopped_task_waits():
    # Tick 0: P1 begins T1 of low (priority 3) with 3 ticks. Tick 1: P1 has 2 left; top (priority 1) takes T2, which
    # waits while no picker is idle, so at the end of the picking step it preempts P1: T1 waits again, P1 begins T2
    # anew with 3 ticks and finishes it at 4. In the picking step of 4, P1 takes T1 again (3 ticks), finished at 7.
    # Busy in the tally steps 0 to 6.
    spec = spec_of(pickers=1, pick_ticks=3, features={"preempt": {"victims": "LOW", "choose": "MOST"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=low prio=3 lines=bolt:2
        ORDER at=1 name=top prio=1 lines=bolt:1
        END at=9
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 PLACED low 2", "0 ALLOC T1 low bolt 2 L1", "0 PICK P1 T1",
        "1 PLACED top 1", "1 ALLOC T2 top bolt 1 L1", "1 PREEMPT P1 T2 T1", "1 PICK P1 T2",
        "4 PICKED P1 T2", "4 PICK P1 T1", "4 SHIP top 1 0",
        "7 PICKED P1 T1", "7 SHIP low 2 0",
        "END 9", "ORDER low SHIPPED 2 2 7 0", "ORDER top SHIPPED 1 1 4 0", "ITEM bolt 2 0 0", "PICKER P1 2 7 1",
    ]


def test_fewest_remaining_ticks_and_ties_by_picker_order():
    # Victims ANY: tasks of priority 2 and 3 can be stopped. Tick 2: P1 picks T1 (aaa, priority 2) with 1 tick left
    # and P2 picks T2 (bbb, priority 3) with 2 left. The urgent tasks T3, T4, T5 come in number order: T3 preempts
    # the picker with the fewest remaining ticks, P1; T4 then can only preempt P2; T5 finds no picker it can preempt
    # and waits. Tick 5: both finish; in the picking step P1 takes T1 and P2 takes T2 (task order FIFO), then T5
    # preempts one of them: both have 3 remaining ticks, so P1, the first in picker order.
    spec = spec_of(pickers=2, pick_ticks=3, features={"preempt": {"victims": "ANY", "choose": "FEWEST"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=9
        ORDER at=0 name=aaa prio=2 lines=gear:1
        ORDER at=1 name=bbb prio=3 lines=gear:1
        ORDER at=2 name=ccc prio=1 lines=gear:1
        ORDER at=2 name=ddd prio=1 lines=gear:1
        ORDER at=2 name=eee prio=1 lines=gear:1
        END at=12
    """)
    assert out == [
        "0 RECEIVE L1 gear 9", "0 PLACED aaa 1", "0 ALLOC T1 aaa gear 1 L1", "0 PICK P1 T1",
        "1 PLACED bbb 1", "1 ALLOC T2 bbb gear 1 L1", "1 PICK P2 T2",
        "2 PLACED ccc 1", "2 PLACED ddd 1", "2 PLACED eee 1", "2 ALLOC T3 ccc gear 1 L1", "2 ALLOC T4 ddd gear 1 L1",
        "2 ALLOC T5 eee gear 1 L1", "2 PREEMPT P1 T3 T1", "2 PICK P1 T3", "2 PREEMPT P2 T4 T2", "2 PICK P2 T4",
        "5 PICKED P1 T3", "5 PICKED P2 T4", "5 PICK P1 T1", "5 PICK P2 T2", "5 PREEMPT P1 T5 T1", "5 PICK P1 T5",
        "5 SHIP ccc 1 0", "5 SHIP ddd 1 0",
        "8 PICKED P1 T5", "8 PICKED P2 T2", "8 PICK P1 T1", "8 SHIP bbb 1 0", "8 SHIP eee 1 0",
        "11 PICKED P1 T1", "11 SHIP aaa 1 0",
        "END 12", "ORDER aaa SHIPPED 1 1 11 0", "ORDER bbb SHIPPED 1 1 8 0", "ORDER ccc SHIPPED 1 1 5 0",
        "ORDER ddd SHIPPED 1 1 5 0", "ORDER eee SHIPPED 1 1 8 0", "ITEM gear 4 0 0", "PICKER P1 3 11 2",
        "PICKER P2 2 7 1",
    ]


def test_most_remaining_ticks():
    # The same workload with MOST: at tick 2, T3 preempts P2 (2 remaining ticks against 1) and T4 then P1.
    spec = spec_of(pickers=2, pick_ticks=3, features={"preempt": {"victims": "ANY", "choose": "MOST"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=9
        ORDER at=0 name=aaa prio=2 lines=gear:1
        ORDER at=1 name=bbb prio=3 lines=gear:1
        ORDER at=2 name=ccc prio=1 lines=gear:1
        ORDER at=2 name=ddd prio=1 lines=gear:1
        END at=4
    """)
    assert [e for e in out if e.startswith(("2 PREEMPT", "2 PICK"))] == [
        "2 PREEMPT P2 T3 T2", "2 PICK P2 T3", "2 PREEMPT P1 T4 T1", "2 PICK P1 T4"]


def test_priority_2_is_not_preempted_with_low():
    # Victims LOW: T1 of mid (priority 2) is picked to the end; top's T2 waits until P1 is idle at 2.
    spec = spec_of(pickers=1, pick_ticks=2, features={"preempt": {"victims": "LOW", "choose": "MOST"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=4
        ORDER at=0 name=mid prio=2 lines=pin:1
        ORDER at=1 name=top prio=1 lines=pin:1
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 pin 4", "0 PLACED mid 1", "0 ALLOC T1 mid pin 1 L1", "0 PICK P1 T1",
        "1 PLACED top 1", "1 ALLOC T2 top pin 1 L1",
        "2 PICKED P1 T1", "2 PICK P1 T2", "2 SHIP mid 1 0",
        "4 PICKED P1 T2", "4 SHIP top 1 0",
        "END 6", "ORDER mid SHIPPED 1 1 2 0", "ORDER top SHIPPED 1 1 4 0", "ITEM pin 2 0 0", "PICKER P1 2 4 0",
    ]


def test_a_pending_break_stays_pending():
    # Breaks AFTER: the BREAK at 1 finds P1 busy, so the break is pending. T2 of fast preempts P1 at 1; the break
    # stays pending and begins right after P1 finishes T2 at 3, until 5. At 5 P1 is back and takes T1 again.
    spec = spec_of(pickers=1, pick_ticks=2, features={"breaks": {"mode": "AFTER"},
                                                      "preempt": {"victims": "LOW", "choose": "MOST"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=6
        ORDER at=0 name=slow prio=3 lines=nut:1
        BREAK at=1 picker=P1 ticks=2
        ORDER at=1 name=fast prio=1 lines=nut:1
        END at=10
    """)
    assert out == [
        "0 RECEIVE L1 nut 6", "0 PLACED slow 1", "0 ALLOC T1 slow nut 1 L1", "0 PICK P1 T1",
        "1 PLACED fast 1", "1 ALLOC T2 fast nut 1 L1", "1 PREEMPT P1 T2 T1", "1 PICK P1 T2",
        "3 PICKED P1 T2", "3 BREAK P1 2", "3 SHIP fast 1 0",
        "5 BACK P1", "5 PICK P1 T1",
        "7 PICKED P1 T1", "7 SHIP slow 1 0",
        "END 10", "ORDER slow SHIPPED 1 1 7 0", "ORDER fast SHIPPED 1 1 3 0", "ITEM nut 4 0 0",
        "PICKER P1 2 5 2 1",
    ]


def test_preempt_smoke_and_witnesses():
    smoke(["preempt"])
    smoke(["preempt", "cancel", "breaks", "travel", "splitpick", "idlework"], n_specs=10)
    found = witnessed_changes("preempt", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) - found["add"] >= 6, found
