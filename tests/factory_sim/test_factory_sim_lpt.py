"""The rule LPT on hand-checked workloads: the most ticks left first, the urgency among equal ticks left by the
parameter, the core tie-break, and the ticks left that lot sizes give."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def lpt(ties, urgent="HIGH", core_ties="QUEUE", stations=(1,), extra=None):
    features = {"lpt": {"ties": ties}}
    features.update(extra or {})
    return spec_of(stations=stations, rule="LPT", urgent=urgent, ties=core_ties, features=features)


FOUR = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A3
    RELEASE at=0 name=ddd prio=7 route=A3
"""
FOUR_HEAD = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
             "0 RELEASE ddd", "0 QUEUE ddd A"]


def test_most_ticks_left_first_and_urgency_among_equals():
    # The rule order is ccc and ddd (3 ticks), aaa (2), bbb (1). With ties QUEUE, ccc and ddd keep their queue order;
    # with URGENT and a larger number more urgent, ddd (7) goes before ccc (5). The single machine takes them one
    # after another: 3 + 3 + 2 + 1 ticks.
    assert run(lpt("QUEUE"), FOUR) == FOUR_HEAD + [
        "0 START ccc A1", "3 FINISH ccc A1", "3 DONE ccc", "3 START ddd A1", "6 FINISH ddd A1", "6 DONE ddd",
        "6 START aaa A1", "8 FINISH aaa A1", "8 DONE aaa", "8 START bbb A1", "9 FINISH bbb A1", "9 DONE bbb",
        "END 9", "JOB aaa DONE 8 2 6", "JOB bbb DONE 9 1 8", "JOB ccc DONE 3 3 0", "JOB ddd DONE 6 3 3",
        "MACHINE A1 9 4",
    ]
    assert run(lpt("URGENT"), FOUR) == FOUR_HEAD + [
        "0 START ddd A1", "3 FINISH ddd A1", "3 DONE ddd", "3 START ccc A1", "6 FINISH ccc A1", "6 DONE ccc",
        "6 START aaa A1", "8 FINISH aaa A1", "8 DONE aaa", "8 START bbb A1", "9 FINISH bbb A1", "9 DONE bbb",
        "END 9", "JOB aaa DONE 8 2 6", "JOB bbb DONE 9 1 8", "JOB ccc DONE 6 3 3", "JOB ddd DONE 3 3 0",
        "MACHINE A1 9 4",
    ]
    # With a smaller number more urgent, ccc (5) is the more urgent one, so URGENT gives the order of QUEUE.
    assert run(lpt("URGENT", urgent="LOW"), FOUR) == run(lpt("QUEUE"), FOUR)


def test_core_tie_break_among_equal_jobs():
    workload = """
        RELEASE at=0 name=xxx prio=5 route=A4
        RELEASE at=0 name=aaa prio=5 route=B2,A2
        RELEASE at=1 name=bbb prio=5 route=A2
    """
    # xxx holds A1 until 4. bbb enters the queue of A at 1, aaa at 2 after its operation at B. At 4 both have 2
    # ticks left: in queue order bbb comes first, in creation order aaa (created before bbb).
    head = ["0 RELEASE xxx", "0 QUEUE xxx A", "0 RELEASE aaa", "0 QUEUE aaa B", "0 START xxx A1", "0 START aaa B1",
            "1 RELEASE bbb", "1 QUEUE bbb A", "2 FINISH aaa B1", "2 QUEUE aaa A", "4 FINISH xxx A1", "4 DONE xxx"]
    assert run(lpt("QUEUE", stations=(1, 1)), workload) == head + [
        "4 START bbb A1", "6 FINISH bbb A1", "6 DONE bbb", "6 START aaa A1", "8 FINISH aaa A1", "8 DONE aaa",
        "END 8", "JOB xxx DONE 4 4 0", "JOB aaa DONE 8 4 4", "JOB bbb DONE 6 2 3", "MACHINE A1 8 3",
        "MACHINE B1 2 1",
    ]
    assert run(lpt("QUEUE", core_ties="CREATION", stations=(1, 1)), workload) == head + [
        "4 START aaa A1", "6 FINISH aaa A1", "6 DONE aaa", "6 START bbb A1", "8 FINISH bbb A1", "8 DONE bbb",
        "END 8", "JOB xxx DONE 4 4 0", "JOB aaa DONE 6 4 2", "JOB bbb DONE 8 2 5", "MACHINE A1 8 3",
        "MACHINE B1 2 1",
    ]


def test_ticks_left_of_lot_sizes():
    workload = """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A2 qty=2
    """
    head = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A"]
    # With n × q, bbb has 4 ticks left and goes first; with n + q − 1, it has 3, as many as aaa, which keeps its
    # place in queue order.
    assert run(lpt("QUEUE", extra={"lotsize": {"mode": "MUL"}}), workload) == head + [
        "0 START bbb A1", "4 FINISH bbb A1", "4 DONE bbb", "4 START aaa A1", "7 FINISH aaa A1", "7 DONE aaa",
        "END 7", "JOB aaa DONE 7 3 4 1", "JOB bbb DONE 4 4 0 2", "MACHINE A1 7 2",
    ]
    assert run(lpt("QUEUE", extra={"lotsize": {"mode": "ADD"}}), workload) == head + [
        "0 START aaa A1", "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1", "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 3 3 0 1", "JOB bbb DONE 6 3 3 2", "MACHINE A1 6 2",
    ]


def test_lpt_smoke_and_witnesses():
    smoke(["lpt"], n_specs=10, n_workloads=10)
    smoke(["lpt", "lotsize", "speeds", "hold", "setups"], n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("lpt", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 5, found
