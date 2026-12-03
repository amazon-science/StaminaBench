"""Promotion: P steps for the rest of the route, until the next START or the next FINISH, SET and RAISE, under
PRIORITY with preemption and under both urgency directions, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

ROUTE = """
    RELEASE at=0 name=aaa prio=5 route=A1,P2,B2
    RELEASE at=0 name=bbb prio=3 route=B3,B1
    RELEASE at=0 name=ccc prio=4 route=A1,B1
"""


def test_route_scope_sets_the_priority_for_the_rest_of_the_route():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, urgent="HIGH",
                   features={"promote": {"scope": "ROUTE", "mode": "SET"}})
    # aaa takes P2 at 1 and its priority becomes 2. At 3 the queue of B holds aaa (2), ccc (4) and bbb (3): ccc
    # starts, then bbb, and aaa, the least urgent, last.
    assert run(spec, ROUTE) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 PROMOTED aaa 2", "1 QUEUE aaa B", "1 START ccc A1",
        "2 FINISH ccc A1", "2 QUEUE ccc B",
        "3 FINISH bbb B1", "3 QUEUE bbb B", "3 START ccc B1",
        "4 FINISH ccc B1", "4 DONE ccc", "4 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb", "5 START aaa B1",
        "7 FINISH aaa B1", "7 DONE aaa",
        "END 7", "JOB aaa DONE 7 3 4", "JOB bbb DONE 5 4 1", "JOB ccc DONE 4 2 2", "MACHINE A1 2 2",
        "MACHINE B1 7 4",
    ]
    # RAISE never makes aaa less urgent: it keeps 5 and starts first at 3.
    raise_spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, urgent="HIGH",
                         features={"promote": {"scope": "ROUTE", "mode": "RAISE"}})
    assert run(raise_spec, ROUTE)[14:21] == [
        "3 FINISH bbb B1", "3 QUEUE bbb B", "3 START aaa B1",
        "5 FINISH aaa B1", "5 DONE aaa", "5 START ccc B1",
        "6 FINISH ccc B1",
    ]


PREEMPT = """
    RELEASE at=0 name=aaa prio=8 route=A1,P1,B3,A1
    RELEASE at=1 name=bbb prio=4 route=B1
"""


def promote_spec(scope):
    return spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, urgent="LOW", preempted_to="TAIL",
                   features={"promote": {"scope": scope, "mode": "SET"}})


def test_promoted_until_the_end_of_the_operation_is_not_preempted():
    # A smaller number is more urgent. aaa is promoted to 1 at 1 and stays promoted on B1 until its FINISH at 4, so
    # bbb (4) cannot preempt it; after that FINISH aaa is 8 again.
    assert run(promote_spec("END"), PREEMPT) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PROMOTED aaa 1", "1 QUEUE aaa B", "1 RELEASE bbb", "1 QUEUE bbb B", "1 START aaa B1",
        "4 FINISH aaa B1", "4 QUEUE aaa A", "4 START aaa A1", "4 START bbb B1",
        "5 FINISH aaa A1", "5 DONE aaa", "5 FINISH bbb B1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 5 5 0", "JOB bbb DONE 5 1 3", "MACHINE A1 2 2", "MACHINE B1 4 2",
    ]


def test_promoted_until_the_start_of_the_operation_is_preempted_at_once():
    # aaa's promotion ends right after its START on B1 at 1; it is 8 again, and bbb (4), queued, preempts it in the
    # same dispatch step. aaa enters the queue at its tail with its 3 ticks left.
    assert run(promote_spec("START"), PREEMPT) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PROMOTED aaa 1", "1 QUEUE aaa B", "1 RELEASE bbb", "1 QUEUE bbb B", "1 START aaa B1",
        "1 PREEMPT aaa B1", "1 QUEUE aaa B", "1 START bbb B1",
        "2 FINISH bbb B1", "2 DONE bbb", "2 START aaa B1",
        "5 FINISH aaa B1", "5 QUEUE aaa A", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 5 1", "JOB bbb DONE 2 1 0", "MACHINE A1 2 2", "MACHINE B1 4 3",
    ]


def test_raise_keeps_the_more_urgent_of_the_step_and_the_effective_priority():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"promote": {"scope": "END", "mode": "RAISE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=6 route=A1,P2,B2
        RELEASE at=0 name=bbb prio=4 route=A1,B2
    """)
    # A larger number is more urgent. aaa's P2 keeps the more urgent of 2 and 6, so aaa stays 6 and starts on B1
    # before bbb (4), which cannot preempt it.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PROMOTED aaa 2", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH bbb A1", "2 QUEUE bbb B",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 3 2", "MACHINE A1 2 2", "MACHINE B1 4 2",
    ]


def test_promote_smoke_and_witnesses():
    smoke(["promote", "expedite", "hold", "recall", "fixtures", "cancel"], n_specs=12, n_workloads=12, seed=4)
    found = witnessed_changes("promote", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("A P step", 0) >= 3, found
