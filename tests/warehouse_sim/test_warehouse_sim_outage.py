"""Outage on hand-derived workloads: HOLD and HANDBACK, the three ways of a second OUTAGE, waves, breaks and the
report line."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_outage_hold_and_later():
    # The outage of 1 begins at 1 and ends at 4. The OUTAGE at 2 ends at 3, not later: DOWN 4 again. The one at 3
    # moves the end to 6. P1 keeps T1 with 1 tick left from 2 to 5 (4 stood) and finishes it at 6, right after UP.
    # bbb is allocated at 6. Down at the tally steps of 1 to 5.
    spec = spec_of(pickers=1, pick_ticks=2, features={"outage": {"again": "LATER", "busy": "HOLD"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=1 name=bbb prio=1 lines=bolt:1
        OUTAGE at=1 ticks=3
        OUTAGE at=2 ticks=1
        OUTAGE at=3 ticks=3
        END at=10
    """) == [
        "0 RECEIVE L1 bolt 5", "0 PLACED aaa 2", "0 ALLOC T1 aaa bolt 2 L1", "0 PICK P1 T1",
        "1 PLACED bbb 1", "1 DOWN 4",
        "2 DOWN 4",
        "3 DOWN 6",
        "6 UP", "6 PICKED P1 T1", "6 ALLOC T2 bbb bolt 1 L1", "6 PICK P1 T2", "6 SHIP aaa 2 0",
        "8 PICKED P1 T2", "8 SHIP bbb 1 0",
        "END 10", "ORDER aaa SHIPPED 2 2 6 0", "ORDER bbb SHIPPED 1 1 8 5", "ITEM bolt 2 0 0", "PICKER P1 2 8",
        "OUTAGES 1 5 4 0",
    ]


def test_outage_handback_with_a_pending_break_and_fail():
    # At 1, P2's break is pending (AFTER). The outage hands T1 and T2 back; P2 then begins its break (back at 3).
    # The OUTAGE at 2 fails. At 3 the outage ends first, then P2 comes back, and both pickers take their tasks
    # again, which they finish at 5.
    spec = spec_of(pickers=2, pick_ticks=2, features={"breaks": {"mode": "AFTER"},
                                                      "outage": {"again": "FAIL", "busy": "HANDBACK"}})
    assert run(spec, """
        RECEIVE at=0 item=gear qty=6
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=2 lines=gear:1
        BREAK at=1 picker=P2 ticks=2
        OUTAGE at=1 ticks=2
        OUTAGE at=2 ticks=5
        END at=8
    """) == [
        "0 RECEIVE L1 gear 6", "0 PLACED aaa 2", "0 PLACED bbb 1", "0 ALLOC T1 aaa gear 2 L1",
        "0 ALLOC T2 bbb gear 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 DOWN 3", "1 BREAK P2 2",
        "2 OUTAGE_FAILED 3",
        "3 UP", "3 BACK P2", "3 PICK P1 T1", "3 PICK P2 T2",
        "5 PICKED P1 T1", "5 PICKED P2 T2", "5 SHIP aaa 2 0", "5 SHIP bbb 1 0",
        "END 8", "ORDER aaa SHIPPED 2 2 5 0", "ORDER bbb SHIPPED 1 1 5 0", "ITEM gear 3 0 0",
        "PICKER P1 1 3 0", "PICKER P2 1 3 2", "OUTAGES 1 2 0 2",
    ]


def test_outage_add_skips_the_wave_tick():
    # Waves every 3 ticks. The two OUTAGE commands at 2 give the ends 3, then 3 + 1 = 4, so the allocation step of
    # the wave tick 3 does not take place: bbb waits for the wave of tick 6. With the picking step first, T2 is
    # created after the picking step of 6.
    spec = spec_of(pickers=1, pick_first=True, features={"waves": {"period": 3, "mode": "ALL", "size": 2},
                                                         "outage": {"again": "ADD", "busy": "HOLD"}})
    assert run(spec, """
        RECEIVE at=0 item=pin qty=4
        ORDER at=0 name=aaa prio=1 lines=pin:1
        OUTAGE at=2 ticks=1
        OUTAGE at=2 ticks=1
        ORDER at=2 name=bbb prio=1 lines=pin:1
        END at=7
    """) == [
        "0 RECEIVE L1 pin 4", "0 PLACED aaa 1", "0 WAVE 1 aaa", "0 ALLOC T1 aaa pin 1 L1",
        "1 PICK P1 T1",
        "2 PICKED P1 T1", "2 DOWN 3", "2 DOWN 4", "2 PLACED bbb 1", "2 SHIP aaa 1 0",
        "4 UP",
        "6 WAVE 2 bbb", "6 ALLOC T2 bbb pin 1 L1",
        "END 7", "ORDER aaa SHIPPED 1 1 2 0 1", "ORDER bbb OPEN 0 1 - 4 2", "ITEM pin 3 1 0", "PICKER P1 1 1",
        "OUTAGES 1 2 0 0",
    ]


def test_outage_handback_puts_the_whole_batch_back():
    # P1 picks T1 and T2 as one batch. The outage at 1 hands the batch back: both tasks wait again. At 2, after UP,
    # P1 takes them again as a batch (T2 joins twice) and finishes both at 4.
    spec = spec_of(pickers=1, pick_ticks=2, features={"batching": {"by": "LOT", "max": 6, "extra": "NONE"},
                                                      "outage": {"again": "LATER", "busy": "HANDBACK"}})
    assert run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:2
        OUTAGE at=1 ticks=1
        END at=6
    """) == [
        "0 RECEIVE L1 bolt 6", "0 PLACED aaa 2", "0 PLACED bbb 2", "0 ALLOC T1 aaa bolt 2 L1",
        "0 ALLOC T2 bbb bolt 2 L1", "0 PICK P1 T1", "0 PICK P1 T2",
        "1 DOWN 2",
        "2 UP", "2 PICK P1 T1", "2 PICK P1 T2",
        "4 PICKED P1 T1", "4 PICKED P1 T2", "4 SHIP aaa 2 0", "4 SHIP bbb 2 0",
        "END 6", "ORDER aaa SHIPPED 2 2 4 0", "ORDER bbb SHIPPED 2 2 4 0", "ITEM bolt 2 0 0", "PICKER P1 2 3 2",
        "OUTAGES 1 1 0 1",
    ]


def test_outage_smoke_and_witnesses():
    smoke(["outage", "breaks", "shifts", "batching", "putaway", "idlework", "preempt", "waves", "reorder"],
          n_specs=12, n_workloads=12)
    found = witnessed_changes("outage")
    assert found.get("add", 0) >= 8, found
    assert len(found) == 3 and min(found.values()) >= 5, found
