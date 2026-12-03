"""The yielding feature (instruction Y) on hand-checked workloads. Every expected output was derived from the texts
of the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def yield_spec(place="TAIL", when="ALWAYS", cpus=1, policy="FCFS", slice_=3):
    return spec_of(cpus=cpus, policy=policy, slice_=slice_, features={"yielding": {"place": place, "when": when}})


@pytest.mark.parametrize("place", ["HEAD", "TAIL"])
def test_yield_to_head_or_tail(place):
    # aaa takes Y at t1 and yields: at the tail it goes behind bbb, which runs first; at the head it is dispatched
    # again at once (a new DISPATCH on CPU 0).
    out = run(yield_spec(place), """
        SPAWN at=0 name=aaa prio=5 prog=C1,Y,C1
        SPAWN at=0 name=bbb prio=5 prog=C1
    """)
    head = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 YIELD aaa"]
    if place == "TAIL":
        assert out == head + ["1 DISPATCH bbb 0", "2 EXIT bbb", "2 DISPATCH aaa 0", "3 EXIT aaa",
                              "END 3", "PROC aaa EXITED 3 2 1", "PROC bbb EXITED 2 1 1", "CPU 0 3 3"]
    else:
        assert out == head + ["1 DISPATCH aaa 0", "2 EXIT aaa", "2 DISPATCH bbb 0", "3 EXIT bbb",
                              "END 3", "PROC aaa EXITED 2 2 0", "PROC bbb EXITED 3 1 2", "CPU 0 3 3"]


@pytest.mark.parametrize("when,yields", [("ALWAYS", True), ("OTHERS", False), ("URGENT", False)])
def test_alone_in_the_machine(when, yields):
    # aaa is alone: the ready queue is empty when it takes Y. Only ALWAYS yields, and aaa is dispatched again.
    out = run(yield_spec(when=when), "SPAWN at=0 name=aaa prio=5 prog=C1,Y,C1")
    if yields:
        assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 YIELD aaa", "1 DISPATCH aaa 0", "2 EXIT aaa",
                       "END 2", "PROC aaa EXITED 2 2 0", "CPU 0 2 2"]
    else:
        assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "2 EXIT aaa", "END 2", "PROC aaa EXITED 2 2 0",
                       "CPU 0 2 1"]


@pytest.mark.parametrize("other,yields", [(3, False), (5, True), (7, True)])
def test_urgent_mode(other, yields):
    # URGENT, a larger number is more urgent: aaa (5) yields only when a ready process is at least as urgent.
    out = run(yield_spec(when="URGENT"), f"""
        SPAWN at=0 name=aaa prio=5 prog=C1,Y,C1
        SPAWN at=0 name=bbb prio={other} prog=C1
    """)
    if yields:
        assert out[3:5] == ["1 YIELD aaa", "1 DISPATCH bbb 0"]
    else:
        assert out[3:5] == ["2 EXIT aaa", "2 DISPATCH bbb 0"]


def test_yield_starts_a_new_time_slice():
    # RR, slice 3. aaa ran 1 tick of its slice at t0, yields at t1 and is dispatched again with a new slice: it
    # runs t1-t3 and expires at t4 (with the old slice it would have expired at t3).
    out = run(yield_spec(policy="RR"), "SPAWN at=0 name=aaa prio=5 prog=C1,Y,C4")
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 YIELD aaa", "1 DISPATCH aaa 0", "4 EXPIRE aaa",
                   "4 DISPATCH aaa 0", "5 EXIT aaa", "END 5", "PROC aaa EXITED 5 5 0", "CPU 0 5 3"]


def test_others_sees_the_cpus_handled_before():
    # 2 CPUs, RR slice 1. In the completion step of t1, CPU 0 comes first: aaa expires and enters the ready queue.
    # Then bbb on CPU 1 takes Y and sees aaa in the ready queue, so it yields behind it.
    out = run(yield_spec(when="OTHERS", cpus=2, policy="RR", slice_=1), """
        SPAWN at=0 name=aaa prio=5 prog=C2
        SPAWN at=0 name=bbb prio=5 prog=C1,Y,C1
    """)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 EXPIRE aaa",
                   "1 YIELD bbb", "1 DISPATCH aaa 0", "1 DISPATCH bbb 1", "2 EXIT aaa", "2 EXIT bbb",
                   "END 2", "PROC aaa EXITED 2 2 0", "PROC bbb EXITED 2 2 0", "CPU 0 2 2", "CPU 1 2 2"]


def test_smoke_and_witnesses():
    smoke(["yielding"], n_specs=10, n_workloads=10)
    found = witnessed_changes("yielding")
    assert found.get("add", 0) >= 7
    assert found.get("A process that yields", 0) >= 6
    assert found.get("A Y instruction", 0) >= 12
