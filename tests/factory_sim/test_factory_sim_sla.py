"""Service level on hand-checked workloads: the deadline with a grace, the BREACH events at the end of the run step,
met, missed and open jobs with both rules for jobs that terminated otherwise, and the worst lateness."""

import random

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.factory_sim.changes import param_steps, telling_workload

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2 due=2
    RELEASE at=0 name=bbb prio=5 route=A2 due=1
    RELEASE at=0 name=ccc prio=5 route=A2
    RELEASE at=0 name=ddd prio=5 route=A1 due=9
    CANCEL at=1 name=ddd
"""
# aaa runs from 0 and is done at 2; bbb runs from 2 and is done at 4; ccc, without a due date, runs from 4 and is done
# at 6; ddd is cancelled in the queue at 1. With a grace of 1, aaa's deadline is 3 (done in time, lateness 0) and
# bbb's is 2: bbb has not terminated at the end of the run step of 2, so it writes BREACH then, after its START.
# bbb is done late, with the lateness 4 - 1 = 3.
EVENTS = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
    "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1",
    "1 CANCELLED ddd",
    "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1", "2 BREACH bbb",
    "4 FINISH bbb A1", "4 DONE bbb", "4 START ccc A1",
    "6 FINISH ccc A1", "6 DONE ccc",
    "END 6", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 4 2 2 3", "JOB ccc DONE 6 2 4 -", "JOB ddd CANCELLED 1 0 1 0",
    "MACHINE A1 6 3",
]


def spec(grace, others, stations=(1,), **core):
    return spec_of(stations=stations, features={"cancel": {"mode": "NOW"},
                                                "duedates": {"preempt": False, "ties": "QUEUE"},
                                                "sla": {"grace": grace, "others": others}}, **core)


def test_cancelled_job_is_open():
    assert run(spec(1, "OPEN"), WORKLOAD) == EVENTS + ["SLA 1 1 1 3"]


def test_cancelled_job_is_missed():
    assert run(spec(1, "MISSED"), WORKLOAD) == EVENTS + ["SLA 1 2 0 3"]


def test_no_grace():
    # bbb's deadline is 1: it writes BREACH at the end of the run step of 1, after ddd's CANCELLED. aaa's deadline is
    # 2, and it is done in the completion step of 2, before that run step: in time, without BREACH.
    out = run(spec(0, "OPEN"), WORKLOAD)
    assert out[9:11] == ["1 CANCELLED ddd", "1 BREACH bbb"]
    assert "2 BREACH bbb" not in out and out[-1] == "SLA 1 1 1 3"


def test_breach_whatever_the_state_in_creation_order():
    out = run(spec(0, "OPEN", stations=(1, 1)), """
        RELEASE at=0 name=bbb prio=5 route=A1,W3,A1 due=2
        RELEASE at=0 name=aaa prio=5 route=B4 due=2
        RELEASE at=1 name=ccc prio=5 route=B1 due=2
    """)
    # At the end of the run step of 2, bbb cures (it waits from 1 to 4), aaa is on B1 and ccc in the queue of B: all
    # three write BREACH, in creation order. aaa is done at 4, bbb at 5 and ccc at 5.
    assert out[out.index("2 BREACH bbb"):out.index("2 BREACH bbb") + 3] == ["2 BREACH bbb", "2 BREACH aaa",
                                                                           "2 BREACH ccc"]
    assert out[-1] == "SLA 0 3 0 3"


def test_worst_is_negative_or_missing():
    out = run(spec(2, "OPEN"), "RELEASE at=0 name=aaa prio=5 route=A1 due=5")
    # Done at 1: lateness 1 - 5 = -4; its deadline 7 is after the end, so no BREACH.
    assert out == ["0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1", "1 FINISH aaa A1", "1 DONE aaa", "END 1",
                   "JOB aaa DONE 1 1 0 0", "MACHINE A1 1 1", "SLA 1 0 0 -4"]
    out = run(spec(2, "OPEN"), "RELEASE at=0 name=aaa prio=5 route=A1")
    assert out[-1] == "SLA 0 0 0 -"


def test_smoke_and_witnesses():
    smoke(["sla"], n_specs=8, n_workloads=10)
    smoke(["sla", "split", "join", "replace", "cadence", "conwip", "cancel", "maxflow", "inspection", "lateboost",
           "wiplog", "trace", "status"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("sla")
    assert found.get("add", 0) >= 8, found
    assert found.get("The deadline of a job with a due date", 0) >= 8, found
    # The rule for jobs that terminated otherwise needs a feature that ends jobs: with cancel on, it has a witness.
    rnd = random.Random(0)
    base = spec(1, "OPEN", stations=(1, 2, 1))
    steps = [s for s in param_steps(base, rnd) if s.summary.startswith("A job with a due date")]
    assert len(steps) == 1
    witnesses = sum(telling_workload(steps[0].patch(base), base, ("cancel",), random.Random(n)) is not None
                    for n in range(5))
    assert witnesses >= 4, witnesses
