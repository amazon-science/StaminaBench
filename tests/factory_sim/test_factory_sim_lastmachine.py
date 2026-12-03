"""Last machine on hand-checked workloads: the machine choice of a job that comes back, waiting for the last machine,
a preempted job that waits for the machine it was preempted from."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_job_coming_back_takes_its_last_machine():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1,B1,A1
    """
    # bbb's last machine at A is A2. When it comes back at 2, A1 and A2 are idle (both since 1): the core choice,
    # LOWEST or IDLE, would give A1, but bbb starts on A2.
    for pick in ("LOWEST", "IDLE"):
        spec = spec_of(stations=(2, 1), machine_pick=pick, features={"lastmachine": {"wait": False}})
        assert run(spec, workload) == [
            "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
            "1 FINISH aaa A1", "1 DONE aaa", "1 FINISH bbb A2", "1 QUEUE bbb B", "1 START bbb B1",
            "2 FINISH bbb B1", "2 QUEUE bbb A", "2 START bbb A2",
            "3 FINISH bbb A2", "3 DONE bbb",
            "END 3", "JOB aaa DONE 1 1 0", "JOB bbb DONE 3 3 0", "MACHINE A1 1 1", "MACHINE A2 2 2",
            "MACHINE B1 1 1",
        ], pick


WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A1,B1,A1
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=1 name=ccc prio=5 route=A3
    RELEASE at=2 name=ddd prio=5 route=A1
"""


def test_busy_last_machine_without_waiting():
    spec = spec_of(stations=(2, 1), features={"lastmachine": {"wait": False}})
    # aaa comes back to A at 2; its last machine A1 holds ccc (until 4), so it starts on A2, and ddd waits for A2.
    assert run(spec, WORKLOAD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 FINISH bbb A2", "1 DONE bbb", "1 RELEASE ccc", "1 QUEUE ccc A",
        "1 START ccc A1", "1 START aaa B1",
        "2 FINISH aaa B1", "2 QUEUE aaa A", "2 RELEASE ddd", "2 QUEUE ddd A", "2 START aaa A2",
        "3 FINISH aaa A2", "3 DONE aaa", "3 START ddd A2",
        "4 FINISH ccc A1", "4 DONE ccc", "4 FINISH ddd A2", "4 DONE ddd",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 1 1 0", "JOB ccc DONE 4 3 0", "JOB ddd DONE 4 1 1",
        "MACHINE A1 4 2", "MACHINE A2 3 3", "MACHINE B1 1 1",
    ]


def test_busy_last_machine_with_waiting():
    spec = spec_of(stations=(2, 1), features={"lastmachine": {"wait": True}})
    # aaa can start only on A1, which ccc holds until 4: it stays in the queue, and ddd, after it in rule order,
    # takes the idle A2 at 2. aaa starts on A1 at 4. A1 processes aaa at 0, ccc at 1 to 3 and aaa at 4: busy 5.
    assert run(spec, WORKLOAD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 START bbb A2",
        "1 FINISH aaa A1", "1 QUEUE aaa B", "1 FINISH bbb A2", "1 DONE bbb", "1 RELEASE ccc", "1 QUEUE ccc A",
        "1 START ccc A1", "1 START aaa B1",
        "2 FINISH aaa B1", "2 QUEUE aaa A", "2 RELEASE ddd", "2 QUEUE ddd A", "2 START ddd A2",
        "3 FINISH ddd A2", "3 DONE ddd",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2", "JOB bbb DONE 1 1 0", "JOB ccc DONE 4 3 0", "JOB ddd DONE 3 1 0",
        "MACHINE A1 5 3", "MACHINE A2 2 2", "MACHINE B1 1 1",
    ]


def test_preempted_job_waits_for_the_machine_it_was_preempted_from():
    spec = spec_of(stations=(2,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="HEAD", resume=True,
                   features={"lastmachine": {"wait": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=low prio=1 route=A3
        RELEASE at=1 name=top prio=9 route=A3
    """)
    # top preempts low on A2 at 1; low's last machine at A stays A2. At 2, A1 is idle but low can start only on A2,
    # and it cannot preempt top there (top is more urgent). low starts on A2 again at 4 with its 2 ticks left.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE low", "0 QUEUE low A", "0 START aaa A1", "0 START low A2",
        "1 RELEASE top", "1 QUEUE top A", "1 PREEMPT low A2", "1 QUEUE low A", "1 START top A2",
        "2 FINISH aaa A1", "2 DONE aaa",
        "4 FINISH top A2", "4 DONE top", "4 START low A2",
        "6 FINISH low A2", "6 DONE low",
        "END 6", "JOB aaa DONE 2 2 0", "JOB low DONE 6 3 3", "JOB top DONE 4 3 0", "MACHINE A1 2 1",
        "MACHINE A2 6 3",
    ]


def test_lastmachine_smoke_and_witnesses():
    smoke(["lastmachine"], n_specs=8, n_workloads=10)
    smoke(["lastmachine", "eligibility", "speeds", "warmup", "setups", "cancel"], n_specs=8, n_workloads=10, seed=4)
    found = witnessed_changes("lastmachine", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A job whose last machine at a station holds another job", 0) >= 6, found
