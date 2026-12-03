"""Tooling on hand-checked workloads: a station that skips or is blocked by a job whose tool is not free, preemption
of the holder of the tool and cleaning, the return of the tool at a cancel, a tool held during a setup, and the
report."""

import pytest
from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

BLOCK_WORKLOAD = """
    RELEASE at=0 name=hhh prio=5 route=A1,T1,A3
    RELEASE at=0 name=xxx prio=5 route=B1,T1,B2
    RELEASE at=1 name=yyy prio=5 route=B2
"""
BLOCK_HEAD = [
    "0 RELEASE hhh", "0 QUEUE hhh A", "0 RELEASE xxx", "0 QUEUE xxx B", "0 START hhh A1", "0 START xxx B1",
    "1 FINISH hhh A1", "1 QUEUE hhh A", "1 FINISH xxx B1", "1 QUEUE xxx B", "1 RELEASE yyy", "1 QUEUE yyy B",
    "1 START hhh A1",
]


def test_station_skips_the_job_whose_tool_is_held():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"tooling": {"blocked": "SKIP", "clean": 0}})
    out = run(spec, BLOCK_WORKLOAD)
    # A comes before B in the dispatch step of 1, so hhh takes tool 1 first. At B, xxx needs tool 1 and is skipped:
    # yyy starts. xxx starts at 4, when hhh has left A1 and returned the tool. Tool 1 is held in the run steps of 1 to
    # 5.
    assert out == BLOCK_HEAD + [
        "1 START yyy B1",
        "3 FINISH yyy B1", "3 DONE yyy",
        "4 FINISH hhh A1", "4 DONE hhh", "4 START xxx B1",
        "6 FINISH xxx B1", "6 DONE xxx",
        "END 6", "JOB hhh DONE 4 4 0", "JOB xxx DONE 6 3 3", "JOB yyy DONE 3 2 0", "MACHINE A1 4 2",
        "MACHINE B1 5 3", "TOOL 1 2 5", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_station_is_blocked_by_its_first_job():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"tooling": {"blocked": "BLOCK", "clean": 0}})
    out = run(spec, BLOCK_WORKLOAD)
    # xxx is first in FIFO order at B and cannot start until 4, so yyy, which needs no tool, waits behind it.
    assert out == BLOCK_HEAD + [
        "4 FINISH hhh A1", "4 DONE hhh", "4 START xxx B1",
        "6 FINISH xxx B1", "6 DONE xxx", "6 START yyy B1",
        "8 FINISH yyy B1", "8 DONE yyy",
        "END 8", "JOB hhh DONE 4 4 0", "JOB xxx DONE 6 3 3", "JOB yyy DONE 8 2 5", "MACHINE A1 4 2",
        "MACHINE B1 5 3", "TOOL 1 2 5", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


PREEMPT_WORKLOAD = """
    RELEASE at=0 name=vvv prio=4 route=A1,T1,A5
    RELEASE at=0 name=www prio=2 route=A6
    RELEASE at=0 name=fff prio=7 route=B2,T1,A1
"""
PREEMPT_HEAD = [
    "0 RELEASE vvv", "0 QUEUE vvv A", "0 RELEASE www", "0 QUEUE www A", "0 RELEASE fff", "0 QUEUE fff B",
    "0 START vvv A1", "0 START www A2", "0 START fff B1",
    "1 FINISH vvv A1", "1 QUEUE vvv A", "1 START vvv A1",
    "2 FINISH fff B1", "2 QUEUE fff A",
]


@pytest.mark.parametrize("blocked", ["SKIP", "BLOCK"])
def test_job_preempts_only_the_holder_of_its_tool(blocked):
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="HEAD", resume=False,
                   features={"tooling": {"blocked": blocked, "clean": 0}})
    out = run(spec, PREEMPT_WORKLOAD)
    # At 2 fff (7) needs tool 1, which vvv (4) holds on A1. The rule would preempt www (2), the least urgent job on a
    # machine of A, but fff can preempt only the holder of its tool: it preempts vvv, which returns the tool and
    # loses its progress (5 ticks left again), and takes the tool at its START. vvv cannot preempt fff back, and
    # starts again at 3.
    assert out == PREEMPT_HEAD + [
        "2 PREEMPT vvv A1", "2 QUEUE vvv A", "2 START fff A1",
        "3 FINISH fff A1", "3 DONE fff", "3 START vvv A1",
        "6 FINISH www A2", "6 DONE www",
        "8 FINISH vvv A1", "8 DONE vvv",
        "END 8", "JOB vvv DONE 8 7 1", "JOB www DONE 6 6 0", "JOB fff DONE 3 3 0", "MACHINE A1 8 4",
        "MACHINE A2 6 1", "MACHINE B1 2 1", "TOOL 1 3 7", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


def test_tool_being_cleaned_allows_no_preemption():
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="HEAD", resume=False,
                   features={"tooling": {"blocked": "SKIP", "clean": 1}})
    out = run(spec, PREEMPT_WORKLOAD)
    # With cleaning, fff preempts no job. vvv returns tool 1 at its FINISH of 6, and the tool is free from 7 on, so
    # fff starts at 7 though A1 and A2 are idle at 6.
    assert out == PREEMPT_HEAD + [
        "6 FINISH vvv A1", "6 DONE vvv", "6 FINISH www A2", "6 DONE www",
        "7 START fff A1",
        "8 FINISH fff A1", "8 DONE fff",
        "END 8", "JOB vvv DONE 6 6 0", "JOB www DONE 6 6 0", "JOB fff DONE 8 3 5", "MACHINE A1 7 3",
        "MACHINE A2 6 1", "MACHINE B1 2 1", "TOOL 1 2 6", "TOOL 2 0 0", "TOOL 3 0 0",
    ]


@pytest.mark.parametrize("mode", ["NOW", "AFTER"])
def test_cancelled_holder_returns_its_tool(mode):
    spec = spec_of(stations=(1, 1), rule="FIFO",
                   features={"tooling": {"blocked": "SKIP", "clean": 0}, "cancel": {"mode": mode}})
    out = run(spec, """
        RELEASE at=0 name=hhh prio=5 route=A1,T2,A4
        RELEASE at=0 name=xxx prio=5 route=B1,T2,A1
        CANCEL at=3 name=hhh
    """)
    # hhh holds tool 2 on A1 from 1. Cancelled at once at 3, it leaves A1 and returns the tool, and xxx starts in the
    # dispatch step of 3. With a pending cancel, hhh keeps the tool until it leaves A1 at its FINISH of 5.
    head = [
        "0 RELEASE hhh", "0 QUEUE hhh A", "0 RELEASE xxx", "0 QUEUE xxx B", "0 START hhh A1", "0 START xxx B1",
        "1 FINISH hhh A1", "1 QUEUE hhh A", "1 FINISH xxx B1", "1 QUEUE xxx A", "1 START hhh A1",
    ]
    if mode == "NOW":
        assert out == head + [
            "3 CANCELLED hhh", "3 START xxx A1",
            "4 FINISH xxx A1", "4 DONE xxx",
            "END 4", "JOB hhh CANCELLED 3 3 0", "JOB xxx DONE 4 2 2", "MACHINE A1 4 3", "MACHINE B1 1 1",
            "TOOL 1 0 0", "TOOL 2 2 3", "TOOL 3 0 0",
        ]
    else:
        assert out == head + [
            "3 CANCEL_PENDING hhh",
            "5 FINISH hhh A1", "5 CANCELLED hhh", "5 START xxx A1",
            "6 FINISH xxx A1", "6 DONE xxx",
            "END 6", "JOB hhh CANCELLED 5 5 0", "JOB xxx DONE 6 2 4", "MACHINE A1 6 3", "MACHINE B1 1 1",
            "TOOL 1 0 0", "TOOL 2 2 5", "TOOL 3 0 0",
        ]


def test_tool_held_during_a_setup():
    spec = spec_of(stations=(1,), rule="FIFO",
                   features={"tooling": {"blocked": "SKIP", "clean": 0}, "setups": {"ticks": 1, "first": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,T2,A1 fam=2
        RELEASE at=0 name=bbb prio=5 route=A1
    """)
    # A1 has no family at 0 and needs no setup for aaa. bbb (family 1) needs a setup at 1, and aaa (family 2) one at
    # 3: aaa holds tool 2 in the run step of its setup too, so the tool is held in 2 run steps.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START bbb A1", "1 SETUP A1 1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1", "3 SETUP A1 2",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 2 2", "JOB bbb DONE 3 1 1", "MACHINE A1 3 3", "TOOL 1 0 0", "TOOL 2 1 2",
        "TOOL 3 0 0", "SETUPS A1 2 2",
    ]


def test_tooling_smoke_and_witnesses():
    smoke(["tooling", "operators", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10, seed=2)
    found = witnessed_changes("tooling", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A station whose first job in rule order cannot start because of its tool", 0) >= 6, found
    assert found.get("A returned tool", 0) >= 6, found
