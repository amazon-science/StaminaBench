"""The core rules on hand-derived workloads, and the dataset machinery on a small spec."""

import random

from warehouse_sim_helpers import run, spec_of

from staminabench.benchmarks.warehouse_sim.changes import sample_changes
from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from staminabench.benchmarks.warehouse_sim.sampling import sample_initial_spec
from staminabench.benchmarks.warehouse_sim.test_gen import build_test_cases


def test_fifo_partial_complete():
    # FIFO: aaa takes 2 of L1's 3 bolts, bbb the last one; its gear has no lot. Both pickers pick at tick 0 and
    # finish at tick 1; aaa ships at 1. bbb gets gear from L2 at 2 and its last bolt from L3 at 3, and ships at 4.
    # bbb's wait grows in the tally steps of ticks 0, 1 and 2 (need 2, 2, 1), not at 3 (need 0).
    out = run(spec_of(), """
        RECEIVE at=0 item=bolt qty=3
        ORDER at=0 name=aaa prio=2 lines=bolt:2
        ORDER at=0 name=bbb prio=1 lines=bolt:2,gear:1
        RECEIVE at=2 item=gear qty=1
        RECEIVE at=3 item=bolt qty=5
        END at=8
    """)
    assert out == [
        "0 RECEIVE L1 bolt 3", "0 PLACED aaa 2", "0 PLACED bbb 3",
        "0 ALLOC T1 aaa bolt 2 L1", "0 ALLOC T2 bbb bolt 1 L1", "0 PICK P1 T1", "0 PICK P2 T2",
        "1 PICKED P1 T1", "1 PICKED P2 T2", "1 SHIP aaa 2 0",
        "2 RECEIVE L2 gear 1", "2 ALLOC T3 bbb gear 1 L2", "2 PICK P1 T3",
        "3 PICKED P1 T3", "3 RECEIVE L3 bolt 5", "3 ALLOC T4 bbb bolt 1 L3", "3 PICK P1 T4",
        "4 PICKED P1 T4", "4 SHIP bbb 3 0",
        "END 8", "ORDER aaa SHIPPED 2 2 1 0", "ORDER bbb SHIPPED 3 3 4 3",
        "ITEM bolt 4 0 0", "ITEM gear 0 0 0", "PICKER P1 3 3", "PICKER P2 1 1",
    ]


def test_priority_line_fill_lifo_partial_ship_pick_first():
    # PRIORITY puts ddd first. LINE: its nut line can take 3 of the 4 units, from L2 (LIFO) then L1; its pin line
    # nothing; ccc then finds 1 unit for its need of 3 and takes nothing. The picking step comes first, so P1 begins
    # T1 only at tick 1 (2 ticks) and T2 at 3; PARTIAL ships each picked task's units at once.
    spec = spec_of(pickers=1, pick_ticks=2, policy="PRIORITY", lots="LIFO", fill="LINE", ship="PARTIAL",
                   pick_first=True, tasks="ORDER")
    out = run(spec, """
        RECEIVE at=0 item=nut qty=2
        RECEIVE at=0 item=nut qty=2
        ORDER at=0 name=ccc prio=3 lines=nut:3
        ORDER at=0 name=ddd prio=1 lines=nut:3,pin:1
        END at=7
    """)
    assert out == [
        "0 RECEIVE L1 nut 2", "0 RECEIVE L2 nut 2", "0 PLACED ccc 3", "0 PLACED ddd 4",
        "0 ALLOC T1 ddd nut 2 L2", "0 ALLOC T2 ddd nut 1 L1",
        "1 PICK P1 T1",
        "3 PICKED P1 T1", "3 PICK P1 T2", "3 SHIP ddd 2 2",
        "5 PICKED P1 T2", "5 SHIP ddd 1 1",
        "END 7", "ORDER ccc OPEN 0 3 - 7", "ORDER ddd OPEN 3 4 - 7",
        "ITEM nut 1 0 3", "ITEM pin 0 0 1", "PICKER P1 2 4",
    ]


def test_smallest_order_fill():
    # SMALLEST ranks ggg (need 1), fff (2), eee (4). ORDER: eee's cog line could take only 1 of 3 and its pin line
    # nothing, so no line of eee takes anything.
    spec = spec_of(pickers=1, policy="SMALLEST", fill="ORDER")
    out = run(spec, """
        RECEIVE at=0 item=cog qty=4
        ORDER at=0 name=eee prio=1 lines=cog:3,pin:1
        ORDER at=0 name=fff prio=1 lines=cog:2
        ORDER at=0 name=ggg prio=1 lines=cog:1
        END at=3
    """)
    assert out == [
        "0 RECEIVE L1 cog 4", "0 PLACED eee 4", "0 PLACED fff 2", "0 PLACED ggg 1",
        "0 ALLOC T1 ggg cog 1 L1", "0 ALLOC T2 fff cog 2 L1", "0 PICK P1 T1",
        "1 PICKED P1 T1", "1 PICK P1 T2", "1 SHIP ggg 1 0",
        "2 PICKED P1 T2", "2 SHIP fff 2 0",
        "END 3", "ORDER eee OPEN 0 4 - 3", "ORDER fff SHIPPED 2 2 2 0", "ORDER ggg SHIPPED 1 1 1 0",
        "ITEM cog 1 0 3", "ITEM pin 0 0 1", "PICKER P1 2 2",
    ]


def test_texts_render_and_turns_sample():
    rnd = random.Random(4)
    spec = sample_initial_spec(rnd)
    assert "## Allocation" in describe_spec(spec)
    turn = sample_changes(rnd, spec, 10)
    assert 1 <= len(turn.steps) <= 10
    cases = build_test_cases(turn.after, 0, 1, turn)
    assert len({c.name for c in cases}) == len(cases)
