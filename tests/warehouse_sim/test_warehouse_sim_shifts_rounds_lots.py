"""Hand-derived tests of rules where features meet: a picker whose going off duty is pending when its sweep ends, the
targets of ROUND under fill LINE, the lot that Single lot chooses under fill ORDER, the expiry tick of a lot that a
merge empties, and the texts of such rules with many features on. Each expected output follows from the rendered
texts, as the comments derive it."""

import random

from staminabench.benchmarks.warehouse_sim.describe import describe_spec
from warehouse_sim_helpers import run, spec_of, with_features

SHIFTS = {"length": 2, "gap": 2, "stagger": 0, "busy": "HANDBACK"}
IDLEWORK = {"after": 2, "ticks": 2, "find": "NONE", "stop": "FINISH"}


def test_pending_picker_that_took_a_task_after_its_sweep_goes_off_right_after_picked():
    # P1 is idle at the picking steps of ticks 0 and 1 and begins a sweep at 1, which ends at 3. Its shift ends at tick
    # 2 while it sweeps, so its going off duty is pending. At tick 3 the sweep ends after the point of the shifts, and
    # P1 takes T1 in the picking step (Shifts: it stays on duty and takes tasks like any IDLE picker, and it picks
    # the task to the end). It finishes T1 at tick 4 and goes off duty right after its PICKED event, before the
    # shipping step; it is back on duty 2 ticks later.
    spec = spec_of(pickers=1, features={"shifts": SHIFTS, "idlework": IDLEWORK})
    out = run(spec, """
        RECEIVE at=0 item=bolt qty=5
        ORDER at=3 name=a prio=2 lines=bolt:2
        END at=8
    """)
    assert out[:10] == ["0 RECEIVE L1 bolt 5", "1 SWEEP P1", "3 SWEPT P1", "3 PLACED a 2", "3 ALLOC T1 a bolt 2 L1",
                        "3 PICK P1 T1", "4 PICKED P1 T1", "4 OFF P1", "4 SHIP a 2 0", "6 ON P1"]


def test_texts_of_drops_off_duty_putaway_and_holds():
    rnd = random.Random(5)
    spec = with_features(spec_of(), ["shifts", "idlework", "due", "batching", "putaway", "pickorder", "backlog",
                                     "stale", "packing", "holds", "waves", "preempt"], rnd)
    spec = spec.with_param("due", "late", "CLOSE").with_param("shifts", "busy", "FINISH")
    text = describe_spec(spec)
    # a drop by Due ticks: the batch goes back and a pending picker goes off duty (Batching, Shifts, Due ticks)
    assert "When a task of a batch is dropped (see Due ticks), the picker stops the whole batch" in text
    assert "is dropped (see Due ticks), the picker goes off duty at once, whatever the step" in text
    assert "a picker whose going off duty is pending goes off duty at once (see Shifts)" in text
    assert "such as a picker whose sweep ends after that point (see Sweeps)" in text
    # putaway tasks at the turns of Picking turns; Backlog measures at the point of Ticks
    assert "their turn order (see Picking turns)" in text
    assert "In the tally step of every tick, at the point of the step that Ticks gives" in text
    assert "An order that is put on hold while it is being packed goes on being packed" in text
    assert "A `RELEASE` command only ends a hold" in text


def test_round_targets_follow_the_units_that_the_lines_before_took():
    # Quantum 2 per order, fill LINE. a's line x has no lot, so it takes nothing, and the quantum left is still 2
    # when the simulator comes to y: y's target is 2, it takes 2 (T1). The next round: x takes nothing, y's target is
    # the smaller of its need 1 and the quantum 2: T2 of 1 unit. A third round takes nothing and is the last, so 2
    # rounds in which an order took a unit.
    spec = spec_of(pickers=1, policy="ROUND", fill="LINE",
                   features={"roundrobin": {"quantum": 2, "per": "ORDER", "order": "SAME"}})
    out = run(spec, """
        RECEIVE at=0 item=y qty=5
        ORDER at=0 name=a prio=1 lines=x:1,y:3
        END at=3
    """)
    assert "0 ALLOC T1 a y 2 L1" in out and "0 ALLOC T2 a y 1 L1" in out


def test_single_lot_under_fill_order_chooses_the_lot_again_when_the_line_takes():
    # Fill ORDER, Single lot WHOLE with MOST. glue has no lot, and nut is its substitute. At the check, both lines of k
    # choose L2, the first nut lot that offers the whole need (glue 5, nut 4; L1 has only 3), so the order takes.
    # glue takes 5 from L2, which keeps 3; the nut line then chooses again (Single lot, fill ORDER): no lot offers its
    # whole need 4 now, L1 and L2 offer 3 each, and the first of the largest offers is L1, which gives 3 units.
    spec = spec_of(pickers=1, fill="ORDER", features={"subs": {"order": "AFTER", "way": "ONE"},
                                                      "nomix": {"mode": "WHOLE", "short": "MOST"}})
    out = run(spec, """
        RECEIVE at=0 item=nut qty=3
        RECEIVE at=0 item=nut qty=8
        SUB at=0 item=glue with=nut
        ORDER at=0 name=k prio=2 lines=glue:5,nut:4
        END at=2
    """)
    assert out[4:6] == ["0 ALLOC T1 k nut 5 L2", "0 ALLOC T2 k nut 3 L1"]
    text = describe_spec(spec)
    assert "each line chooses its lot again at that moment" in text


def test_texts_of_single_lot_preemption_and_line_order():
    rnd = random.Random(7)
    spec = with_features(spec_of(fill="PARTIAL"), ["nomix", "noskip", "putaway", "preempt", "waves", "kits",
                                                   "lineorder"], rnd)
    spec = spec.with_param("putaway", "order", "FIRST").with_param("lineorder", "rule", "REVERSE")
    text = describe_spec(spec)
    assert "the line chooses its lot again for this check, by the rule of Single lot" in text
    assert "also when the task queue holds no pick task that it can take" in text
    assert "a task that a preemption of this step puts back in the task queue preempts no picker in this step" in text
    assert "Every such order counts, also an order whose need is 0" in text
    assert "an order with kit lines has the line order that Kits gives" in text


def test_a_lot_that_a_merge_empties_keeps_its_expiry_tick():
    # L2 expires at tick 6. The merge of tick 2 puts its 5 units into L1, the lot with the smallest number, which
    # from then on expires at the earliest expiry tick of the merged lots, 6. L2 keeps its own expiry tick (Merges),
    # so at tick 6 both lots expire, in the order of their numbers, L2 with 0 units.
    spec = spec_of(pickers=1, features={"expiry": {"waiting": "DROP"}, "merge": {"tasks": "SKIP", "into": "OLDEST"}})
    out = run(spec, """
        RECEIVE at=0 item=rivet qty=3
        RECEIVE at=0 item=rivet qty=5 exp=6
        MERGE at=2 item=rivet
        END at=8
    """)
    assert out[:5] == ["0 RECEIVE L1 rivet 3", "0 RECEIVE L2 rivet 5", "2 MERGED L1 rivet 8 2", "6 EXPIRE L1 8",
                       "6 EXPIRE L2 0"]
