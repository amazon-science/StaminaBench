"""Clean-ups in Precedence and Joining on hand-checked workloads. In Precedence, a job whose own clean-up sets off the
termination of its predecessor is skipped in the clean-up of that predecessor. In Joining, a lot that has terminated
makes no other lot late, also in its clean-up before it no longer waits at J. Each expected output is derived from the
texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

RELEASE = {"cancel": {"mode": "NOW"}, "conwip": {"free": "END", "limit": 1, "pick": "PRIORITY"},
           "precedence": {"ends": "DONE", "order": "FIFO"}}


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_a_cancelled_waiter_whose_clean_up_admits_its_predecessor_is_skipped():
    spec = spec_of(stations=(1, 1), features=RELEASE)
    out = run(spec, """
        RELEASE at=0 name=pa prio=5 route=A1
        CANCEL at=0 name=pa
        RELEASE at=0 name=aa prio=5 route=A3
        RELEASE at=0 name=tej prio=1 route=A1 after=pa
        RELEASE at=0 name=var prio=9 route=A1 after=tej
        CANCEL at=4 name=var
    """)
    # pa enters the factory and is cancelled in its queue; it leaves the factory, and the waitlist is empty. aa enters
    # the factory, and as the WIP limit is 1, tej and var are waitlisted. aa runs on A1 from 0 to 3; when it leaves
    # the factory, the most urgent job of the waitlist, var (9), is admitted, and its predecessor tej has not
    # terminated, so var waits for it. At 4 the CANCEL command cancels var. In step 1 of its clean-up var leaves the
    # factory, and tej is admitted; its predecessor pa terminated in the state CANCELLED, so tej is cancelled at its
    # precedence check. In the clean-up of tej, var is among the jobs that waited for tej, but var's own clean-up set
    # off the termination of tej before the step in which var no longer waits for it: var has terminated, and it is
    # skipped. var waited for its predecessor in the run step of tick 3 only.
    assert out == [
        "0 RELEASE pa", "0 QUEUE pa A", "0 CANCELLED pa",
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE tej", "0 WAITLIST tej", "0 RELEASE var", "0 WAITLIST var",
        "0 START aa A1",
        "3 FINISH aa A1", "3 DONE aa", "3 ADMIT var", "3 WAIT var AFTER",
        "4 CANCELLED var", "4 ADMIT tej", "4 CANCELLED tej",
        "END 5", "JOB pa CANCELLED 0 0 0 0", "JOB aa DONE 3 3 0 0", "JOB tej CANCELLED 4 0 0 0",
        "JOB var CANCELLED 4 0 0 1", "MACHINE A1 3 1", "MACHINE B1 0 0",
    ]


def test_a_cancelled_waiter_whose_clean_up_cancels_its_predecessor_through_a_chain_is_skipped():
    spec = spec_of(stations=(1, 1), features={**RELEASE, "conwip": {"free": "END", "limit": 2, "pick": "PRIORITY"}})
    out = run(spec, """
        RELEASE at=0 name=pa prio=5 route=A1
        CANCEL at=0 name=pa
        RELEASE at=0 name=aa prio=5 route=A3
        RELEASE at=0 name=bb prio=5 route=B5
        RELEASE at=0 name=xx prio=1 route=A1 after=pa
        RELEASE at=0 name=foh prio=8 route=A1 after=xx
        RELEASE at=0 name=mew prio=9 route=A1 after=foh
        CANCEL at=6 name=mew
    """)
    # pa is cancelled at once; aa and bb fill the factory (limit 2), so xx, foh and mew are waitlisted. aa ends at 3
    # and the most urgent waitlisted job, mew (9), is admitted and waits for foh; bb ends at 5 and foh (8) is admitted
    # and waits for xx. At 6 mew is cancelled: it leaves the factory, xx is admitted and, as its predecessor pa was
    # cancelled, xx is cancelled at its check. The clean-up of xx leaves the factory with no job waitlisted and then
    # cancels foh, which waited for xx. The clean-up of foh finds mew among the jobs that waited for it: mew has
    # terminated, as its own clean-up set all this off before the step in which it no longer waits, so it is
    # skipped. mew waited in the run steps of 3, 4 and 5, foh in that of 5.
    assert out == [
        "0 RELEASE pa", "0 QUEUE pa A", "0 CANCELLED pa",
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb B", "0 RELEASE xx", "0 WAITLIST xx",
        "0 RELEASE foh", "0 WAITLIST foh", "0 RELEASE mew", "0 WAITLIST mew", "0 START aa A1", "0 START bb B1",
        "3 FINISH aa A1", "3 DONE aa", "3 ADMIT mew", "3 WAIT mew AFTER",
        "5 FINISH bb B1", "5 DONE bb", "5 ADMIT foh", "5 WAIT foh AFTER",
        "6 CANCELLED mew", "6 ADMIT xx", "6 CANCELLED xx", "6 CANCELLED foh",
        "END 7", "JOB pa CANCELLED 0 0 0 0", "JOB aa DONE 3 3 0 0", "JOB bb DONE 5 5 0 0",
        "JOB xx CANCELLED 6 0 0 0", "JOB foh CANCELLED 6 0 0 1", "JOB mew CANCELLED 6 0 0 3",
        "MACHINE A1 3 1", "MACHINE B1 5 1",
    ]
    # The example of the text is there only when the WIP limit can admit the predecessor in such a clean-up.
    assert "For example, a job that waits for its predecessor and is cancelled" in section(spec, "Precedence")
    any_end = spec.with_param("precedence", "ends", "ANY")
    assert "skipped in the same way" in section(any_end, "Precedence")
    assert "For example, a job that waits for its predecessor and is cancelled" not in section(any_end, "Precedence")


def test_a_lot_cancelled_while_it_waits_at_j_makes_no_lot_late_when_it_returns_its_fixture():
    spec = spec_of(stations=(1, 1, 1), preempt=False, features={
        "fixtures": {"counts": [1, 1], "handoff": "PRIORITY"},
        "split": {"first": "CHILDREN", "prio": "SAME", "queue": "TAIL"},
        "join": {"late": "TOP"}, "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=kor prio=2 route=A1,S2,B1,F1,C1,J,A1
        RELEASE at=0 name=wex prio=7 route=A3,F1,B1
        CANCEL at=5 name=kor.1
    """)
    # kor splits at 1; its child kor.1 enters the queue of B first and runs on B1 at 1, takes fixture 1 at 2, runs
    # on C1 and waits at J from 3. kor runs on B1 at 2 and waits for fixture 1 from 3, and wex (A1 from 1 to 4) from
    # 4, behind it. While kor.1 waits at J, kor is late (9). At 5 kor.1 is cancelled; in step 1 of its clean-up it
    # returns fixture 1. A lot that has terminated waits at J for no split, so kor is no longer late: kor (2) and wex
    # (7) wait, and wex, the more urgent, takes the fixture and wakes. In step 2 kor does not wait at J, so the split
    # does not join. wex ends at 6 and returns the fixture to kor, which runs on C1; at its J step the other lot has
    # terminated, so the split joins at once and kor goes on to A1; it ends at 8 and returns the fixture, and the
    # simulation ends in the end check of 8.
    assert out == [
        "0 RELEASE kor", "0 QUEUE kor A", "0 RELEASE wex", "0 QUEUE wex A", "0 START kor A1",
        "1 FINISH kor A1", "1 SPLIT kor kor.1", "1 QUEUE kor.1 B", "1 QUEUE kor B", "1 START wex A1",
        "1 START kor.1 B1",
        "2 FINISH kor.1 B1", "2 TAKE kor.1 1", "2 QUEUE kor.1 C", "2 START kor B1", "2 START kor.1 C1",
        "3 FINISH kor B1", "3 WAIT kor FIXTURE", "3 FINISH kor.1 C1", "3 WAIT kor.1 JOIN",
        "4 FINISH wex A1", "4 WAIT wex FIXTURE",
        "5 CANCELLED kor.1", "5 RETURN kor.1 1", "5 TAKE wex 1", "5 WAKE wex", "5 QUEUE wex B", "5 START wex B1",
        "6 FINISH wex B1", "6 DONE wex", "6 RETURN wex 1", "6 TAKE kor 1", "6 WAKE kor", "6 QUEUE kor C",
        "6 START kor C1",
        "7 FINISH kor C1", "7 QUEUE kor A", "7 START kor A1",
        "8 FINISH kor A1", "8 DONE kor", "8 RETURN kor 1",
        "END 8", "JOB kor DONE 8 4 1", "JOB wex DONE 6 4 1", "JOB kor.1 CANCELLED 5 2 0",
        "MACHINE A1 5 3", "MACHINE B1 3 3", "MACHINE C1 2 2", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]
    sentence = "A lot that has terminated waits at J for no split"
    assert sentence in section(spec, "Joining")
    assert sentence not in section(spec.with_param("join", "late", "NONE"), "Joining")
