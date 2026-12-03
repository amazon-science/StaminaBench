"""Operators on hand-checked workloads: the station order of the dispatch step, the LOAD and WHOLE modes, the choice
of the operator, preemption with and without a free operator, setups, cancels, and the meeting with tooling."""

import pytest
from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def operators(count=1, mode="LOAD", load=1, pick="LOWEST"):
    return {"count": count, "mode": mode, "load": load, "pick": pick}


SHARED_WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=B2
    RELEASE at=0 name=bbb prio=5 route=A2
    RELEASE at=0 name=ccc prio=5 route=A1
"""
SHARED_HEAD = ["0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
               "0 START bbb A1"]


def test_one_operator_for_the_first_run_step():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"operators": operators()})
    out = run(spec, SHARED_WORKLOAD)
    # A is served before B, so bbb takes the only operator at 0 and aaa cannot start. The operator is free again
    # after the run step of 0, and aaa takes it at 1 (A1 is busy). ccc takes it at 2.
    assert out == SHARED_HEAD + [
        "1 START aaa B1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 FINISH aaa B1", "3 DONE aaa",
        "END 3", "JOB aaa DONE 3 2 1", "JOB bbb DONE 2 2 0", "JOB ccc DONE 3 1 2", "MACHINE A1 3 2",
        "MACHINE B1 2 1", "OPERATOR 1 3 3",
    ]


def test_one_operator_for_the_whole_operation():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"operators": operators(mode="WHOLE")})
    out = run(spec, SHARED_WORKLOAD)
    # The operator stays with bbb until its FINISH at 2. In the dispatch step of 2, A comes first again, so ccc takes
    # it, and aaa starts only at 3.
    assert out == SHARED_HEAD + [
        "2 FINISH bbb A1", "2 DONE bbb", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START aaa B1",
        "5 FINISH aaa B1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 2 3", "JOB bbb DONE 2 2 0", "JOB ccc DONE 3 1 2", "MACHINE A1 3 2",
        "MACHINE B1 2 1", "OPERATOR 1 3 5",
    ]


@pytest.mark.parametrize("pick, lines", [
    ("LOWEST", ["OPERATOR 1 2 4", "OPERATOR 2 1 1"]),
    ("IDLE", ["OPERATOR 1 1 3", "OPERATOR 2 2 2"]),
])
def test_choice_of_the_operator(pick, lines):
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", features={"operators": operators(count=2, mode="WHOLE",
                                                                                      pick=pick)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=B1
        RELEASE at=4 name=ccc prio=5 route=C1
    """)
    # Both operators are free since 0, so aaa takes operator 1 and bbb operator 2. Operator 2 is free from 1 and
    # operator 1 from 3. ccc takes operator 1 (the lowest number) or operator 2 (free the longest).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH bbb B1", "1 DONE bbb",
        "3 FINISH aaa A1", "3 DONE aaa",
        "4 RELEASE ccc", "4 QUEUE ccc C", "4 START ccc C1",
        "5 FINISH ccc C1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 1 1 0", "JOB ccc DONE 5 1 0", "MACHINE A1 3 1",
        "MACHINE B1 1 1", "MACHINE C1 1 1",
    ] + lines


PREEMPT_WORKLOAD = """
    RELEASE at=0 name=vvv prio=2 route=B4
    RELEASE at=1 name=uuu prio=3 route=A2
    RELEASE at=1 name=fff prio=9 route=B1
"""


def preempt_spec(mode):
    return spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"operators": operators(mode=mode)})


def test_no_preemption_of_a_job_without_operator_while_none_is_free():
    out = run(preempt_spec("LOAD"), PREEMPT_WORKLOAD)
    # vvv's operator leaves it after the run step of 0. At 1 uuu takes the operator at A, so at B no operator is free
    # and fff can preempt only a job that has one: vvv has none. At 2 the operator is free again and fff preempts
    # vvv. vvv keeps its progress (2 ticks left) and starts again at 3.
    assert out == [
        "0 RELEASE vvv", "0 QUEUE vvv B", "0 START vvv B1",
        "1 RELEASE uuu", "1 QUEUE uuu A", "1 RELEASE fff", "1 QUEUE fff B", "1 START uuu A1",
        "2 PREEMPT vvv B1", "2 QUEUE vvv B", "2 START fff B1",
        "3 FINISH uuu A1", "3 DONE uuu", "3 FINISH fff B1", "3 DONE fff", "3 START vvv B1",
        "5 FINISH vvv B1", "5 DONE vvv",
        "END 5", "JOB vvv DONE 5 4 1", "JOB uuu DONE 3 2 0", "JOB fff DONE 3 1 1", "MACHINE A1 2 1",
        "MACHINE B1 5 3", "OPERATOR 1 4 4",
    ]


def test_preempting_job_takes_the_operator_of_its_victim():
    out = run(preempt_spec("WHOLE"), PREEMPT_WORKLOAD)
    # vvv keeps the operator. At 1 uuu cannot start at A, and at B fff preempts vvv, whose operator becomes free as
    # it leaves B1 and goes to fff at its START. uuu gets the operator when fff ends at 2, and vvv when uuu ends at 4.
    assert out == [
        "0 RELEASE vvv", "0 QUEUE vvv B", "0 START vvv B1",
        "1 RELEASE uuu", "1 QUEUE uuu A", "1 RELEASE fff", "1 QUEUE fff B", "1 PREEMPT vvv B1", "1 QUEUE vvv B",
        "1 START fff B1",
        "2 FINISH fff B1", "2 DONE fff", "2 START uuu A1",
        "4 FINISH uuu A1", "4 DONE uuu", "4 START vvv B1",
        "7 FINISH vvv B1", "7 DONE vvv",
        "END 7", "JOB vvv DONE 7 4 3", "JOB uuu DONE 4 2 1", "JOB fff DONE 2 1 0", "MACHINE A1 2 1",
        "MACHINE B1 5 3", "OPERATOR 1 4 7",
    ]


def test_operator_stays_during_a_setup():
    spec = spec_of(stations=(1, 1), rule="FIFO",
                   features={"operators": operators(), "setups": {"ticks": 2, "first": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=B1
    """)
    # A1 is set up in the run steps of 0 and 1, which do not count: the operator leaves aaa after the run step of 2,
    # the first in which aaa is processed. bbb takes it at 3, and B1 is set up at 3 and 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 SETUP A1 1",
        "3 START bbb B1", "3 SETUP B1 1",
        "4 FINISH aaa A1", "4 DONE aaa",
        "6 FINISH bbb B1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 4 2 0", "JOB bbb DONE 6 1 3", "MACHINE A1 2 1", "MACHINE B1 1 1",
        "OPERATOR 1 2 6", "SETUPS A1 1 1", "SETUPS B1 1 1",
    ]


@pytest.mark.parametrize("mode", ["NOW", "AFTER"])
def test_cancelled_job_frees_its_operator_when_it_leaves(mode):
    spec = spec_of(stations=(1, 1), rule="FIFO",
                   features={"operators": operators(mode="WHOLE"), "cancel": {"mode": mode}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A5
        RELEASE at=0 name=bbb prio=5 route=B1
        CANCEL at=2 name=aaa
    """)
    # Cancelled at once at 2, aaa leaves A1 and its operator goes to bbb in the dispatch step of 2. With a pending
    # cancel, aaa keeps the operator until it leaves A1 at its FINISH of 5.
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1"]
    if mode == "NOW":
        assert out == head + [
            "2 CANCELLED aaa", "2 START bbb B1",
            "3 FINISH bbb B1", "3 DONE bbb",
            "END 3", "JOB aaa CANCELLED 2 2 0", "JOB bbb DONE 3 1 2", "MACHINE A1 2 1", "MACHINE B1 1 1",
            "OPERATOR 1 2 3",
        ]
    else:
        assert out == head + [
            "2 CANCEL_PENDING aaa",
            "5 FINISH aaa A1", "5 CANCELLED aaa", "5 START bbb B1",
            "6 FINISH bbb B1", "6 DONE bbb",
            "END 6", "JOB aaa CANCELLED 5 5 0", "JOB bbb DONE 6 1 5", "MACHINE A1 5 1", "MACHINE B1 1 1",
            "OPERATOR 1 2 6",
        ]


def test_preemption_needs_both_the_tool_and_an_operator():
    spec = spec_of(stations=(2, 1), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"tooling": {"blocked": "SKIP", "clean": 0}, "operators": operators()})
    out = run(spec, """
        RELEASE at=0 name=vvv prio=3 route=A1,T1,A6
        RELEASE at=0 name=fff prio=8 route=B1,T1,A1
        RELEASE at=3 name=www prio=2 route=A2
    """)
    # The operator is with each job for its first run step. vvv holds tool 1 on A1 from 1. At 3 fff (8) needs tool
    # 1 at A and is skipped, so www takes A2 and the operator. fff can preempt only the holder of its tool, vvv, but
    # vvv has no operator and none is free. At 4 the operator is free: fff preempts vvv, not www (2), which is less
    # urgent but does not hold the tool. vvv keeps its 3 ticks left and starts again at 5.
    assert out == [
        "0 RELEASE vvv", "0 QUEUE vvv A", "0 RELEASE fff", "0 QUEUE fff B", "0 START vvv A1",
        "1 FINISH vvv A1", "1 QUEUE vvv A", "1 START vvv A1",
        "2 START fff B1",
        "3 FINISH fff B1", "3 QUEUE fff A", "3 RELEASE www", "3 QUEUE www A", "3 START www A2",
        "4 PREEMPT vvv A1", "4 QUEUE vvv A", "4 START fff A1",
        "5 FINISH fff A1", "5 DONE fff", "5 FINISH www A2", "5 DONE www", "5 START vvv A1",
        "8 FINISH vvv A1", "8 DONE vvv",
        "END 8", "JOB vvv DONE 8 7 1", "JOB fff DONE 5 2 3", "JOB www DONE 5 2 0", "MACHINE A1 8 4",
        "MACHINE A2 2 1", "MACHINE B1 1 1", "TOOL 1 3 7", "TOOL 2 0 0", "TOOL 3 0 0", "OPERATOR 1 6 6",
    ]


def test_operators_smoke_and_witnesses():
    smoke(["operators", "tooling", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10, seed=3)
    found = witnessed_changes("operators", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("The factory", 0) >= 6, found
    assert found.get("An operator", 0) >= 6, found
    assert found.get("A job that starts", 0) >= 4, found
