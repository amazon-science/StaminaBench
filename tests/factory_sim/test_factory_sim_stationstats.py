"""Station statistics on hand-checked workloads: starts as START events or as different jobs, the queue time, and
the longest queue at any moment or in the run steps, with a preemption."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

TWICE = """
    RELEASE at=0 name=aaa prio=5 route=A2,A1
    RELEASE at=0 name=bbb prio=5 route=A1
"""
# aaa runs A2 on A1 at 0 and 1, enters the queue of A again at 2 behind bbb and starts at 3; bbb runs at 2. The queue
# of A holds bbb in the run steps of 0 and 1 and aaa in that of 2: a queue time of 3. Right after the QUEUE events of
# 0 and of 2 it holds 2 jobs, and in every run step 1 job.
TWICE_EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
    "2 FINISH aaa A1", "2 QUEUE aaa A", "2 START bbb A1",
    "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
    "4 FINISH aaa A1", "4 DONE aaa",
    "END 4", "JOB aaa DONE 4 3 1", "JOB bbb DONE 3 1 2", "MACHINE A1 4 3",
]


def test_start_events_and_the_longest_queue_at_any_moment():
    spec = spec_of(stations=(1,), features={"stationstats": {"starts": "EVENTS", "longest": "ANY"}})
    assert run(spec, TWICE) == TWICE_EVENTS + ["STATION A 3 3 2"]


def test_different_jobs_and_the_longest_queue_in_the_run_steps():
    spec = spec_of(stations=(1,), features={"stationstats": {"starts": "JOBS", "longest": "RUN"}})
    # aaa started twice at A but counts once.
    assert run(spec, TWICE) == TWICE_EVENTS + ["STATION A 2 3 1"]


def test_a_preemption_holds_both_jobs_in_the_queue():
    workload = """
        RELEASE at=0 name=aaa prio=1 route=A3
        RELEASE at=1 name=bbb prio=9 route=A1
    """
    # bbb enters the empty queue at 1 and preempts aaa: aaa enters the queue before bbb leaves it, so the queue holds
    # 2 jobs at that moment, and 1 job (aaa) in the run step of 1. A1 has 3 START events.
    events = [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa",
        "END 4", "JOB aaa DONE 4 3 1", "JOB bbb DONE 2 1 0", "MACHINE A1 4 3",
    ]
    for longest, value in (("ANY", 2), ("RUN", 1)):
        spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, features={
            "stationstats": {"starts": "EVENTS", "longest": longest}})
        assert run(spec, workload) == events + [f"STATION A 3 1 {value}"]


def test_every_station_gets_a_line():
    spec = spec_of(stations=(1, 2, 1), features={"stationstats": {"starts": "EVENTS", "longest": "ANY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B2
        RELEASE at=0 name=bbb prio=5 route=B1
    """)
    # Both start at 0 on B1 and B2; A and C never see a job. The queue of B held 2 jobs right after bbb's QUEUE event,
    # and no job in a run step.
    assert out[-3:] == ["STATION A 0 0 0", "STATION B 2 0 2", "STATION C 0 0 0"]


def test_smoke_and_witnesses():
    smoke(["stationstats"], n_specs=8, n_workloads=10)
    smoke(["stationstats", "hold", "buffers", "outsourcing", "split", "breakdowns", "recall"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("stationstats")
    assert found.get("add", 0) >= 8, found
    assert found.get("The starts of a station", 0) >= 7, found
    assert found.get("The longest queue of a station is", 0) >= 7, found
