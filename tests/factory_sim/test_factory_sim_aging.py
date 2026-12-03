"""Aging: the age of queued and of waiting jobs, its resets (MACHINE, NEVER), the cap, and a preemption by an aged job,
on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def aging(period, cap, reset, ages="QUEUED"):
    return {"aging": {"period": period, "cap": cap, "reset": reset, "ages": ages}}


def test_an_aged_job_overtakes_a_more_urgent_one():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=aging(2, 2, "MACHINE"))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A4
        RELEASE at=0 name=bbb prio=3 route=A1
        RELEASE at=3 name=ccc prio=4 route=A1
    """)
    # aaa starts at 0. bbb ages in the run steps of 0 to 3 and has the age 4 at 4: 3 + min(2, 4 / 2) = 5. ccc entered
    # at 3 and has the age 1: 4 + 0 = 4. So bbb starts first at 4, although ccc has the more urgent priority.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "3 RELEASE ccc", "3 QUEUE ccc A",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 4 4 0", "JOB bbb DONE 5 1 4", "JOB ccc DONE 6 1 2", "MACHINE A1 6 3",
    ]


ACROSS = """
    RELEASE at=0 name=aaa prio=5 route=A5
    RELEASE at=0 name=bbb prio=2 route=A1,B1
    RELEASE at=0 name=ccc prio=5 route=B7
    RELEASE at=5 name=ddd prio=3 route=B1
"""


def test_never_keeps_the_age_across_stations():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=aging(2, 3, "NEVER"))
    # bbb waits at A in the run steps of 0 to 4, starts at 5 and enters the queue of B at 6. With NEVER its age is
    # its queue time: 6 at 7, so 2 + min(3, 6 / 2) = 5, while ddd, queued since 5, has 3 + 2 / 2 = 4: bbb starts.
    assert run(spec, ACROSS) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "5 FINISH aaa A1", "5 DONE aaa", "5 RELEASE ddd", "5 QUEUE ddd B", "5 START bbb A1",
        "6 FINISH bbb A1", "6 QUEUE bbb B",
        "7 FINISH ccc B1", "7 DONE ccc", "7 START bbb B1",
        "8 FINISH bbb B1", "8 DONE bbb", "8 START ddd B1",
        "9 FINISH ddd B1", "9 DONE ddd",
        "END 9", "JOB aaa DONE 5 5 0", "JOB bbb DONE 8 2 6", "JOB ccc DONE 7 7 0", "JOB ddd DONE 9 1 3",
        "MACHINE A1 6 2", "MACHINE B1 9 3",
    ]
    # With MACHINE, bbb's age went back to 0 when it left A1 at 6: at 7 it has the age 1, so 2, and ddd (4) starts
    # first.
    start = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=aging(2, 3, "MACHINE"))
    assert run(start, ACROSS)[15:] == [
        "7 FINISH ccc B1", "7 DONE ccc", "7 START ddd B1",
        "8 FINISH ddd B1", "8 DONE ddd", "8 START bbb B1",
        "9 FINISH bbb B1", "9 DONE bbb",
        "END 9", "JOB aaa DONE 5 5 0", "JOB bbb DONE 9 2 7", "JOB ccc DONE 7 7 0", "JOB ddd DONE 8 1 2",
        "MACHINE A1 6 2", "MACHINE B1 9 3",
    ]


CURED = """
    RELEASE at=0 name=aaa prio=5 route=A1,W3,A1
    RELEASE at=0 name=bbb prio=5 route=A6
    RELEASE at=3 name=ccc prio=4 route=A1
"""


def test_waiting_jobs_age_with_waiting():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=aging(1, 4, "MACHINE", "WAITING"))
    # aaa leaves A1 at 1 with the age 0 and cures from 1 to 4, ageing in the run steps of 1 to 3 as it waits, then in
    # the queue from 4 on: at 7 it has the age 6, so 5 + 4 = 9. ccc, queued since 3, has 4 + 4 = 8. aaa starts first.
    assert run(spec, CURED) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa CURE", "1 START bbb A1",
        "3 RELEASE ccc", "3 QUEUE ccc A",
        "4 WAKE aaa", "4 QUEUE aaa A",
        "7 FINISH bbb A1", "7 DONE bbb", "7 START aaa A1",
        "8 FINISH aaa A1", "8 DONE aaa", "8 START ccc A1",
        "9 FINISH ccc A1", "9 DONE ccc",
        "END 9", "JOB aaa DONE 8 2 3", "JOB bbb DONE 7 6 1", "JOB ccc DONE 9 1 5", "MACHINE A1 9 4",
    ]
    # With QUEUED, aaa does not age while it cures: at 7 it has the age 3, so 8, as ccc; they keep their queue order,
    # and ccc, which entered the queue first, starts first.
    queued = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=aging(1, 4, "MACHINE", "QUEUED"))
    assert run(queued, CURED)[12:] == [
        "7 FINISH bbb A1", "7 DONE bbb", "7 START ccc A1",
        "8 FINISH ccc A1", "8 DONE ccc", "8 START aaa A1",
        "9 FINISH aaa A1", "9 DONE aaa",
        "END 9", "JOB aaa DONE 9 2 4", "JOB bbb DONE 7 6 1", "JOB ccc DONE 8 1 4", "MACHINE A1 9 4",
    ]


HELD = """
    RELEASE at=0 name=aaa prio=5 route=A5
    RELEASE at=0 name=bbb prio=3 route=A1
    RELEASE at=1 name=ccc prio=3 route=A1
    HOLD at=3 name=bbb
    FREE at=4 name=bbb
"""


def test_a_held_job_keeps_its_age_and_does_not_age():
    features = {"hold": {"queued": "LEAVE", "busy": "LEAVE", "free_to": "TAIL"},
                **aging(1, 4, "MACHINE", "WAITING")}
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=features)
    # bbb has the age 3 when it leaves its queue at 3, held. In the state HELD it does not age, and it keeps its age:
    # it enters the queue again at 4 with the age 3 and has 4 at 5, as ccc, queued since 1. Both have 3 + 4 = 7 and
    # keep their queue order: ccc starts first.
    assert run(spec, HELD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A",
        "3 HELD bbb", "4 FREED bbb", "4 QUEUE bbb A",
        "5 FINISH aaa A1", "5 DONE aaa", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc", "6 START bbb A1",
        "7 FINISH bbb A1", "7 DONE bbb",
        "END 7", "JOB aaa DONE 5 5 0", "JOB bbb DONE 7 1 5", "JOB ccc DONE 6 1 4", "MACHINE A1 7 3",
    ]


def test_an_aged_job_preempts_and_the_preempted_job_starts_with_the_age_0():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, preempted_to="TAIL", resume=True,
                   features=aging(2, 2, "MACHINE"))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A6
        RELEASE at=0 name=bbb prio=4 route=A1
    """)
    # bbb has 4 + ⌊a / 2⌋: 5 at 2 and 3, which does not preempt aaa (5, age 0), and 6 at 4, which does. aaa keeps its
    # progress (2 ticks left) and enters the queue with the age 0, as it left its machine; bbb keeps its age 4 on the
    # machine, so aaa (5) does not preempt it back.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "4 PREEMPT aaa A1", "4 QUEUE aaa A", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START aaa A1",
        "7 FINISH aaa A1", "7 DONE aaa",
        "END 7", "JOB aaa DONE 7 6 1", "JOB bbb DONE 5 1 4", "MACHINE A1 7 3",
    ]


def test_low_urgency_raises_toward_1():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, urgent="LOW", features=aging(1, 3, "MACHINE"))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A3
        RELEASE at=0 name=bbb prio=6 route=A1
        RELEASE at=2 name=ccc prio=4 route=A1
    """)
    # A smaller number is more urgent. At 3, bbb has the age 3: max(1, 6 − 3) = 3, and ccc the age 1: 4 − 1 = 3. They
    # are equally urgent and keep their queue order: bbb starts first.
    assert out[7:10] == ["3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1"]


def test_aging_smoke_and_witnesses():
    smoke(["aging"], n_specs=8, n_workloads=10)
    smoke(["aging", "hold", "qtime", "outsourcing", "reroute", "fixtures", "split", "buffers"], n_specs=8,
          n_workloads=10, seed=3)
    # Aging only changes the urgency of jobs, which the core reads under the rule PRIORITY alone: the specs with
    # another rule and no feature that reads urgency have no witness.
    found = witnessed_changes("aging", n_specs=10)
    assert found.get("add", 0) >= 4, found
    assert found.get("The age of a job", 0) >= 5, found
    assert found.get("Jobs", 0) >= 4, found
