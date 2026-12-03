"""Sweeps on hand-derived workloads: idle pickers sweep, find lost units and stop early."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_sweep_finds_a_unit_for_the_fullest_lot():
    # P1 finishes T1 at 1 and is idle at the end of the picking steps of 1 and 2: idle count 2, so it sweeps at 2,
    # until 4. At 3 bbb's tasks wait. At 4 the sweep ends: the last finished task was of bolt, whose lots hold 2 (L1)
    # and 5 (L2) units on hand, so L2 gets the unit. P1 then picks T2 and T3; idle again at 6 and 7, it sweeps at 7
    # and the run ends before the sweep does. Busy in the tally steps 0, 4 and 5.
    spec = spec_of(pickers=1, features={"idlework": {"after": 2, "ticks": 2, "find": "MOST", "stop": "FINISH"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=3
        RECEIVE at=0 item=bolt qty=5
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=3 name=bbb prio=1 lines=bolt:6
        END at=9
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 RECEIVE L2 bolt 5", "0 PLACED aaa 1", "0 ALLOC T1 aaa bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 1 0",
        "2 SWEEP P1",
        "3 PLACED bbb 6", "3 ALLOC T2 bbb bolt 2 L1", "3 ALLOC T3 bbb bolt 4 L2",
        "4 SWEPT P1", "4 FOUND P1 L2", "4 PICK P1 T2",
        "5 PICKED P1 T2", "5 PICK P1 T3",
        "6 PICKED P1 T3", "6 SHIP bbb 6 0",
        "7 SWEEP P1",
        "END 9", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 6 6 6 0", "ITEM bolt 2 0 0", "PICKER P1 3 3 2",
    ]


def test_sweep_stops_when_a_task_waits():
    # P1 has no task at 0 and 1 and sweeps at 1, for 3 ticks. At 3 the allocation step creates T1, so at the start
    # of the picking step the sweep ends early and P1 takes T1. It sweeps again at 5. Nothing is found (NONE).
    spec = spec_of(pickers=1, features={"idlework": {"after": 2, "ticks": 3, "find": "NONE", "stop": "STOP"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=4
        ORDER at=3 name=aaa prio=1 lines=nut:1
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 nut 4", "1 SWEEP P1",
        "3 PLACED aaa 1", "3 ALLOC T1 aaa nut 1 L1", "3 SWEPT P1", "3 PICK P1 T1",
        "4 PICKED P1 T1", "4 SHIP aaa 1 0",
        "5 SWEEP P1",
        "END 8", "ORDER aaa SHIPPED 1 1 4 0", "ITEM nut 3 0 0", "PICKER P1 1 1 2",
    ]


def test_a_sweep_lasts_its_ticks_with_finish():
    # FINISH: the same workload; the sweep of 1 ends at 4, so T1 waits until then.
    spec = spec_of(pickers=1, features={"idlework": {"after": 2, "ticks": 3, "find": "NONE", "stop": "FINISH"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=4
        ORDER at=3 name=aaa prio=1 lines=nut:1
        END at=8
    """)
    assert out[:7] == ["0 RECEIVE L1 nut 4", "1 SWEEP P1", "3 PLACED aaa 1", "3 ALLOC T1 aaa nut 1 L1",
                       "4 SWEPT P1", "4 PICK P1 T1", "5 PICKED P1 T1"]


def test_a_break_ends_the_sweep_first():
    # P1 sweeps at 2 (until 5). The BREAK at 4 first ends the sweep (it finds a unit of cog for L1, its only lot),
    # then P1, idle, begins its break, back at 5; idle at the end of the picking steps of 5 and 6, it sweeps at 6.
    spec = spec_of(pickers=1, features={"breaks": {"mode": "NOW"},
                                        "idlework": {"after": 2, "ticks": 3, "find": "MOST", "stop": "FINISH"}})
    out = run(spec, """
        RECEIVE at=0 item=cog qty=2
        ORDER at=0 name=aaa prio=1 lines=cog:1
        BREAK at=4 picker=P1 ticks=1
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 cog 2", "0 PLACED aaa 1", "0 ALLOC T1 aaa cog 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 SHIP aaa 1 0", "2 SWEEP P1",
        "4 SWEPT P1", "4 FOUND P1 L1", "4 BREAK P1 1", "5 BACK P1", "6 SWEEP P1",
        "END 8", "ORDER aaa SHIPPED 1 1 1 0", "ITEM cog 2 0 0", "PICKER P1 1 1 1 2",
    ]


def test_idlework_smoke_and_witnesses():
    smoke(["idlework"])
    smoke(["idlework", "cancel", "expiry", "breaks", "preempt", "pickorder", "travel", "splitpick"], n_specs=10)
    found = witnessed_changes("idlework", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) - found["add"] >= 18, found
