"""Job ranking on hand-checked workloads: the three measures, the two tie-breaks, the number of lines, and the jobs
that are not ranked."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=tov prio=5 route=A3
    RELEASE at=0 name=bab prio=5 route=A1
    RELEASE at=1 name=zed prio=5 route=B1,W2,B1
    RELEASE at=2 name=mil prio=5 route=A1
"""
# tov runs on A1 from 0 to 3; bab waits in the queue at 0, 1 and 2, starts at 3 and is done at 4; mil waits at 2 and 3
# and runs at 4. zed runs on B1 at 1, cures from 2 to 4 and runs again at 4.
# Flow (finish - creation): tov 3, bab 4, zed 5 - 1 = 4, mil 5 - 2 = 3.
# Queue: tov 0, bab 3, zed 0, mil 2.
# Idle (flow - work - queue): tov 3 - 3 - 0 = 0, bab 4 - 1 - 3 = 0, zed 4 - 2 - 0 = 2, mil 3 - 1 - 2 = 0.
JOBS = ["JOB tov DONE 3 3 0", "JOB bab DONE 4 1 3", "JOB zed DONE 5 2 0", "JOB mil DONE 5 1 2",
        "MACHINE A1 5 3", "MACHINE B1 2 2"]


def spec(k, measure, ties):
    return spec_of(stations=(1, 1), features={"ranking": {"k": k, "measure": measure, "ties": ties}})


def ranks(spec, workload=WORKLOAD):
    out = run(spec, workload)
    return out[out.index("END 5") + 1:]


def test_flow_times_ties_by_creation():
    # bab and zed have 4, then tov and mil, created in this order, have 3.
    assert ranks(spec(4, "FLOW", "CREATION")) == JOBS + [
        "RANK 1 bab 4", "RANK 2 zed 4", "RANK 3 tov 3", "RANK 4 mil 3"]


def test_flow_times_ties_by_name():
    assert ranks(spec(4, "FLOW", "NAME")) == JOBS + [
        "RANK 1 bab 4", "RANK 2 zed 4", "RANK 3 mil 3", "RANK 4 tov 3"]


def test_queue_times_first_three():
    # bab 3, mil 2, then tov and zed with 0: tov was created first and its name comes first too.
    assert ranks(spec(3, "QUEUE", "CREATION")) == JOBS + ["RANK 1 bab 3", "RANK 2 mil 2", "RANK 3 tov 0"]


def test_idle_times():
    # zed waited 2 ticks for its cure; the others have 0: tov, bab, mil by creation, bab, mil, tov by name.
    assert ranks(spec(3, "IDLE", "CREATION")) == JOBS + ["RANK 1 zed 2", "RANK 2 tov 0", "RANK 3 bab 0"]
    assert ranks(spec(3, "IDLE", "NAME")) == JOBS + ["RANK 1 zed 2", "RANK 2 bab 0", "RANK 3 mil 0"]


def test_only_done_jobs_and_fewer_lines_than_k():
    spec = spec_of(stations=(1,), features={"cancel": {"mode": "NOW"},
                                            "ranking": {"k": 5, "measure": "QUEUE", "ties": "NAME"}})
    out = run(spec, """
        RELEASE at=0 name=kora prio=5 route=A1
        RELEASE at=0 name=kor prio=5 route=A1
        RELEASE at=0 name=bob prio=5 route=A1
        CANCEL at=1 name=bob
    """)
    # kora runs at 0, kor waits at 0 and runs at 1; bob waits at 0 and is cancelled at 1, so it is not ranked. kora
    # has 0, kor has 1: two lines although k is 5.
    assert out[-2:] == ["RANK 1 kor 1", "RANK 2 kora 0"]
    out = run(spec, """
        RELEASE at=0 name=kora prio=5 route=A1
        RELEASE at=0 name=kor prio=5 route=A1
        CANCEL at=1 name=kor
    """)
    # kor is cancelled in the queue; kora alone is ranked.
    assert out[-1] == "RANK 1 kora 0"
    out = run(spec, """
        RELEASE at=0 name=kor prio=5 route=A3
        CANCEL at=1 name=kor
    """)
    assert out[-1] == "MACHINE A1 1 1"  # no job is DONE: no RANK line


def test_name_ties_prefix_first():
    out = run(spec_of(stations=(2,), features={"ranking": {"k": 3, "measure": "FLOW", "ties": "NAME"}}), """
        RELEASE at=0 name=kora prio=5 route=A2
        RELEASE at=0 name=kor prio=5 route=A2
    """)
    # Both run from 0 to 2 on A1 and A2: kor is the beginning of kora, so it comes first.
    assert out[-2:] == ["RANK 1 kor 2", "RANK 2 kora 2"]


def test_smoke_and_witnesses():
    smoke(["ranking"], n_specs=8, n_workloads=10)
    smoke(["ranking", "split", "join", "replace", "cadence", "conwip", "hold", "buffers", "setups"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("ranking")
    assert found.get("add", 0) >= 8, found
    assert found.get("The job ranking", 0) >= 24, found  # its k and its two other measures
    assert found.get("Jobs with the same value in the job ranking", 0) >= 7, found
