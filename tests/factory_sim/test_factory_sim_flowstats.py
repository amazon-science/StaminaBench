"""Flow times on hand-checked workloads: the JOB field, the averages of the jobs that finished their routes with
each rounding, a cancelled job that does not count, and a run in which no job finished its route."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A1
    CANCEL at=1 name=ccc
"""
# ccc is cancelled in the queue at 1, so it has the flow time 1 - 0 but is not DONE. aaa ends at 2 (flow 2, work 2,
# queue 0) and bbb at 3 (flow 3, work 1, queue 2). The sums over the 2 DONE jobs are 5, 3 and 2.
EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
    "0 START aaa A1", "1 CANCELLED ccc",
    "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
    "3 FINISH bbb A1", "3 DONE bbb",
    "END 3", "JOB aaa DONE 2 2 0 2", "JOB bbb DONE 3 1 2 3", "JOB ccc CANCELLED 1 0 1 1", "MACHINE A1 3 2",
]


def spec(rounding):
    return spec_of(stations=(1,), features={"cancel": {"mode": "NOW"}, "flowstats": {"rounding": rounding}})


def test_averages_rounded_down():
    # 5 / 2 rounds down to 2, 3 / 2 to 1, 2 / 2 is 1.
    assert run(spec("FLOOR"), WORKLOAD) == EVENTS + ["FLOW 2 2 1 1"]


def test_averages_rounded_up():
    assert run(spec("CEIL"), WORKLOAD) == EVENTS + ["FLOW 2 3 2 1"]


def test_averages_rounded_to_the_nearest_integer():
    # A half rounds up: (2 * 5 + 2) / 4 = 3, (2 * 3 + 2) / 4 = 2.
    assert run(spec("NEAREST"), WORKLOAD) == EVENTS + ["FLOW 2 3 2 1"]


def test_nearest_rounds_a_third_down():
    out = run(spec_of(stations=(1,), features={"flowstats": {"rounding": "NEAREST"}}), """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=2 name=ccc prio=5 route=A2
    """)
    # Flow times 2, 3 and 3 (ccc from 2 to 5), sum 8: (16 + 3) / 6 = 3; work 2 + 1 + 2 = 5: (10 + 3) / 6 = 2; queue
    # 0 + 2 + 1 = 3: (6 + 3) / 6 = 1.
    assert out[-5:] == ["JOB aaa DONE 2 2 0 2", "JOB bbb DONE 3 1 2 3", "JOB ccc DONE 5 2 1 3", "MACHINE A1 5 3",
                        "FLOW 3 3 2 1"]


def test_no_job_finished_its_route():
    out = run(spec("FLOOR"), """
        RELEASE at=0 name=aaa prio=5 route=A5
        CANCEL at=2 name=aaa
    """)
    assert out == ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "2 CANCELLED aaa",
                   "END 3", "JOB aaa CANCELLED 2 2 0 2", "MACHINE A1 2 1", "FLOW 0 - - -"]


def test_smoke_and_witnesses():
    smoke(["flowstats"], n_specs=8, n_workloads=10)
    smoke(["flowstats", "split", "join", "replace", "cadence", "conwip", "cancel"], n_specs=8, n_workloads=10,
          seed=1)
    found = witnessed_changes("flowstats")
    assert found.get("add", 0) >= 8, found
    assert found.get("The averages of the FLOW line are", 0) >= 14, found
