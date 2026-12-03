"""Holds: HOLD and RELEASE commands on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_hold_keeps_tasks_and_a_held_order_can_be_cancelled():
    # KEEP: bbb is held at 1 with T2 waiting. P1 finishes T1 at 2 and passes over T2 (bbb is HELD), so it stays
    # idle. A second HOLD of bbb and a RELEASE of the OPEN aaa fail. bbb is released at 3 and P1 takes T2 at once;
    # bbb was HELD in the tally steps of 1 and 2. ccc is placed and held at 3, never allocated, and cancelled at 4
    # while HELD (held 1, at the tally of 3).
    spec = spec_of(pickers=1, pick_ticks=2, features={"holds": {"tasks": "KEEP"},
                                                      "cancel": {"picking": "STOP", "restock": "NEW"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=6
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=gear:3
        HOLD at=1 name=bbb
        HOLD at=1 name=bbb
        RELEASE at=1 name=aaa
        RELEASE at=3 name=bbb
        ORDER at=3 name=ccc prio=1 lines=gear:1
        HOLD at=3 name=ccc
        CANCEL at=4 name=ccc
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 gear 6", "0 PLACED aaa 2", "0 PLACED bbb 3", "0 ALLOC T1 aaa gear 2 L1",
        "0 ALLOC T2 bbb gear 3 L1", "0 PICK P1 T1",
        "1 HELD bbb", "1 HOLD_FAILED bbb", "1 HOLD_FAILED aaa",
        "2 PICKED P1 T1", "2 SHIP aaa 2 0",
        "3 RELEASED bbb", "3 PLACED ccc 1", "3 HELD ccc", "3 PICK P1 T2",
        "4 CANCELLED ccc",
        "5 PICKED P1 T2", "5 SHIP bbb 3 0",
        "END 7", "ORDER aaa SHIPPED 2 2 2 0 0", "ORDER bbb SHIPPED 3 3 5 0 2", "ORDER ccc CANCELLED 0 1 4 0 1",
        "ITEM gear 1 0 0", "PICKER P1 2 4", "CANCELLED 1 0",
    ]


def test_hold_drops_waiting_tasks():
    # DROP: at 1 aaa is held, T2 (2 units of L2) is dropped and aaa needs 2 again; T1, being picked, is finished at
    # 2 but aaa does not ship while HELD. bbb takes 1 of L2's free units. At 3 aaa is released: it takes L2's last
    # unit (T4) and ships its 2 picked units under PARTIAL. Its wait grows at 3 to 7 (need 1), not while HELD.
    spec = spec_of(pickers=1, pick_ticks=2, ship="PARTIAL", features={"holds": {"tasks": "DROP"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=2
        RECEIVE at=0 item=pin qty=2
        ORDER at=0 name=aaa prio=1 lines=pin:4
        HOLD at=1 name=aaa
        ORDER at=1 name=bbb prio=1 lines=pin:1
        RELEASE at=3 name=aaa
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 pin 2", "0 RECEIVE L2 pin 2", "0 PLACED aaa 4", "0 ALLOC T1 aaa pin 2 L1",
        "0 ALLOC T2 aaa pin 2 L2", "0 PICK P1 T1",
        "1 HELD aaa", "1 PLACED bbb 1", "1 ALLOC T3 bbb pin 1 L2",
        "2 PICKED P1 T1", "2 PICK P1 T3",
        "3 RELEASED aaa", "3 ALLOC T4 aaa pin 1 L2", "3 SHIP aaa 2 2",
        "4 PICKED P1 T3", "4 PICK P1 T4", "4 SHIP bbb 1 0",
        "6 PICKED P1 T4", "6 SHIP aaa 1 1",
        "END 8", "ORDER aaa OPEN 3 4 - 5 2", "ORDER bbb SHIPPED 1 1 4 0 0", "ITEM pin 0 0 1", "PICKER P1 3 6",
    ]


def test_task_given_back_by_a_break_waits_for_the_release():
    # aaa is held at 1 while P1 picks T1; the break (NOW) then gives T1 back to the task queue. P1 is back at 2 and
    # passes over T1 (aaa is HELD) to take T2. aaa is released at 3; P1 takes T1 at 5, after T2.
    spec = spec_of(pickers=1, pick_ticks=3, features={"holds": {"tasks": "DROP"}, "breaks": {"mode": "NOW"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=5
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=gear:1
        HOLD at=1 name=aaa
        BREAK at=1 picker=P1 ticks=1
        RELEASE at=3 name=aaa
        END at=10
    """)
    assert out == [
        "0 RECEIVE L1 gear 5", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa gear 2 L1",
        "0 ALLOC T2 bbb gear 1 L1", "0 PICK P1 T1",
        "1 HELD aaa", "1 BREAK P1 1",
        "2 BACK P1", "2 PICK P1 T2",
        "3 RELEASED aaa",
        "5 PICKED P1 T2", "5 PICK P1 T1", "5 SHIP bbb 1 0",
        "8 PICKED P1 T1", "8 SHIP aaa 2 0",
        "END 10", "ORDER aaa SHIPPED 2 2 8 0 2", "ORDER bbb SHIPPED 1 1 5 0 0", "ITEM gear 2 0 0",
        "PICKER P1 2 7 1",
    ]


def test_holds_smoke_and_witnesses():
    smoke(["holds", "cancel", "amend", "rush", "due", "breaks"])
    found = witnessed_changes("holds")
    assert found.get("add", 0) >= 7, found
    tasks = sum(v for k, v in found.items() if k.startswith("The waiting tasks of an order that is put on hold"))
    assert tasks >= 6, found
