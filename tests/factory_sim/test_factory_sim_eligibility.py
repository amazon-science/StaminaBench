"""Eligibility on hand-checked workloads: the key `only`, a station without a machine of that number, preemption
limited to the machines a job can start on."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_restricted_job_skipped_while_its_machine_is_busy():
    spec = spec_of(stations=(2,), features={"eligibility": {"missing": "ANY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2 only=2
        RELEASE at=0 name=bbb prio=5 route=A2 only=2
        RELEASE at=0 name=ccc prio=5 route=A1
    """)
    # aaa can start only on A2 and takes it; bbb cannot start on A1, so ccc, after it in rule order, starts there.
    # At 1, A1 is idle again but bbb still cannot start on it; it starts on A2 when aaa leaves it at 2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A2", "0 START ccc A1",
        "1 FINISH ccc A1", "1 DONE ccc",
        "2 FINISH aaa A2", "2 DONE aaa", "2 START bbb A2",
        "4 FINISH bbb A2", "4 DONE bbb",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 4 2 2", "JOB ccc DONE 1 1 0", "MACHINE A1 1 1",
        "MACHINE A2 4 2",
    ]


def test_station_without_a_machine_of_the_number():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A2,B1 only=3
        RELEASE at=0 name=bbb prio=5 route=A1
    """
    # A has 2 machines and B 1, so neither has a machine of number 3. With LAST, aaa can start only on A2 (and B1);
    # bbb takes A1.
    last = spec_of(stations=(2, 1), features={"eligibility": {"missing": "LAST"}})
    assert run(last, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A2", "0 START bbb A1",
        "1 FINISH bbb A1", "1 DONE bbb",
        "2 FINISH aaa A2", "2 QUEUE aaa B", "2 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa",
        "END 3", "JOB aaa DONE 3 3 0", "JOB bbb DONE 1 1 0", "MACHINE A1 1 1", "MACHINE A2 2 1", "MACHINE B1 1 1",
    ]
    # With ANY, aaa can start on every machine of A and takes A1, the first idle one in machine order.
    any_ = spec_of(stations=(2, 1), features={"eligibility": {"missing": "ANY"}})
    assert run(any_, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH bbb A2", "1 DONE bbb",
        "2 FINISH aaa A1", "2 QUEUE aaa B", "2 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa",
        "END 3", "JOB aaa DONE 3 3 0", "JOB bbb DONE 1 1 0", "MACHINE A1 2 1", "MACHINE A2 1 1", "MACHINE B1 1 1",
    ]


def test_preemption_only_on_a_machine_the_job_can_start_on():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"eligibility": {"missing": "ANY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A3
        RELEASE at=0 name=bbb prio=1 route=A3
        RELEASE at=1 name=top prio=9 route=A1 only=1
    """)
    # top can start only on A1, so it preempts aaa there (prio 4), not bbb (prio 1), the least urgent job of A. The
    # dispatch step repeats: aaa, now first in the queue and unrestricted, can start on neither machine but preempts
    # bbb, the least urgent job on a machine it can start on, and starts on A2 with its 2 ticks left (ends at 3).
    # bbb, with 2 ticks left, cannot preempt anyone, and starts on A1 when top ends at 2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START top A1",
        "1 PREEMPT bbb A2", "1 QUEUE bbb A", "1 START aaa A2",
        "2 FINISH top A1", "2 DONE top", "2 START bbb A1",
        "3 FINISH aaa A2", "3 DONE aaa",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 3 1", "JOB top DONE 2 1 0", "MACHINE A1 4 3",
        "MACHINE A2 3 2",
    ]


def test_preempted_restricted_job_does_not_preempt_elsewhere():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="LOW", preempted_to="HEAD", resume=False,
                   features={"eligibility": {"missing": "LAST"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A3 only=2
        RELEASE at=0 name=bbb prio=7 route=A3
        RELEASE at=1 name=top prio=2 route=A2 only=3
    """)
    # A smaller number is more urgent. aaa can start only on A2, bbb takes A1. A has no machine of number 3, so top
    # can start only on A2, the last machine of A: it preempts aaa (4) there, not bbb (7), the least urgent job of A.
    # aaa loses its progress (3 ticks left again), enters the queue at its head and can start only on A2, which top
    # holds: it preempts nobody, although bbb on A1 is less urgent than aaa. At 3, bbb and top end; aaa starts on A2
    # (A1 is idle too) and ends at 6.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A2", "0 START bbb A1",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT aaa A2", "1 QUEUE aaa A", "1 START top A2",
        "3 FINISH bbb A1", "3 DONE bbb", "3 FINISH top A2", "3 DONE top", "3 START aaa A2",
        "6 FINISH aaa A2", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 4 2", "JOB bbb DONE 3 3 0", "JOB top DONE 3 2 0", "MACHINE A1 3 1",
        "MACHINE A2 6 3",
    ]


def test_no_preemption_when_the_first_job_cannot_preempt_on_its_machine():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"eligibility": {"missing": "ANY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=9 route=A3
        RELEASE at=0 name=bbb prio=1 route=A3
        RELEASE at=1 name=top prio=7 route=A1 only=1
        RELEASE at=1 name=mid prio=5 route=A1
    """)
    # top is first in rule order and can start only on A1, whose job aaa (9) is more urgent: no preemption, and mid
    # does not preempt bbb on A2 either. Both start when A1 and A2 are free at 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 RELEASE top", "1 QUEUE top A", "1 RELEASE mid", "1 QUEUE mid A",
        "3 FINISH aaa A1", "3 DONE aaa", "3 FINISH bbb A2", "3 DONE bbb", "3 START top A1", "3 START mid A2",
        "4 FINISH top A1", "4 DONE top", "4 FINISH mid A2", "4 DONE mid",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 3 3 0", "JOB top DONE 4 1 2", "JOB mid DONE 4 1 2",
        "MACHINE A1 4 2", "MACHINE A2 4 2",
    ]


def test_eligibility_smoke_and_witnesses():
    smoke(["eligibility"], n_specs=8, n_workloads=10)
    smoke(["eligibility", "lastmachine", "setups", "cancel", "fixtures"], n_specs=8, n_workloads=10, seed=3)
    found = witnessed_changes("eligibility", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("At a station without a machine of its number, a restricted job", 0) >= 5, found


def test_preempted_job_starts_on_the_idle_machine_that_the_preempting_job_cannot_take():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=vic prio=3 route=A4
        RELEASE at=1 name=top prio=9 route=A2 only=2
    """
    # At 1, A1 is idle but top can start only on A2: no job can start on an idle machine, so top preempts vic on A2.
    # The dispatch step repeats: vic can start on the idle A1 and starts there at once, with its 3 ticks left, so it
    # never waits a run step in the queue and ends at 4.
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"eligibility": {"missing": "ANY"}})
    assert run(spec, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE vic", "0 QUEUE vic A", "0 START aaa A1", "0 START vic A2",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT vic A2", "1 QUEUE vic A",
        "1 START top A2", "1 START vic A1",
        "3 FINISH top A2", "3 DONE top",
        "4 FINISH vic A1", "4 DONE vic",
        "END 4", "JOB aaa DONE 1 1 0", "JOB vic DONE 4 4 0", "JOB top DONE 3 2 0", "MACHINE A1 4 2",
        "MACHINE A2 3 2",
    ]
    # When a job waits for its last machine, vic, preempted from A2, can start only on A2: it stays in the queue at
    # 1 and 2 while A1 is idle, cannot preempt top (more urgent), and starts on A2 when top ends at 3; it ends at 6.
    waits = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                    features={"eligibility": {"missing": "ANY"}, "lastmachine": {"wait": True}})
    assert run(waits, workload) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE vic", "0 QUEUE vic A", "0 START aaa A1", "0 START vic A2",
        "1 FINISH aaa A1", "1 DONE aaa", "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT vic A2", "1 QUEUE vic A",
        "1 START top A2",
        "3 FINISH top A2", "3 DONE top", "3 START vic A2",
        "6 FINISH vic A2", "6 DONE vic",
        "END 6", "JOB aaa DONE 1 1 0", "JOB vic DONE 6 4 2", "JOB top DONE 3 2 0", "MACHINE A1 1 1",
        "MACHINE A2 6 3",
    ]
