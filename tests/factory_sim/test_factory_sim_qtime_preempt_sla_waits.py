"""Hand-checked workloads and texts for five rules. Queue time has the clean-up paragraph of a scrap only when
Termination lists clean-ups. Step 5 of Ticks has the sentence on a preempting job that does not start only when a rule
can make it terminate or leave its queue. Hold and Recall name no `PREEMPT` without preemption. Service level covers a
job created at the tick of its deadline. Wait statistics has no clause on a wait whose job never enters the state
`WAITING`. Each expected output is derived from the texts of the sections named in the comments."""

from factory_sim_helpers import run, spec_of

from staminabench.benchmarks.factory_sim.describe import spec_sections

CLEANUP = "The clean-up of a scrapped job (see Termination)"
DISPATCH_RULE = ("As the job on the machine leaves it, the rules of other sections can make the preempting job "
                 "terminate or leave the queue before it starts")
AT_DEADLINE = "A job that is created at the tick of its deadline"


def section(spec, title):
    return dict(spec_sections(spec))[title]


def test_scraps_without_cleanups_go_on_with_the_next_job_of_the_queue():
    spec = spec_of(rule="FIFO", preempt=False, features={"qtime": {"limit": 5, "mode": "SCRAP"}})
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A9
        RELEASE at=1 name=bb prio=5 route=A1
        RELEASE at=1 name=cc prio=5 route=A1
    """)
    # aa runs on A1 from 0 to 9. bb and cc enter the queue of A at 1, so their queue age at tick t is t − 1, and at the
    # end of the completion step of tick 6 it is 5, the limit: the check takes bb first, in queue order, writes QTIME
    # and SCRAPPED, and bb leaves the queue; then it goes on with cc, which is overdue too. Termination lists no
    # clean-up here, so nothing else happens. Both waited in the queue in the run steps 1 to 5; the last field counts
    # the QTIME events of the job.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE bb", "1 QUEUE bb A", "1 RELEASE cc", "1 QUEUE cc A",
        "6 QTIME bb A", "6 SCRAPPED bb", "6 QTIME cc A", "6 SCRAPPED cc",
        "9 FINISH aa A1", "9 DONE aa",
        "END 9", "JOB aa DONE 9 9 0 0", "JOB bb SCRAPPED 6 0 5 1", "JOB cc SCRAPPED 6 0 5 1",
        "MACHINE A1 9 1", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]
    assert CLEANUP not in section(spec, "Queue time")
    assert "Termination" not in section(spec, "Queue time")
    with_fixtures = spec.with_feature("fixtures", {"counts": [1, 1], "handoff": "FIFO"})
    assert CLEANUP in section(with_fixtures, "Queue time")


def test_preempting_job_starts_when_no_rule_can_make_it_leave_the_queue():
    spec = spec_of(rule="PRIORITY", preempt=True, urgent="HIGH", features={
        "cancel": {"mode": "AFTER"},
        "outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"},
    })
    out = run(spec, """
        RELEASE at=0 name=vic prio=2 route=A5
        CANCEL at=1 name=vic
        RELEASE at=2 name=hot prio=8 route=A2
    """)
    # vic starts A5 on A1 at 0, and at 1 its cancel is pending (Cancelling). At 2 hot moves to A, whose queue holds
    # no job, so it enters the queue. A1 is busy and hot is more urgent than vic (a larger number is more urgent): hot
    # preempts vic, PREEMPT, and vic is cancelled right after it instead of entering the queue. hot starts on A1 at
    # once (step 5 of Ticks), runs in the run steps 2 and 3 and ends A2 at 4. The last field counts OUTSOURCE events.
    assert out == [
        "0 RELEASE vic", "0 QUEUE vic A", "0 START vic A1",
        "1 CANCEL_PENDING vic",
        "2 RELEASE hot", "2 QUEUE hot A", "2 PREEMPT vic A1", "2 CANCELLED vic", "2 START hot A1",
        "4 FINISH hot A1", "4 DONE hot",
        "END 4", "JOB vic CANCELLED 2 2 0 0", "JOB hot DONE 4 2 0 0",
        "MACHINE A1 4 2", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]
    # The cancelled job on the machine has no clean-up that reaches a queued job: no orphans that are cancelled, and
    # an overloaded station outsources the job that arrives, never a queued one. So the sentence is not there.
    ticks = section(spec, "Ticks")
    assert "PREEMPT <job> <machine>" in ticks and DISPATCH_RULE not in ticks


def test_dispatch_sentence_on_a_preempting_job_that_does_not_start_renders_only_when_a_rule_can_cause_it():
    split = {"split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"}}
    maxflow = {"limit": 30, "mode": "AFTER", "point": "START"}

    def has_sentence(preempt=True, **features):
        return DISPATCH_RULE in section(spec_of(rule="PRIORITY", preempt=preempt, features=features), "Ticks")
    assert has_sentence(**split, orphans={"mode": "CANCEL"}, cancel={"mode": "AFTER"})
    assert has_sentence(maxflow=maxflow, outsourcing={"limit": 2, "extra": 1, "pick": "LEAST"})
    assert not has_sentence(**split, orphans={"mode": "CANCEL"}, cancel={"mode": "NOW"})
    assert not has_sentence(**split, orphans={"mode": "ALONE"}, cancel={"mode": "AFTER"})
    assert not has_sentence(outsourcing={"limit": 2, "extra": 1, "pick": "LEAST"})
    assert not has_sentence(preempt=False, **split, orphans={"mode": "CANCEL"}, cancel={"mode": "AFTER"})


def test_hold_and_recall_without_preemption_mention_no_preempt():
    spec = spec_of(rule="FIFO", preempt=False, features={
        "hold": {"queued": "LEAVE", "busy": "LEAVE", "free_to": "TAIL"},
        "recall": {"rest": False, "to": "TAIL"},
    })
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A4
        RELEASE at=0 name=bb prio=5 route=A2
        HOLD at=1 name=aa
        FREE at=2 name=aa
        RECALL at=2 machine=A1
    """)
    # aa starts A4 on A1 at 0. At 1 the HOLD makes it leave the machine at once, with no FINISH, keeping its 3 ticks
    # left (Hold), and bb starts on A1. At 2 the FREE puts aa at the tail of the queue of A, then the RECALL takes bb
    # off A1 with its 1 tick left, and bb enters the queue at its tail (Recall). A1 can take a job in the same tick:
    # aa, first in queue order, starts and ends at 5; bb starts then and ends at 6. bb waited in the queue in the run
    # steps 0 and 2 to 4.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 RELEASE bb", "0 QUEUE bb A", "0 START aa A1",
        "1 HELD aa", "1 START bb A1",
        "2 FREED aa", "2 QUEUE aa A", "2 RECALLED bb A1", "2 QUEUE bb A", "2 START aa A1",
        "5 FINISH aa A1", "5 DONE aa", "5 START bb A1",
        "6 FINISH bb A1", "6 DONE bb",
        "END 6", "JOB aa DONE 5 4 0", "JOB bb DONE 6 2 4",
        "MACHINE A1 6 4", "MACHINE B1 0 0", "MACHINE C1 0 0",
    ]
    for title in ("Hold", "Recall"):
        assert "`PREEMPT`" not in section(spec, title)
        assert "`PREEMPT`" in section(spec.set(rule="PRIORITY", preempt=True), title)


def test_a_released_job_whose_due_date_is_its_release_tick_breaches_at_once():
    spec = spec_of(rule="FIFO", preempt=False, features={
        "duedates": {"preempt": False, "ties": "QUEUE"},
        "sla": {"grace": 0, "others": "OPEN"},
    })
    out = run(spec, """
        RELEASE at=0 name=aa prio=5 route=A3
        RELEASE at=1 name=bb prio=5 route=A1 due=1
    """)
    # With no grace the deadline of bb is its due date 1, the tick at which it is created: it has not terminated at
    # the end of the run step of tick 1, so it writes BREACH then (Service level). aa holds A1 until 3, so bb waits in
    # the queue in the run steps 1 and 2 and ends A1 at 4: its tardiness is 4 − 1 = 3, and it is missed, with the
    # lateness 3 as the worst.
    assert out == [
        "0 RELEASE aa", "0 QUEUE aa A", "0 START aa A1",
        "1 RELEASE bb", "1 QUEUE bb A", "1 BREACH bb",
        "3 FINISH aa A1", "3 DONE aa", "3 START bb A1",
        "4 FINISH bb A1", "4 DONE bb",
        "END 4", "JOB aa DONE 3 3 0 -", "JOB bb DONE 4 1 2 3",
        "MACHINE A1 4 2", "MACHINE B1 0 0", "MACHINE C1 0 0", "SLA 0 1 0 3",
    ]
    assert AT_DEADLINE in section(spec, "Service level")
    assert AT_DEADLINE not in section(spec.with_param("sla", "grace", 1), "Service level")


def test_a_child_created_at_its_deadline_breaches_in_that_tick():
    spec = spec_of(rule="FIFO", preempt=False, features={
        "split": {"queue": "TAIL", "prio": "SAME", "first": "JOB"},
        "duedates": {"preempt": False, "ties": "QUEUE"},
        "sla": {"grace": 1, "others": "OPEN"},
    })
    out = run(spec, """
        RELEASE at=0 name=kor prio=5 route=A3,S2,B1 due=2
    """)
    # The deadline of kor is 2 + 1 = 3. kor ends A3 at 3 and takes S2: its child kor.1 is created at 3 with the due
    # date 2, so its deadline is 3 too, the tick of its creation. kor, then kor.1, enter the queue of B; kor starts on
    # B1. At the end of the run step of 3 neither has terminated: BREACH kor, then BREACH kor.1, in creation order.
    # kor ends B1 at 4 and kor.1 at 5: tardiness 2 and 3, both missed, and the worst lateness is 5 − 2 = 3.
    assert out == [
        "0 RELEASE kor", "0 QUEUE kor A", "0 START kor A1",
        "3 FINISH kor A1", "3 SPLIT kor kor.1", "3 QUEUE kor B", "3 QUEUE kor.1 B", "3 START kor B1",
        "3 BREACH kor", "3 BREACH kor.1",
        "4 FINISH kor B1", "4 DONE kor", "4 START kor.1 B1",
        "5 FINISH kor.1 B1", "5 DONE kor.1",
        "END 5", "JOB kor DONE 4 4 0 2", "JOB kor.1 DONE 5 1 1 3",
        "MACHINE A1 3 1", "MACHINE B1 2 2", "MACHINE C1 0 0", "SLA 0 2 0 3",
    ]
    assert AT_DEADLINE in section(spec, "Service level")


def test_a_fixture_wait_that_ends_in_its_own_tick_has_no_run_steps():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", preempt=False, features={
        "fixtures": {"counts": [1, 1], "handoff": "FIFO"},
        "waitstats": {"count": "EVENTS", "ticks": "TOTAL"},
    })
    out = run(spec, """
        RELEASE at=0 name=yy prio=5 route=A1,F1,B3,R1,B1
        RELEASE at=0 name=xx prio=5 route=A3,F1,B1
    """)
    # yy ends A1 at 1, takes the free fixture of type 1 and starts B3 on B1; xx starts A3 on A1 at 1. Both end their
    # operations at 4, A1 first in machine order: xx finds the fixture held and waits, then yy returns it, so xx takes
    # it and its wait ends, before the run step of tick 4: the wait has no run steps (Wait statistics). xx enters the
    # queue of B and then yy does; xx starts first. At 5 xx finishes its route and returns the fixture (Termination);
    # yy then runs B1 and finishes at 6.
    assert out == [
        "0 RELEASE yy", "0 QUEUE yy A", "0 RELEASE xx", "0 QUEUE xx A", "0 START yy A1",
        "1 FINISH yy A1", "1 TAKE yy 1", "1 QUEUE yy B", "1 START xx A1", "1 START yy B1",
        "4 FINISH xx A1", "4 WAIT xx FIXTURE", "4 FINISH yy B1", "4 RETURN yy 1", "4 TAKE xx 1", "4 WAKE xx",
        "4 QUEUE xx B", "4 QUEUE yy B", "4 START xx B1",
        "5 FINISH xx B1", "5 DONE xx", "5 RETURN xx 1", "5 START yy B1",
        "6 FINISH yy B1", "6 DONE yy",
        "END 6", "JOB yy DONE 6 5 1", "JOB xx DONE 5 4 1",
        "MACHINE A1 4 2", "MACHINE B1 5 3", "MACHINE C1 0 0",
        "FIXTURE 1 1 0", "FIXTURE 2 1 0", "WAITS FIXTURE 1 0",
    ]
    assert "never enters the state `WAITING`" not in section(spec, "Wait statistics")
