"""The order of a wakeup that a step, a rule or a clean-up sets off, by Jobs, on hand-checked workloads: the fixture
returned by an R step or by clean-up step 1, and the join of clean-up step 6. One more test covers the machine that a
job blocked after a failed inspection holds, by Buffers. Each expected output is derived from the texts of the sections
named in the comments."""

from factory_sim_helpers import run, spec_of
from staminabench.benchmarks.factory_sim.describe import describe_spec

AT_ONCE = ("The wakeup happens at once and completely, with every event that it causes, before the step or the rule "
           "that ended the wait goes on.")
CLEAN_UP = ("So when a step of the clean-up of a terminated job ends the wait (see Termination), the wakeup happens "
            "before the clean-up goes on with the rest of that step and with the steps after it.")
FIXTURES = {"counts": [1, 1], "handoff": "FIFO"}


def section(spec, title):
    return describe_spec(spec).split(f"## {title}\n\n")[1].split("\n## ")[0]


def test_jobs_states_the_order_of_a_wakeup_and_names_the_clean_up_only_with_one():
    core = section(spec_of(stations=(1, 1)), "Jobs")
    assert AT_ONCE in core and CLEAN_UP not in core
    assert CLEAN_UP in section(spec_of(stations=(1, 1), features={"fixtures": FIXTURES}), "Jobs")


def test_job_that_takes_a_returned_fixture_goes_on_before_the_job_that_returned_it():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"fixtures": FIXTURES})
    out = run(spec, """
        RELEASE at=0 name=aa prio=1 route=A1,F1,A2,R1,B2
        RELEASE at=0 name=bb prio=1 route=A1,F1,B1
    """)
    # aa ends A1 at 1, takes the free fixture 1 and enters the queue of A behind bb, which starts on A1. bb ends at 2
    # and waits for fixture 1. aa runs A2 on A1 in run steps 2 and 3 and ends at 4; its R1 step returns the fixture,
    # which bb takes at once (`TAKE`), so that its wait ends. By Jobs, the wakeup of bb happens completely before the
    # R step goes on: bb wakes and enters the queue of B, and only then does aa go on with its route and enter the
    # queue of B, behind bb. So bb starts on B1 at 4, and aa only at 5. At 5 bb is done and returns fixture 1 in its
    # clean-up; nobody waits for it, so it becomes free.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "1 FINISH aa A1", "1 TAKE aa 1", "1 QUEUE aa A", "1 START bb A1",
        "2 FINISH bb A1", "2 WAIT bb FIXTURE", "2 START aa A1",
        "4 FINISH aa A1", "4 RETURN aa 1", "4 TAKE bb 1", "4 WAKE bb", "4 QUEUE bb B", "4 QUEUE aa B",
        "4 START bb B1",
        "5 FINISH bb B1", "5 DONE bb", "5 RETURN bb 1", "5 START aa B1",
        "7 FINISH aa B1", "7 DONE aa",
        "END 7", "JOB aa DONE 7 5 2", "JOB bb DONE 5 2 1", "MACHINE A1 4 3", "MACHINE B1 3 2",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_wakeups_of_clean_up_step_1_come_before_the_next_fixture_and_the_replacement():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={
        "fixtures": FIXTURES, "cancel": {"mode": "NOW"}, "replace": {"route": "WHOLE", "queue": "TAIL"}})
    out = run(spec, """
        RELEASE at=0 name=hh prio=1 route=A1,F1,A1,F2,B9
        RELEASE at=2 name=w1 prio=1 route=A1,F1,A1
        RELEASE at=3 name=w2 prio=1 route=A1,F2,A1
        CANCEL at=5 name=hh
    """)
    # hh takes fixture 1 at 1 and fixture 2 at 2, and runs B9 on B1 from 2. w1 ends A1 at 3 and waits for fixture 1,
    # w2 ends A1 at 4 and waits for fixture 2. The CANCEL of 5 cancels hh on its machine. Its clean-up step 1 returns
    # fixture 1 first: w1 takes it, and by Jobs its wakeup happens before the clean-up goes on, so w1 wakes and enters
    # the queue of A before fixture 2 is returned. Then w2 takes fixture 2, wakes and enters the queue of A. Only then
    # comes step 7 of the clean-up: the replacement hhr is created with the whole route and enters the queue of A,
    # behind w1 and w2. So w1 starts at 5, w2 at 6 and hhr at 7; hhr takes both fixtures again and runs B9 from 9.
    assert out == [
        "0 RELEASE hh", "0 QUEUE hh A", "0 START hh A1",
        "1 FINISH hh A1", "1 TAKE hh 1", "1 QUEUE hh A", "1 START hh A1",
        "2 FINISH hh A1", "2 TAKE hh 2", "2 QUEUE hh B", "2 RELEASE w1", "2 QUEUE w1 A", "2 START w1 A1",
        "2 START hh B1",
        "3 FINISH w1 A1", "3 WAIT w1 FIXTURE", "3 RELEASE w2", "3 QUEUE w2 A", "3 START w2 A1",
        "4 FINISH w2 A1", "4 WAIT w2 FIXTURE",
        "5 CANCELLED hh", "5 RETURN hh 1", "5 TAKE w1 1", "5 WAKE w1", "5 QUEUE w1 A",
        "5 RETURN hh 2", "5 TAKE w2 2", "5 WAKE w2", "5 QUEUE w2 A", "5 REPLACE hh hhr", "5 QUEUE hhr A",
        "5 START w1 A1",
        "6 FINISH w1 A1", "6 DONE w1", "6 RETURN w1 1", "6 START w2 A1",
        "7 FINISH w2 A1", "7 DONE w2", "7 RETURN w2 2", "7 START hhr A1",
        "8 FINISH hhr A1", "8 TAKE hhr 1", "8 QUEUE hhr A", "8 START hhr A1",
        "9 FINISH hhr A1", "9 TAKE hhr 2", "9 QUEUE hhr B", "9 START hhr B1",
        "18 FINISH hhr B1", "18 DONE hhr", "18 RETURN hhr 1", "18 RETURN hhr 2",
        "END 18", "JOB hh CANCELLED 5 5 0", "JOB w1 DONE 6 2 0", "JOB w2 DONE 7 2 1", "JOB hhr DONE 18 11 2",
        "MACHINE A1 8 8", "MACHINE B1 12 2", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_lot_that_goes_on_after_a_join_in_clean_up_step_6_goes_on_before_the_replacement():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={
        "split": {"queue": "TAIL", "prio": "SAME", "first": "CHILDREN"}, "join": {"late": "NONE"},
        "cancel": {"mode": "NOW"}, "replace": {"route": "WHOLE", "queue": "TAIL"}})
    out = run(spec, """
        RELEASE at=0 name=pp prio=1 route=A1,S2,B3,J,A1
        CANCEL at=5 name=pp
    """)
    # pp splits at 1; its child pp.1 moves first and enters the queue of B before pp, so pp.1 runs B3 from 1 and
    # waits at J from 4, while pp runs B3 from 4. The CANCEL of 5 cancels pp on its machine. In clean-up step 6 every
    # lot of the split that has not terminated, pp.1 only, waits at J, so the split joins: pp.1 is the lot that goes
    # on, and its wait ends. By Jobs, its wakeup happens before the clean-up goes on with step 7: pp.1 wakes and enters
    # the queue of A, and only then is the replacement ppr created, which enters the queue of A behind pp.1. So pp.1
    # starts on A1 at 5 and ppr at 6. ppr splits at 7 in the same way, and at 13 ppr.1 merges into ppr.
    assert out == [
        "0 RELEASE pp", "0 QUEUE pp A", "0 START pp A1",
        "1 FINISH pp A1", "1 SPLIT pp pp.1", "1 QUEUE pp.1 B", "1 QUEUE pp B", "1 START pp.1 B1",
        "4 FINISH pp.1 B1", "4 WAIT pp.1 JOIN", "4 START pp B1",
        "5 CANCELLED pp", "5 WAKE pp.1", "5 QUEUE pp.1 A", "5 REPLACE pp ppr", "5 QUEUE ppr A", "5 START pp.1 A1",
        "6 FINISH pp.1 A1", "6 DONE pp.1", "6 START ppr A1",
        "7 FINISH ppr A1", "7 SPLIT ppr ppr.1", "7 QUEUE ppr.1 B", "7 QUEUE ppr B", "7 START ppr.1 B1",
        "10 FINISH ppr.1 B1", "10 WAIT ppr.1 JOIN", "10 START ppr B1",
        "13 FINISH ppr B1", "13 MERGED ppr.1", "13 QUEUE ppr A", "13 START ppr A1",
        "14 FINISH ppr A1", "14 DONE ppr",
        "END 14", "JOB pp CANCELLED 5 2 3", "JOB pp.1 DONE 6 4 0", "JOB ppr DONE 14 5 4", "JOB ppr.1 MERGED 13 3 0",
        "MACHINE A1 4 4", "MACHINE B1 10 4",
    ]


def test_job_blocked_as_it_moves_back_after_a_failed_inspection_holds_its_machine():
    features = {"inspection": {"every": 2, "retries": 1, "counter": "FACTORY", "rework": "TAIL"},
                "buffers": {"caps": [3, 1], "order": "FIFO"}}
    held = ("holds the machine on which it ended its operation for as long as it is blocked, also when it failed an "
            "inspection and moves back to its operation (see Inspection).")
    # Without alternates the move back goes to the station the job left, which is never checked.
    assert held not in section(spec_of(stations=(1, 1), preempt=False, features=features), "Buffers")
    spec = spec_of(stations=(1, 1), rule="FIFO", preempt=False,
                   features={**features, "alternates": {"alt": ["B", "A"], "extra": False}})
    assert held in section(spec, "Buffers")
    out = run(spec, """
        RELEASE at=0 name=xx prio=1 route=A3,Q,B1
        RELEASE at=0 name=bl prio=1 route=B1,Q,B9
        RELEASE at=2 name=bq prio=1 route=B1
        RELEASE at=2 name=a1 prio=1 route=A1
        RELEASE at=2 name=a2 prio=1 route=A1
    """)
    # xx runs A3 on A1 from 0; bl ends B1 at 1, passes the first inspection and runs B9 on B1 from 1. At 2 bq enters
    # the queue of B (both queues empty), which fills the buffer of B (capacity 1), and a1 and a2 enter the queue of
    # A (A holds no more jobs than B when they arrive). At 3 xx ends A3 and fails the second inspection; it moves back
    # to its operation at A, whose queue (2 jobs) is longer than that of its alternate B (1 job), so it moves to B
    # instead, which has no room: xx is blocked for B. It was blocked right after its `FINISH`, without a wait in
    # between, so it holds A1, and a1 and a2 cannot start there. At 10 bl is done and bq starts on B1; at 11 bq is
    # done, B has room, xx is unblocked and enters the queue of B, A1 is no longer held, and a1 starts on A1 while xx
    # starts on B1 with the 3 ticks of its operation. At 14 xx passes the third inspection and runs B1.
    assert out == [
        "0 RELEASE xx", "0 QUEUE xx A", "0 RELEASE bl", "0 QUEUE bl B", "0 START xx A1", "0 START bl B1",
        "1 FINISH bl B1", "1 PASS bl", "1 QUEUE bl B", "1 START bl B1",
        "2 RELEASE bq", "2 QUEUE bq B", "2 RELEASE a1", "2 QUEUE a1 A", "2 RELEASE a2", "2 QUEUE a2 A",
        "3 FINISH xx A1", "3 FAIL xx", "3 ALTERNATE xx B", "3 BLOCKED xx B",
        "10 FINISH bl B1", "10 DONE bl", "10 START bq B1",
        "11 FINISH bq B1", "11 DONE bq", "11 UNBLOCKED xx", "11 QUEUE xx B", "11 START a1 A1", "11 START xx B1",
        "12 FINISH a1 A1", "12 DONE a1", "12 START a2 A1",
        "13 FINISH a2 A1", "13 DONE a2",
        "14 FINISH xx B1", "14 PASS xx", "14 QUEUE xx B", "14 START xx B1",
        "15 FINISH xx B1", "15 DONE xx",
        "END 15", "JOB xx DONE 15 7 0 1 8", "JOB bl DONE 10 10 0 0 0", "JOB bq DONE 11 1 8 0 0",
        "JOB a1 DONE 12 1 9 0 0", "JOB a2 DONE 13 1 10 0 0", "MACHINE A1 5 3", "MACHINE B1 15 5",
        "BUFFER A 0 0", "BUFFER B 1 0",
    ]
