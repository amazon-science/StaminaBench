"""Fatigue on hand-derived workloads."""

from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

FIVE = """
    RECEIVE at=0 item=bolt qty=20
    ORDER at=0 name=aaa prio=1 lines=bolt:1
    ORDER at=0 name=bbb prio=1 lines=bolt:1
    ORDER at=0 name=ccc prio=1 lines=bolt:1
    ORDER at=0 name=ddd prio=1 lines=bolt:1
    ORDER at=0 name=eee prio=1 lines=bolt:1
    END at=14
"""
START = ["0 RECEIVE L1 bolt 20", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 PLACED ddd 1",
         "0 PLACED eee 1", "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1",
         "0 ALLOC T4 ddd bolt 1 L1", "0 ALLOC T5 eee bolt 1 L1", "0 PICK P1 T1",
         "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0", "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP bbb 1 0",
         "3 PICKED P1 T3", "3 TIRED P1", "3 PICK P1 T4", "3 SHIP ccc 1 0"]


def test_one_more_tick_when_tired():
    # The third task makes P1 tired at 3: T4 and T5 take 2 ticks each. Idle in the tally steps of 7 and 8: rested at 8.
    out = run(spec_of(pickers=1, features={"fatigue": {"tasks": 3, "rest": 2, "mode": "ONE"}}), FIVE)
    assert out == START + [
        "5 PICKED P1 T4", "5 PICK P1 T5", "5 SHIP ddd 1 0", "7 PICKED P1 T5", "7 SHIP eee 1 0", "8 RESTED P1",
        "END 14", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 2 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ORDER ddd SHIPPED 1 1 5 0", "ORDER eee SHIPPED 1 1 7 0", "ITEM bolt 15 0 0", "PICKER P1 5 7 1",
    ]


def test_growing_ticks_when_tired():
    # GROW: T4 begins with a count of 3, 1 more tick (2); T5 with a count of 4, 2 more (3 ticks, done at 8).
    out = run(spec_of(pickers=1, features={"fatigue": {"tasks": 3, "rest": 2, "mode": "GROW"}}), FIVE)
    assert out == START + [
        "5 PICKED P1 T4", "5 PICK P1 T5", "5 SHIP ddd 1 0", "8 PICKED P1 T5", "8 SHIP eee 1 0", "9 RESTED P1",
        "END 14", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 2 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ORDER ddd SHIPPED 1 1 5 0", "ORDER eee SHIPPED 1 1 8 0", "ITEM bolt 15 0 0", "PICKER P1 5 8 1",
    ]


def test_rested_by_a_break():
    # Tired at 3, P1 goes on a 1-tick break; it comes back at 4 and is rested (RESTED after BACK), so T4 takes 1 tick.
    spec = spec_of(pickers=1, features={"breaks": {"mode": "NOW"}, "fatigue": {"tasks": 3, "rest": 4, "mode": "ONE"}})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=20
        ORDER at=0 name=aaa prio=1 lines=bolt:1
        ORDER at=0 name=bbb prio=1 lines=bolt:1
        ORDER at=0 name=ccc prio=1 lines=bolt:1
        ORDER at=0 name=ddd prio=1 lines=bolt:1
        BREAK at=3 picker=P1 ticks=1
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 bolt 20", "0 PLACED aaa 1", "0 PLACED bbb 1", "0 PLACED ccc 1", "0 PLACED ddd 1",
        "0 ALLOC T1 aaa bolt 1 L1", "0 ALLOC T2 bbb bolt 1 L1", "0 ALLOC T3 ccc bolt 1 L1",
        "0 ALLOC T4 ddd bolt 1 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP aaa 1 0", "2 PICKED P1 T2", "2 PICK P1 T3", "2 SHIP bbb 1 0",
        "3 PICKED P1 T3", "3 TIRED P1", "3 BREAK P1 1", "3 SHIP ccc 1 0",
        "4 BACK P1", "4 RESTED P1", "4 PICK P1 T4", "5 PICKED P1 T4", "5 SHIP ddd 1 0",
        "END 8", "ORDER aaa SHIPPED 1 1 1 0", "ORDER bbb SHIPPED 1 1 2 0", "ORDER ccc SHIPPED 1 1 3 0",
        "ORDER ddd SHIPPED 1 1 5 0", "ITEM bolt 16 0 0", "PICKER P1 4 4 1 1",
    ]


def test_fatigue_smoke_and_witnesses():
    smoke(["fatigue", "shifts", "breaks", "batching"], n_specs=10, n_workloads=10)
    found = witnessed_changes("fatigue")
    assert found.get("add", 0) >= 7, found
    assert found.get("The extra ticks of a tired picker", 0) + found.get("A tired picker", 0) >= 5, found
