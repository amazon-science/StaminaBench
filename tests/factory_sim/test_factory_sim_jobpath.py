"""Job paths on hand-checked workloads: machines and stations, repeats written or left out, a restart after a
preemption, and a job that never started."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2,A1,B1,A1
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=B3
"""
# The machine choice is the machine idle the longest. At 0, aaa starts on A1, bbb on A2 and ccc on B1. bbb is done at
# 1. At 2 aaa ends its first operation and enters the queue of A again: A1 is idle since 2 and A2 since 1, so it
# starts on A2. At 3 it enters the queue of B; ccc is done at 3 too, and aaa starts on B1. At 4 it comes back to A,
# where A1 is idle since 2 and A2 since 3: it starts on A1. Its START events are on A1, A2, B1 and A1.


def spec(unit, repeats):
    return spec_of(stations=(2, 1), machine_pick="IDLE",
                   features={"jobpath": {"unit": unit, "repeats": repeats}})


def jobs(spec, workload=WORKLOAD):
    return [line for line in run(spec, workload) if line.startswith("JOB ")]


def test_machines_every_item():
    assert jobs(spec("MACHINE", "ALL")) == ["JOB aaa DONE 5 5 0 A1+A2+B1+A1", "JOB bbb DONE 1 1 0 A2",
                                             "JOB ccc DONE 3 3 0 B1"]


def test_machines_once():
    # No two consecutive machines are the same: the path is the same.
    assert jobs(spec("MACHINE", "ONCE"))[0] == "JOB aaa DONE 5 5 0 A1+A2+B1+A1"


def test_stations_every_item_and_once():
    assert jobs(spec("STATION", "ALL")) == ["JOB aaa DONE 5 5 0 A+A+B+A", "JOB bbb DONE 1 1 0 A",
                                             "JOB ccc DONE 3 3 0 B"]
    assert jobs(spec("STATION", "ONCE"))[0] == "JOB aaa DONE 5 5 0 A+B+A"


def test_restart_after_preemption_and_no_start():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"cancel": {"mode": "NOW"}, "jobpath": {"unit": "MACHINE", "repeats": "ALL"}})
    workload = """
        RELEASE at=0 name=low prio=2 route=A3
        RELEASE at=1 name=hig prio=8 route=A1
        RELEASE at=1 name=zed prio=1 route=A1
        CANCEL at=1 name=zed
    """
    # low starts at 0; at 1 hig preempts it, and zed is cancelled in the queue before the dispatch step, without a
    # START. hig is done at 2, and low starts again on A1 and is done at 4.
    assert jobs(spec, workload) == ["JOB low DONE 4 3 1 A1+A1", "JOB hig DONE 2 1 0 A1",
                                    "JOB zed CANCELLED 1 0 0 -"]
    once = spec.with_param("jobpath", "repeats", "ONCE")
    assert jobs(once, workload)[0] == "JOB low DONE 4 3 1 A1"


def test_smoke_and_witnesses():
    smoke(["jobpath"], n_specs=8, n_workloads=10)
    smoke(["jobpath", "split", "join", "replace", "recall", "breakdowns", "outsourcing", "alternates", "reroute"],
          n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("jobpath")
    assert found.get("add", 0) >= 8, found
    assert found.get("The path of a job", 0) >= 16, found  # its unit and its repeats
