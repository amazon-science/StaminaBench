"""Cancellations with Shifts, Breaks, Batching and Fatigue on hand-derived workloads: a task that a picker hands back
at the end of its shift, the give-back of the units of a cancelled order before a pending break or the end of a
shift, and the rest of a picker that comes back from a break and goes off duty in one step."""

from warehouse_sim_helpers import run, spec_of

CANCEL_FINISH = {"picking": "FINISH", "restock": "NEW"}


def shifts(busy):
    return {"length": 6, "gap": 2, "stagger": 0, "busy": busy}


def test_a_handed_back_task_of_a_cancelled_order_is_picked_again():
    # foo is cancelled at 5 while T1 is being picked (FINISH). The shift ends at 6: P1 hands T1 back, and T1 waits
    # like any other task (Shifts). P1 comes back at 8, picks T1 again for 3 ticks, and at 11 the line gives its 4
    # picked units back as the new lot L2.
    spec = spec_of(pickers=1, pick_ticks=3, features={"cancel": CANCEL_FINISH, "shifts": shifts("HANDBACK")})
    out = run(spec, """
        RECEIVE at=4 item=bolt qty=4
        ORDER at=4 name=foo prio=1 lines=bolt:4
        CANCEL at=5 name=foo
        END at=14
    """)
    assert out == [
        "4 RECEIVE L1 bolt 4", "4 PLACED foo 4", "4 ALLOC T1 foo bolt 4 L1", "4 PICK P1 T1",
        "5 CANCELLED foo", "6 OFF P1", "8 ON P1", "8 PICK P1 T1", "11 PICKED P1 T1", "11 RESTOCK L2 bolt 4",
        "END 14", "ORDER foo CANCELLED 0 4 5 0", "ITEM bolt 4 0 0", "PICKER P1 1 5 2", "CANCELLED 1 4",
    ]


def test_the_pending_break_comes_after_the_give_back_of_the_last_task_of_a_batch():
    # T2 joins T1 (same order foo). The BREAK at 1 is pending, and foo is cancelled at 1 (FINISH). At 2: PICKED T1
    # and its give-back, PICKED T2 and its give-back, and only then the break (Batching, Breaks).
    spec = spec_of(pickers=1, pick_ticks=2, features={
        "cancel": CANCEL_FINISH, "breaks": {"mode": "AFTER"}, "batching": {"by": "ORDER", "max": 6, "extra": "NONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        RECEIVE at=0 item=nut qty=5
        ORDER at=0 name=foo prio=1 lines=bolt:2,nut:1
        BREAK at=1 picker=P1 ticks=2
        CANCEL at=1 name=foo
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 bolt 5", "0 RECEIVE L2 nut 5", "0 PLACED foo 3", "0 ALLOC T1 foo bolt 2 L1",
        "0 ALLOC T2 foo nut 1 L2", "0 PICK P1 T1", "0 PICK P1 T2",
        "1 CANCELLED foo",
        "2 PICKED P1 T1", "2 RESTOCK L3 bolt 2", "2 PICKED P1 T2", "2 RESTOCK L4 nut 1", "2 BREAK P1 2",
        "4 BACK P1",
        "END 6", "ORDER foo CANCELLED 0 3 1 0", "ITEM bolt 5 0 0", "ITEM nut 5 0 0", "PICKER P1 2 2 2 1",
        "CANCELLED 1 3",
    ]


def test_going_off_duty_comes_after_the_give_back():
    # Shifts FINISH. The shift ends at 6 while P1 picks T1 of the cancelled foo: at 7 PICKED, then the give-back,
    # then OFF (Shifts). P1 comes back at 9.
    spec = spec_of(pickers=1, pick_ticks=3, features={"cancel": CANCEL_FINISH, "shifts": shifts("FINISH")})
    out = run(spec, """
        RECEIVE at=4 item=bolt qty=4
        ORDER at=4 name=foo prio=1 lines=bolt:4
        CANCEL at=5 name=foo
        END at=12
    """)
    assert out == [
        "4 RECEIVE L1 bolt 4", "4 PLACED foo 4", "4 ALLOC T1 foo bolt 4 L1", "4 PICK P1 T1",
        "5 CANCELLED foo", "7 PICKED P1 T1", "7 RESTOCK L2 bolt 4", "7 OFF P1", "9 ON P1",
        "END 12", "ORDER foo CANCELLED 0 4 5 0", "ITEM bolt 4 0 0", "PICKER P1 1 3 2", "CANCELLED 1 4",
    ]


def test_a_picker_that_comes_back_and_goes_off_duty_in_one_step_is_rested():
    # P1 is tired at 3 and goes on a break from 4 to 6. At 6 it comes back (BACK), its shift ends, so it goes off
    # duty (OFF), and it is rested although it is OFF at the fatigue point (Fatigue). At 8 it comes on duty, not
    # tired, so no event.
    spec = spec_of(pickers=1, features={"breaks": {"mode": "AFTER"}, "shifts": shifts("FINISH"),
                                        "fatigue": {"tasks": 3, "rest": 4, "mode": "ONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:1
        BREAK at=4 picker=P1 ticks=2
        END at=12
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 ALLOC T1 aaa bolt 1 L1",
        "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0", "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP bbb 1 0",
        "3 PICKED P1 T3", "3 TIRED P1", "3 SHIP ccc 1 0", "4 BREAK P1 2",
        "6 BACK P1", "6 OFF P1", "6 RESTED P1", "8 ON P1",
        "END 12", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 2 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ITEM bolt 6 0 0", "PICKER P1 3 3 2 2 1",
    ]
