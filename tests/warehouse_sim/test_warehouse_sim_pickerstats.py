"""Picker statistics: the PICKS lines of the report, derived by hand from the text of the section Picker
statistics."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def picks(out):
    return [line for line in out if line.startswith("PICKS ")]


def test_picker_statistics_idle_runs_and_orders():
    # At 0, P1 begins T1 (aaa, 2 units) and P2 T2 (bbb, 1 unit); both finish at 1. At 2, P1 begins T3 (ccc, 3 units)
    # and finishes it at 3. Tally steps 0..5: P1 is BUSY at 0 and 2 and IDLE at 1, 3, 4, 5 (idle 4, longest idle
    # run 3); P2 is BUSY at 0 and IDLE at 1..5 (idle 5, run 5).
    spec = spec_of(pickers=2, features={"pickerstats": {"count": "ORDERS", "run": "IDLE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=6
        ORDER at=0 name=aaa prio=1 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=2 name=ccc prio=1 lines=bolt:3
        END at=6
    """)
    assert picks(out) == ["PICKS P1 2 5 2 4 3", "PICKS P2 1 1 1 5 5"]


def test_picker_statistics_items_busy_runs_and_a_break():
    # At 0, P1 begins T1 (aaa, 2 gears) and P2 T2 (bbb, 1 nut), 2 ticks each. At 1, P1 goes on a break at once and
    # T1 waits again; P2 finishes T2 at 2 and begins T1, which it finishes at 4. P1 comes back at 3 and begins T3
    # (bbb, 1 gear), finished at 5. P1: begun 2 (T1, T3), units 1, items 1 (gear); tally steps BUSY at 0, AWAY at 1
    # and 2, BUSY at 3 and 4, IDLE at 5 and 6: idle 2, longest busy run 2. P2: begun 2, units 1 + 2 = 3, items 2
    # (nut, gear); BUSY at 0..3, IDLE at 4..6: idle 3, longest busy run 4.
    spec = spec_of(pickers=2, pick_ticks=2, features={"breaks": {"mode": "NOW"},
                                                      "pickerstats": {"count": "ITEMS", "run": "BUSY"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=3
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=gear:2
        ORDER at=0 name=bbb prio=1 lines=nut:1,gear:1
        BREAK at=1 picker=P1 ticks=2
        END at=7
    """)
    assert picks(out) == ["PICKS P1 2 1 1 2 2", "PICKS P2 2 3 2 3 4"]


def test_picker_statistics_with_a_batch():
    # P1 takes T1 (2 bolts) and T2 of the same order (2 nuts) joins its batch: two PICK events, and with one extra
    # tick the batch ends at 2 with two PICKED events. begun 2, units 4, orders 1; BUSY at 0 and 1, IDLE at 2, 3, 4.
    spec = spec_of(pickers=1, features={"batching": {"by": "ORDER", "max": 6, "extra": "TICK"},
                                        "pickerstats": {"count": "ORDERS", "run": "IDLE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:2,nut:2
        END at=5
    """)
    assert "2 PICKED P1 T2" in out
    assert picks(out) == ["PICKS P1 2 4 1 3 3"]


def test_a_task_dropped_by_a_late_close_in_the_tally_step():
    # P1 begins T1 (aaa, due 1) at 0 for 3 ticks. In the tally step of 1, the states are counted first, with the busy
    # ticks: P1 is BUSY. Then aaa is late and closes, and T1 is dropped: P1 is IDLE from then on. Tally steps: BUSY at
    # 0 and 1, IDLE at 2, 3: begun 1, units 0, orders 0, idle 2, longest busy run 2.
    spec = spec_of(pickers=1, pick_ticks=3, features={"due": {"late": "CLOSE"},
                                                      "pickerstats": {"count": "ORDERS", "run": "BUSY"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=2
        ORDER at=0 name=aaa prio=1 lines=bolt:2 due=1
        END at=4
    """)
    assert "1 CLOSED aaa" in out and "PICKER P1 0 2" in out
    assert picks(out) == ["PICKS P1 1 0 0 2 2"]


def test_pickerstats_smoke_and_witnesses():
    smoke(["pickerstats", "cancel", "expiry", "breaks", "batching", "preempt", "shifts", "putaway", "idlework", "due"])
    found = witnessed_changes("pickerstats")
    assert found.get("add", 0) >= 8, found
    for key in ("The `PICKS` lines", "The longest field of the `PICKS` lines is"):
        assert found.get(key, 0) >= 7, (key, found)
