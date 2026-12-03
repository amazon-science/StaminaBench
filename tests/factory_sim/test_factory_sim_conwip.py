"""WIP limit: the waitlist, admissions when a job terminates or starts its last operation, the order of admission, and
its meeting with cadence and cancel, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_waitlist_admitted_in_fifo_order_when_jobs_terminate():
    spec = spec_of(stations=(1, 1), features={"conwip": {"limit": 2, "pick": "FIFO", "free": "END"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=B3
        RELEASE at=0 name=ccc prio=1 route=A1
        RELEASE at=1 name=ddd prio=9 route=B1
    """)
    # aaa and bbb fill the limit of 2; ccc and ddd are waitlisted. When aaa terminates at 2, ccc is admitted in its
    # clean-up. At 3 the completion step handles A1 first: ccc's DONE admits ddd, which enters B before bbb's FINISH
    # on B1, and ddd starts on B1 in the dispatch step.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 WAITLIST ccc",
        "0 START aaa A1", "0 START bbb B1",
        "1 RELEASE ddd", "1 WAITLIST ddd",
        "2 FINISH aaa A1", "2 DONE aaa", "2 ADMIT ccc", "2 QUEUE ccc A", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 ADMIT ddd", "3 QUEUE ddd B", "3 FINISH bbb B1", "3 DONE bbb",
        "3 START ddd B1",
        "4 FINISH ddd B1", "4 DONE ddd",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 3 0", "JOB ccc DONE 3 1 0", "JOB ddd DONE 4 1 0",
        "MACHINE A1 3 2", "MACHINE B1 4 2",
    ]


def test_last_operation_frees_the_limit_in_the_dispatch_step_most_urgent_first():
    spec = spec_of(stations=(1, 2), features={"conwip": {"limit": 2, "pick": "PRIORITY", "free": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B2
        RELEASE at=0 name=bbb prio=5 route=A2,B1
        RELEASE at=0 name=ccc prio=3 route=B1
        RELEASE at=0 name=ddd prio=7 route=A1
    """)
    # ccc and ddd are waitlisted at 0. At 1 aaa starts its last operation on B1 and leaves the factory: ddd (7) is
    # more urgent than ccc (3) and is admitted, but A was already served in that dispatch step, so ddd waits. At 3
    # ddd starts its only operation, its last, on A1: ccc is admitted into B, which is served after A in the same
    # step, and starts on B2 after bbb took B1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 WAITLIST ccc",
        "0 RELEASE ddd", "0 WAITLIST ddd", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1", "1 ADMIT ddd", "1 QUEUE ddd A",
        "3 FINISH bbb A1", "3 QUEUE bbb B", "3 FINISH aaa B1", "3 DONE aaa", "3 START ddd A1", "3 ADMIT ccc",
        "3 QUEUE ccc B", "3 START bbb B1", "3 START ccc B2",
        "4 FINISH ddd A1", "4 DONE ddd", "4 FINISH bbb B1", "4 DONE bbb", "4 FINISH ccc B2", "4 DONE ccc",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 3 1", "JOB ccc DONE 4 1 0", "JOB ddd DONE 4 1 2",
        "MACHINE A1 4 3", "MACHINE B1 3 2", "MACHINE B2 1 1",
    ]


def test_deferred_jobs_reach_the_limit_when_launched_and_cancels_free_it():
    spec = spec_of(stations=(1,), features={
        "cancel": {"mode": "NOW"}, "cadence": {"period": 2, "pick": "FIFO", "point": "START"},
        "conwip": {"limit": 2, "pick": "FIFO", "free": "END"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=1 name=ccc prio=5 route=A1
        RELEASE at=1 name=ddd prio=5 route=A1
        CANCEL at=2 name=ccc
        CANCEL at=2 name=aaa
    """)
    # ccc and ddd are deferred at 1 and launched at the start of tick 2, when aaa and bbb fill the limit: each is
    # waitlisted right after its LAUNCH. The cancel of the waitlisted ccc frees nothing; the cancel of aaa, on A1,
    # frees the limit, and ddd is admitted in aaa's clean-up.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 DEFER ccc 2", "1 RELEASE ddd", "1 DEFER ddd 2",
        "2 LAUNCH ccc", "2 WAITLIST ccc", "2 LAUNCH ddd", "2 WAITLIST ddd", "2 CANCELLED ccc", "2 CANCELLED aaa",
        "2 ADMIT ddd", "2 QUEUE ddd A", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ddd A1",
        "4 FINISH ddd A1", "4 DONE ddd",
        "END 4", "JOB aaa CANCELLED 2 2 0", "JOB bbb DONE 3 1 2", "JOB ccc CANCELLED 2 0 0", "JOB ddd DONE 4 1 1",
        "MACHINE A1 4 3",
    ]


def test_last_operation_with_preemption_and_setups_leaves_the_factory_once():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"setups": {"ticks": 1, "first": False},
                             "conwip": {"limit": 1, "pick": "FIFO", "free": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=2 route=A2 fam=2
        RELEASE at=0 name=bbb prio=8 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=2 name=ddd prio=1 route=A1
        RELEASE at=3 name=eee prio=9 route=A1 fam=2
    """)
    # Limit 1. At 0 aaa starts its last operation and leaves the factory: bbb is admitted into A, the station being
    # served, preempts aaa and starts; its SETUP comes before it leaves the factory and admits ccc. At 3 aaa starts
    # its last operation again but does not leave the factory again, so eee stays waitlisted until ddd starts at 6;
    # then eee is admitted and preempts ddd in the same dispatch step.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 WAITLIST bbb", "0 RELEASE ccc", "0 WAITLIST ccc",
        "0 START aaa A1", "0 ADMIT bbb", "0 QUEUE bbb A", "0 PREEMPT aaa A1", "0 QUEUE aaa A", "0 START bbb A1",
        "0 SETUP A1 1", "0 ADMIT ccc", "0 QUEUE ccc A",
        "2 FINISH bbb A1", "2 DONE bbb", "2 RELEASE ddd", "2 WAITLIST ddd", "2 START ccc A1", "2 ADMIT ddd",
        "2 QUEUE ddd A",
        "3 FINISH ccc A1", "3 DONE ccc", "3 RELEASE eee", "3 WAITLIST eee", "3 START aaa A1", "3 SETUP A1 2",
        "6 FINISH aaa A1", "6 DONE aaa", "6 START ddd A1", "6 SETUP A1 1", "6 ADMIT eee", "6 QUEUE eee A",
        "6 PREEMPT ddd A1", "6 QUEUE ddd A", "6 START eee A1", "6 SETUP A1 2",
        "8 FINISH eee A1", "8 DONE eee", "8 START ddd A1", "8 SETUP A1 1",
        "10 FINISH ddd A1", "10 DONE ddd",
        "END 10", "JOB aaa DONE 6 2 3", "JOB bbb DONE 2 1 0", "JOB ccc DONE 3 1 2", "JOB ddd DONE 10 1 6",
        "JOB eee DONE 8 1 0", "MACHINE A1 6 7", "SETUPS A1 1 5",
    ]


def test_clean_up_order_pending_cancel_and_admission_at_a_tick_that_is_not_a_multiple():
    spec = spec_of(stations=(1, 1), wake_first=False, features={
        "fixtures": {"counts": [1, 1], "handoff": "FIFO"}, "cancel": {"mode": "AFTER"},
        "cadence": {"period": 2, "pick": "FIFO", "point": "COMMANDS"},
        "conwip": {"limit": 2, "pick": "FIFO", "free": "END"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,A2
        RELEASE at=0 name=bbb prio=5 route=B1,F1,B1
        RELEASE at=1 name=ccc prio=5 route=B1
        RELEASE at=1 name=ddd prio=5 route=A1
        CANCEL at=2 name=aaa
    """)
    # ccc and ddd are deferred until 2 and waitlisted right after their LAUNCH (aaa and bbb fill the limit). aaa's
    # cancel is pending until its FINISH at 3. In aaa's clean-up the fixture comes first: bbb takes it, wakes and
    # enters B; then aaa leaves the factory and ccc is admitted at 3, which is not a multiple of 2, and enters B at
    # once, behind bbb.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa A", "1 FINISH bbb B1", "1 WAIT bbb FIXTURE",
        "1 RELEASE ccc", "1 DEFER ccc 2", "1 RELEASE ddd", "1 DEFER ddd 2", "1 START aaa A1",
        "2 CANCEL_PENDING aaa", "2 LAUNCH ccc", "2 WAITLIST ccc", "2 LAUNCH ddd", "2 WAITLIST ddd",
        "3 FINISH aaa A1", "3 CANCELLED aaa", "3 RETURN aaa 1", "3 TAKE bbb 1", "3 WAKE bbb", "3 QUEUE bbb B",
        "3 ADMIT ccc", "3 QUEUE ccc B", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb", "4 RETURN bbb 1", "4 ADMIT ddd", "4 QUEUE ddd A", "4 START ddd A1",
        "4 START ccc B1",
        "5 FINISH ddd A1", "5 DONE ddd", "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa CANCELLED 3 3 0", "JOB bbb DONE 4 2 0", "JOB ccc DONE 5 1 1", "JOB ddd DONE 5 1 0",
        "MACHINE A1 4 3", "MACHINE B1 3 3", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_a_pending_cancel_that_ends_at_a_preemption_admits_in_the_dispatch_step():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, urgent="HIGH", features={
        "cancel": {"mode": "AFTER"}, "conwip": {"limit": 2, "pick": "FIFO", "free": "END"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=1 route=A3
        CANCEL at=1 name=aaa
        RELEASE at=1 name=ccc prio=7 route=A1
        RELEASE at=1 name=ddd prio=3 route=B1
        RELEASE at=1 name=fff prio=3 route=A1
    """)
    # At 1 aaa's cancel is pending, ccc fills the limit of 2, and ddd and fff are waitlisted. In the dispatch step
    # ccc preempts aaa, whose cancel then ends: aaa leaves the factory in its clean-up, ddd is admitted into B, and
    # only then ccc starts on A1. B is served after A, so ddd starts in the same dispatch step.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 CANCEL_PENDING aaa", "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 WAITLIST ddd",
        "1 RELEASE fff", "1 WAITLIST fff", "1 PREEMPT aaa A1", "1 CANCELLED aaa", "1 ADMIT ddd", "1 QUEUE ddd B",
        "1 START ccc A1", "1 START ddd B1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 ADMIT fff", "2 QUEUE fff A", "2 FINISH ddd B1", "2 DONE ddd",
        "2 START fff A1",
        "3 FINISH fff A1", "3 DONE fff",
        "END 3", "JOB aaa CANCELLED 1 1 0", "JOB ccc DONE 2 1 0", "JOB ddd DONE 2 1 0", "JOB fff DONE 3 1 0",
        "MACHINE A1 3 3", "MACHINE B1 1 1",
    ]


def test_admission_by_a_cancel_and_a_wakeup_in_either_order():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1,W2,A1
        RELEASE at=0 name=bbb prio=5 route=A5
        RELEASE at=0 name=ccc prio=5 route=A1
        CANCEL at=3 name=bbb
    """
    features = {"cancel": {"mode": "NOW"}, "conwip": {"limit": 2, "pick": "FIFO", "free": "END"}}
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 WAITLIST ccc",
            "0 START aaa A1", "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1"]
    # At 3 aaa's cure ends and the cancel of bbb, on A1, admits ccc. With the wakeups step first, aaa enters A
    # before ccc and starts first; with the commands step first, ccc does.
    out = run(spec_of(stations=(1,), wake_first=True, features=features), workload)
    assert out == head + [
        "3 WAKE aaa", "3 QUEUE aaa A", "3 CANCELLED bbb", "3 ADMIT ccc", "3 QUEUE ccc A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 4 2 0", "JOB bbb CANCELLED 3 2 1", "JOB ccc DONE 5 1 1", "MACHINE A1 5 4",
    ]
    out = run(spec_of(stations=(1,), wake_first=False, features=features), workload)
    assert out == head + [
        "3 CANCELLED bbb", "3 ADMIT ccc", "3 QUEUE ccc A", "3 WAKE aaa", "3 QUEUE aaa A", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 2 1", "JOB bbb CANCELLED 3 2 1", "JOB ccc DONE 4 1 0", "MACHINE A1 5 4",
    ]


def test_conwip_smoke_and_witnesses():
    smoke(["conwip", "cadence", "kanban", "fixtures", "cancel", "setups"], n_specs=12, n_workloads=12, seed=1)
    found = witnessed_changes("conwip", n_specs=10)
    assert found.get("add", 0) >= 8, found
    for prefix in ("The WIP limit", "When a job leaves the factory", "A job"):
        assert sum(v for k, v in found.items() if k.startswith(prefix)) >= 7, (prefix, found)
