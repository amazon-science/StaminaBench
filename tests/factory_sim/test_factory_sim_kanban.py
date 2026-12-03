"""Kanban: skipped jobs, the idle-machine exemption, the two counts, moving jobs and preemption, on hand-checked
workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_blocked_job_is_skipped_until_the_next_station_can_take_it():
    spec = spec_of(stations=(1, 1), features={"kanban": {"cards": 1, "count": "QUEUE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B4
        RELEASE at=0 name=bbb prio=5 route=B1
        RELEASE at=1 name=ccc prio=5 route=A1,B1
        RELEASE at=1 name=ddd prio=5 route=A2
    """)
    # From 1 to 3, B1 holds aaa and B's queue holds bbb, so ccc (next operation at B) cannot start, and ddd, which
    # has no next operation, starts instead. At 4 aaa leaves B1 in the completion step; when A is served, B1 holds
    # no job, so ccc starts, before bbb takes B1 when B is served.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa B1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A", "1 START ddd A1",
        "3 FINISH ddd A1", "3 DONE ddd",
        "4 FINISH aaa B1", "4 DONE aaa", "4 START ccc A1", "4 START bbb B1",
        "5 FINISH ccc A1", "5 QUEUE ccc B", "5 FINISH bbb B1", "5 DONE bbb", "5 START ccc B1",
        "6 FINISH ccc B1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 4 4 0", "JOB bbb DONE 5 1 4", "JOB ccc DONE 6 2 3", "JOB ddd DONE 3 2 0",
        "MACHINE A1 3 2", "MACHINE B1 6 3",
    ]


def test_count_with_machines_stops_preemption():
    spec = spec_of(stations=(1, 2), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"kanban": {"cards": 2, "count": "ALL"}})
    out = run(spec, """
        RELEASE at=0 name=bba prio=5 route=B3
        RELEASE at=0 name=bbb prio=5 route=B4
        RELEASE at=0 name=xxx prio=1 route=A5
        RELEASE at=1 name=yyy prio=9 route=A1,B1
        RELEASE at=1 name=zzz prio=8 route=A1
    """)
    # At 1 and 2 both machines of B hold jobs and B's queue is empty: 0 + 2 is not fewer than 2, so yyy, the first
    # in rule order, cannot start, preempts no one, and zzz does not preempt xxx either. At 3 bba left B1, so yyy
    # passes and preempts xxx (resume, tail). xxx then waits behind zzz.
    assert out == [
        "0 RELEASE bba", "0 QUEUE bba B", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE xxx", "0 QUEUE xxx A",
        "0 START xxx A1", "0 START bba B1", "0 START bbb B2",
        "1 RELEASE yyy", "1 QUEUE yyy A", "1 RELEASE zzz", "1 QUEUE zzz A",
        "3 FINISH bba B1", "3 DONE bba", "3 PREEMPT xxx A1", "3 QUEUE xxx A", "3 START yyy A1",
        "4 FINISH yyy A1", "4 QUEUE yyy B", "4 FINISH bbb B2", "4 DONE bbb", "4 START zzz A1", "4 START yyy B1",
        "5 FINISH zzz A1", "5 DONE zzz", "5 FINISH yyy B1", "5 DONE yyy", "5 START xxx A1",
        "7 FINISH xxx A1", "7 DONE xxx",
        "END 7", "JOB bba DONE 3 3 0", "JOB bbb DONE 4 4 0", "JOB xxx DONE 7 5 2", "JOB yyy DONE 5 2 2",
        "JOB zzz DONE 5 1 3", "MACHINE A1 7 4", "MACHINE B1 4 2", "MACHINE B2 4 1",
    ]


def test_moving_jobs_do_not_count_and_the_next_operation_skips_other_steps():
    spec = spec_of(stations=(1, 1), transfer=1, features={"kanban": {"cards": 1, "count": "QUEUE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B3
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=0 name=ccc prio=5 route=A1,W1,B1
    """)
    # At 0 A is served before B, so B1 holds no job yet and bbb starts. At 1 B1 holds aaa, but bbb is still moving
    # to B, so B's queue is empty and ccc (next operation B1, after W1) starts.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START bbb A1", "0 START aaa B1",
        "1 FINISH bbb A1", "1 WAIT bbb MOVE", "1 START ccc A1",
        "2 FINISH ccc A1", "2 WAIT ccc CURE", "2 WAKE bbb", "2 QUEUE bbb B",
        "3 FINISH aaa B1", "3 DONE aaa", "3 WAKE ccc", "3 WAIT ccc MOVE", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb", "4 WAKE ccc", "4 QUEUE ccc B", "4 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 2 1", "JOB ccc DONE 5 2 1",
        "MACHINE A1 2 2", "MACHINE B1 5 3",
    ]


def test_next_operation_at_its_own_station_and_preemption():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="HEAD", resume=False,
                   features={"kanban": {"cards": 1, "count": "QUEUE"}})
    out = run(spec, """
        RELEASE at=0 name=low prio=1 route=A4
        RELEASE at=1 name=top prio=9 route=A1,A1
    """)
    # At 1 A1 holds low and A's queue holds only top, whose next operation is at A: top itself is not counted, so 0
    # jobs are fewer than 1, and top preempts low (head, losing its progress). At 2 top's operation is its last, so
    # the rule does not apply.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT low A1", "1 QUEUE low A", "1 START top A1",
        "2 FINISH top A1", "2 QUEUE top A", "2 START top A1",
        "3 FINISH top A1", "3 DONE top", "3 START low A1",
        "7 FINISH low A1", "7 DONE low",
        "END 7", "JOB low DONE 7 5 2", "JOB top DONE 3 2 0", "MACHINE A1 7 4", "MACHINE B1 0 0",
    ]
    out = run(spec, """
        RELEASE at=0 name=low prio=1 route=A4
        RELEASE at=1 name=top prio=9 route=A1,A1
        RELEASE at=1 name=mid prio=5 route=A1
    """)
    # Now mid is in A's queue too: 1 job is not fewer than 1, so top cannot start or preempt, and mid, more urgent
    # than low, does not preempt instead. At 4 A1 holds no job and top starts.
    assert out == [
        "0 RELEASE low", "0 QUEUE low A", "0 START low A1",
        "1 RELEASE top", "1 QUEUE top A", "1 RELEASE mid", "1 QUEUE mid A",
        "4 FINISH low A1", "4 DONE low", "4 START top A1",
        "5 FINISH top A1", "5 QUEUE top A", "5 START top A1",
        "6 FINISH top A1", "6 DONE top", "6 START mid A1",
        "7 FINISH mid A1", "7 DONE mid",
        "END 7", "JOB low DONE 4 4 0", "JOB top DONE 6 2 3", "JOB mid DONE 7 1 5", "MACHINE A1 7 4",
        "MACHINE B1 0 0",
    ]


def test_a_start_earlier_in_the_dispatch_step_counts():
    spec = spec_of(stations=(1, 1), features={"kanban": {"cards": 1, "count": "QUEUE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=5 route=B1,A1
    """)
    # At 0 A is served first: aaa starts on A1, and bbb stays in A's queue. When B is served, A1 holds aaa and A's
    # queue holds bbb, so ccc cannot start. At 3 bbb starts on A1 first, and A's queue is empty, so ccc starts.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1", "3 START ccc B1",
        "4 FINISH ccc B1", "4 QUEUE ccc A",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 2 3", "JOB ccc DONE 6 2 4", "MACHINE A1 6 3",
        "MACHINE B1 1 1",
    ]


def test_kanban_smoke_and_witnesses():
    smoke(["kanban", "cadence", "conwip", "fixtures", "cancel", "setups"], n_specs=12, n_workloads=12, seed=2)
    found = witnessed_changes("kanban", n_specs=10)
    assert found.get("add", 0) >= 8, found
    # The keys are the summaries up to " now ": the change of cards, then the change of the count.
    for key in ("The kanban limit is", "The kanban limit"):
        assert found.get(key, 0) >= 7, (key, found)
