"""Shifts on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def shifts(busy, length=6, gap=2, stagger=0):
    return {"length": length, "gap": gap, "stagger": stagger, "busy": busy}


def test_busy_picker_finishes_its_task_then_goes_off_duty():
    # P1's shift ends at 6 while it picks T2 (begun at 5, 2 ticks): with FINISH it goes off right after PICKED at 7
    # and comes back at 7 + 2 = 9, when it takes T3. Off ticks: tally steps of 7 and 8.
    spec = spec_of(pickers=1, pick_ticks=2, features={"shifts": shifts("FINISH")})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=9
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=5 name=bbb prio=1 lines=bolt:1
        ORDER at=6 name=ccc prio=1 lines=bolt:1
        END at=12
    """)
    assert out == [
        "0 RECEIVE L1 bolt 9", "0 PLACED aaa 1", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "2 PICKED P1 T1", "2 SHIP aaa 1 0",
        "5 PLACED bbb 1", "5 ALLOC T2 bbb bolt 1 L1", "5 PICK P1 T2",
        "6 PLACED ccc 1", "6 ALLOC T3 ccc bolt 1 L1",
        "7 PICKED P1 T2", "7 OFF P1", "7 SHIP bbb 1 0",
        "9 ON P1", "9 PICK P1 T3",
        "11 PICKED P1 T3", "11 SHIP ccc 1 0",
        "END 12", "ORDER aaa SHIPPED 1 1 2 0", "ORDER bbb SHIPPED 1 1 7 0", "ORDER ccc SHIPPED 1 1 11 0",
        "ITEM bolt 6 0 0", "PICKER P1 3 6 2",
    ]


def test_handback_and_stagger():
    # Stagger 1: P1's first shift ends at 6, P2's at 7. Each hands its task back and goes off for 2 ticks; P1 takes
    # T1 again at 8 (3 ticks, done at 11), P2 takes T2 again at 9 (done at 12, the end).
    spec = spec_of(pickers=2, pick_ticks=3, features={"shifts": shifts("HANDBACK", stagger=1)})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=9
        ORDER at=4 name=aaa prio=1 lines=gear:2
        ORDER at=5 name=bbb prio=1 lines=gear:1
        END at=12
    """)
    assert out == [
        "0 RECEIVE L1 gear 9", "4 PLACED aaa 2", "4 ALLOC T1 aaa gear 2 L1", "4 PICK P1 T1",
        "5 PLACED bbb 1", "5 ALLOC T2 bbb gear 1 L1", "5 PICK P2 T2",
        "6 OFF P1", "7 OFF P2", "8 ON P1", "8 PICK P1 T1", "9 ON P2", "9 PICK P2 T2",
        "11 PICKED P1 T1", "11 SHIP aaa 2 0",
        "END 12", "ORDER aaa SHIPPED 2 2 11 0", "ORDER bbb OPEN 0 1 - 0", "ITEM gear 7 1 0",
        "PICKER P1 1 5 2", "PICKER P2 0 5 2",
    ]


def test_breaks_meet_shifts():
    # The shift ends at 6 while P1 is away (5 to 7): it goes off right after BACK at 7, until 10. The BREAK at 8
    # names the OFF picker: the off-duty stretch ends without ON and a new shift begins at 8, ending at 14.
    spec = spec_of(pickers=1, features={"breaks": {"mode": "AFTER"}, "shifts": shifts("FINISH", gap=3)})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=5
        BREAK at=5 picker=P1 ticks=2
        BREAK at=8 picker=P1 ticks=1
        ORDER at=9 name=aaa prio=2 lines=pin:2
        END at=16
    """)
    assert out == [
        "0 RECEIVE L1 pin 5", "5 BREAK P1 2", "7 BACK P1", "7 OFF P1", "8 BREAK P1 1", "9 BACK P1",
        "9 PLACED aaa 2", "9 ALLOC T1 aaa pin 2 L1", "9 PICK P1 T1", "10 PICKED P1 T1", "10 SHIP aaa 2 0",
        "14 OFF P1",
        "END 16", "ORDER aaa SHIPPED 2 2 10 0", "ITEM pin 3 0 0", "PICKER P1 1 1 3 3",
    ]


def test_handback_with_a_pending_break():
    # The BREAK at 5 is pending (AFTER). At the shift end (6) P1 hands T1 back and begins the break instead; it goes
    # off right after BACK at 8, comes on at 10 and picks T1 again (3 ticks).
    spec = spec_of(pickers=1, pick_ticks=3, features={"breaks": {"mode": "AFTER"}, "shifts": shifts("HANDBACK")})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=5
        ORDER at=4 name=aaa prio=1 lines=cog:1
        BREAK at=5 picker=P1 ticks=2
        END at=14
    """)
    assert out == [
        "0 RECEIVE L1 cog 5", "4 PLACED aaa 1", "4 ALLOC T1 aaa cog 1 L1", "4 PICK P1 T1",
        "6 BREAK P1 2", "8 BACK P1", "8 OFF P1", "10 ON P1", "10 PICK P1 T1",
        "13 PICKED P1 T1", "13 SHIP aaa 1 0",
        "END 14", "ORDER aaa SHIPPED 1 1 13 0", "ITEM cog 4 0 0", "PICKER P1 1 5 2 2",
    ]


def test_shifts_smoke_and_witnesses():
    smoke(["shifts", "breaks", "cancel", "batching", "fatigue"], n_specs=10, n_workloads=10)
    found = witnessed_changes("shifts")
    assert found.get("add", 0) >= 7, found
    # With 1 pick tick (a quarter of the specs) no picker is busy at the point of the shifts, so the busy rule shows
    # only once a feature lengthens the picks; changes.py then drops the change.
    assert found.get("A busy picker whose shift ends", 0) >= 4, found
