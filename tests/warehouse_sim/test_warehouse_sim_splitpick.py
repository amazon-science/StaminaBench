"""Split tasks on hand-derived workloads: a large take becomes several pieces, which can ship together."""

from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from warehouse_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RECEIVE at=0 item=bolt qty=9
    ORDER at=0 name=aaa prio=1 lines=bolt:5
    END at=6
"""
# max 2, FULL: the take of 5 makes n = ⌈5 / 2⌉ = 3 pieces of 2, 2 and 1 units. P1 and P2 pick T1 and T2 at 0; at 1
# P1 takes T3.
HEAD = ["0 RECEIVE L1 bolt 9", "0 PLACED aaa 5", "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 aaa bolt 2 L1",
        "0 ALLOC T3 aaa bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2", "1 PICKED P1 T1", "1 PICKED P2 T2",
        "1 PICK P1 T3"]


def test_full_pieces_ship_apart():
    # PARTIAL shipping, APART: the 4 picked units ship at 1, the last one at 2.
    spec = spec_of(ship="PARTIAL", features={"splitpick": {"max": 2, "mode": "FULL", "ship": "APART"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "1 SHIP aaa 4 1", "2 PICKED P1 T3", "2 SHIP aaa 1 0",
        "END 6", "ORDER aaa SHIPPED 5 5 2 0", "ITEM bolt 4 0 0", "PICKER P1 2 2", "PICKER P2 1 1", "SPLIT 1 3"]


def test_pieces_ship_together():
    # TOGETHER: at 1, T3 is being picked, so the picked units of T1 and T2 are held back and aaa does not ship.
    spec = spec_of(ship="PARTIAL", features={"splitpick": {"max": 2, "mode": "FULL", "ship": "TOGETHER"}})
    assert run(spec, WORKLOAD) == HEAD + [
        "2 PICKED P1 T3", "2 SHIP aaa 5 0",
        "END 6", "ORDER aaa SHIPPED 5 5 2 0", "ITEM bolt 4 0 0", "PICKER P1 2 2", "PICKER P2 1 1", "SPLIT 1 3"]


def test_even_pieces_over_two_lines():
    # max 3, EVEN: the gear take of 7 makes n = 3 pieces of ⌊7 / 3⌋ = 2 units, the first 7 mod 3 = 1 of them with 3;
    # the nut take of 4 makes 2 pieces of 2. One picker takes them in task order, one per tick.
    spec = spec_of(pickers=1, features={"splitpick": {"max": 3, "mode": "EVEN", "ship": "APART"}})
    out = run(spec, """
        RECEIVE at=0 item=gear qty=7
        RECEIVE at=0 item=nut qty=6
        ORDER at=0 name=aaa prio=1 lines=gear:7,nut:4
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 gear 7", "0 RECEIVE L2 nut 6", "0 PLACED aaa 11", "0 ALLOC T1 aaa gear 3 L1",
        "0 ALLOC T2 aaa gear 2 L1", "0 ALLOC T3 aaa gear 2 L1", "0 ALLOC T4 aaa nut 2 L2", "0 ALLOC T5 aaa nut 2 L2",
        "0 PICK P1 T1", "1 PICKED P1 T1", "1 PICK P1 T2", "2 PICKED P1 T2", "2 PICK P1 T3", "3 PICKED P1 T3",
        "3 PICK P1 T4", "4 PICKED P1 T4", "4 PICK P1 T5", "5 PICKED P1 T5", "5 SHIP aaa 11 0",
        "END 8", "ORDER aaa SHIPPED 11 11 5 0", "ITEM gear 0 0 0", "ITEM nut 2 0 0", "PICKER P1 5 5", "SPLIT 2 5",
    ]


def test_a_dropped_piece_does_not_hold_the_others():
    # L1 expires at 2 (DROP): its waiting piece T3 is dropped and its 2 free units are scrapped. The line needs 2
    # units again and takes them from L2 as one task, T4 (not more than max). T1 and T2 are picked and no piece of
    # their take waits or is being picked any more, so their 4 units ship at 2; T4's at 3.
    spec = spec_of(pickers=1, ship="PARTIAL", features={"expiry": {"waiting": "DROP"},
                                                        "splitpick": {"max": 2, "mode": "FULL", "ship": "TOGETHER"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=6 exp=2
        RECEIVE at=0 item=pin qty=5
        ORDER at=0 name=aaa prio=1 lines=pin:6
        END at=6
    """)
    assert out == [
        "0 RECEIVE L1 pin 6", "0 RECEIVE L2 pin 5", "0 PLACED aaa 6", "0 ALLOC T1 aaa pin 2 L1",
        "0 ALLOC T2 aaa pin 2 L1", "0 ALLOC T3 aaa pin 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2",
        "2 PICKED P1 T2", "2 EXPIRE L1 2", "2 ALLOC T4 aaa pin 2 L2", "2 PICK P1 T4", "2 SHIP aaa 4 2",
        "3 PICKED P1 T4", "3 SHIP aaa 2 0",
        "END 6", "ORDER aaa SHIPPED 6 6 3 0", "ITEM pin 3 0 0 2", "PICKER P1 3 3", "SPLIT 1 3",
    ]


def test_a_scrapped_piece_does_not_hold_the_others():
    # Under DOUBLE sizes, T1 (3 units) takes 4 ticks, T2, T3 and the 1-unit piece 2. L1 has only 4 units: its take
    # makes T1 and T2. The RECALL at 1 recalls L1; L2 comes after it and is not recalled, so T3 takes the 2 units
    # that the line still needs. T2 is finished at 2 and its unit is scrapped, so it has no picked units: at 3,
    # while T1 is being picked, nothing is held back and the 2 units of T3 ship.
    spec = spec_of(pickers=3, pick_ticks=2, ship="PARTIAL", features={
        "sizes": {"mode": "DOUBLE", "per": 2}, "recall": {"waiting": "KEEP", "finished": "SCRAP"},
        "splitpick": {"max": 3, "mode": "FULL", "ship": "TOGETHER"}})
    out = run(spec, """
        RECEIVE at=0 item=pin qty=4
        ORDER at=0 name=aaa prio=1 lines=pin:6
        RECALL at=1 item=pin
        RECEIVE at=1 item=pin qty=2
        END at=6
    """)
    assert out[:16] == [
        "0 RECEIVE L1 pin 4", "0 PLACED aaa 6", "0 ALLOC T1 aaa pin 3 L1", "0 ALLOC T2 aaa pin 1 L1",
        "0 PICK P1 T1", "0 PICK P2 T2",
        "1 RECALL pin 1 0", "1 RECEIVE L2 pin 2", "1 ALLOC T3 aaa pin 2 L2", "1 PICK P3 T3",
        "2 PICKED P2 T2", "2 RECALLED T2 1",
        "3 PICKED P3 T3", "3 SHIP aaa 2 4",
        "4 PICKED P1 T1", "4 RECALLED T1 3",
    ]
    assert "a recall scrapped (see Recall) has no picked units" in describe_spec(spec)
    no_scrap = spec_of(ship="PARTIAL", features={"recall": {"waiting": "KEEP", "finished": "KEEP"},
                                                  "splitpick": {"max": 3, "mode": "FULL", "ship": "TOGETHER"}})
    assert "a recall scrapped" not in describe_spec(no_scrap)


def test_splitpick_smoke_and_witnesses():
    smoke(["splitpick"])
    smoke(["splitpick", "cancel", "expiry", "preempt", "pickorder", "travel", "idlework"], n_specs=10)
    found = witnessed_changes("splitpick", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) - found["add"] >= 8, found
