"""The rule WSPT on hand-checked workloads: ratios of ticks left to weights compared by cross-multiplication, the
weight table under both urgency directions, the urgency among equal ratios by the parameter, and an effective
priority that a P step changes."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

THIRDS = (1, 1, 1, 2, 2, 2, 3, 3, 3)  # from the least urgent priority to the most urgent one


def wspt(ties, urgent="HIGH", weights=THIRDS, stations=(1,), extra=None):
    features = {"wspt": {"weights": weights, "ties": ties}}
    features.update(extra or {})
    return spec_of(stations=stations, rule="WSPT", urgent=urgent, features=features)


FIVE = """
    RELEASE at=0 name=aaa prio=2 route=A2
    RELEASE at=0 name=bbb prio=8 route=A5
    RELEASE at=0 name=ccc prio=5 route=A3
    RELEASE at=0 name=eee prio=4 route=A2
    RELEASE at=0 name=ddd prio=9 route=A3
"""
FIVE_HEAD = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
             "0 RELEASE eee", "0 QUEUE eee A", "0 RELEASE ddd", "0 QUEUE ddd A"]


def test_ratios_and_urgency_among_equal_ratios():
    # A larger number is more urgent: priorities 1-3 weigh 1, 4-6 weigh 2, 7-9 weigh 3. Ratios: aaa 2/1, bbb 5/3,
    # ccc 3/2, eee 2/2, ddd 3/3. eee and ddd are equal (2 × 3 = 3 × 2), then ccc (3 × 3 < 5 × 2), bbb (5 × 1 < 2 × 3),
    # aaa. With ties QUEUE, eee goes before ddd in queue order; with URGENT, ddd (9) goes before eee (4).
    tail = ["5 FINISH ddd A1", "5 DONE ddd", "5 START ccc A1", "8 FINISH ccc A1", "8 DONE ccc", "8 START bbb A1",
            "13 FINISH bbb A1", "13 DONE bbb", "13 START aaa A1", "15 FINISH aaa A1", "15 DONE aaa", "END 15",
            "JOB aaa DONE 15 2 13", "JOB bbb DONE 13 5 8", "JOB ccc DONE 8 3 5"]
    assert run(wspt("QUEUE"), FIVE) == FIVE_HEAD + [
        "0 START eee A1", "2 FINISH eee A1", "2 DONE eee", "2 START ddd A1"] + tail + [
        "JOB eee DONE 2 2 0", "JOB ddd DONE 5 3 2", "MACHINE A1 15 5"]
    # With URGENT, ddd runs 0-3 and eee 3-5.
    assert run(wspt("URGENT"), FIVE) == FIVE_HEAD + [
        "0 START ddd A1", "3 FINISH ddd A1", "3 DONE ddd", "3 START eee A1", "5 FINISH eee A1", "5 DONE eee",
        "5 START ccc A1", "8 FINISH ccc A1", "8 DONE ccc", "8 START bbb A1", "13 FINISH bbb A1", "13 DONE bbb",
        "13 START aaa A1", "15 FINISH aaa A1", "15 DONE aaa", "END 15",
        "JOB aaa DONE 15 2 13", "JOB bbb DONE 13 5 8", "JOB ccc DONE 8 3 5", "JOB eee DONE 5 2 3",
        "JOB ddd DONE 3 3 0", "MACHINE A1 15 5"]


def test_weights_follow_the_urgency_direction():
    # A smaller number is more urgent: priorities 1-3 weigh 3, 4-6 weigh 2, 7-9 weigh 1. Ratios: aaa 2/3, bbb 5/1,
    # ccc 3/2, eee 2/2, ddd 3/1: the order is aaa, eee, ccc, ddd, bbb, without equal ratios.
    assert run(wspt("QUEUE", urgent="LOW"), FIVE) == FIVE_HEAD + [
        "0 START aaa A1", "2 FINISH aaa A1", "2 DONE aaa", "2 START eee A1", "4 FINISH eee A1", "4 DONE eee",
        "4 START ccc A1", "7 FINISH ccc A1", "7 DONE ccc", "7 START ddd A1", "10 FINISH ddd A1", "10 DONE ddd",
        "10 START bbb A1", "15 FINISH bbb A1", "15 DONE bbb", "END 15",
        "JOB aaa DONE 2 2 0", "JOB bbb DONE 15 5 10", "JOB ccc DONE 7 3 4", "JOB eee DONE 4 2 2",
        "JOB ddd DONE 10 3 7", "MACHINE A1 15 5"]


def test_linear_weights():
    # Weights 1 to 9 with a larger number more urgent: aaa 2/2, bbb 5/8, ccc 3/5, eee 2/4, ddd 3/9. The order is ddd
    # (3 × 4 < 2 × 9), eee (2 × 5 < 3 × 4), ccc (3 × 8 < 5 × 5), bbb (5 × 2 < 2 × 8), aaa.
    out = run(wspt("QUEUE", weights=(1, 2, 3, 4, 5, 6, 7, 8, 9)), FIVE)
    assert [line for line in out if " START " in line] == [
        "0 START ddd A1", "3 START eee A1", "5 START ccc A1", "8 START bbb A1", "13 START aaa A1"]


def test_promotion_changes_the_weight():
    workload = """
        RELEASE at=0 name=xxx prio=5 route=A3
        RELEASE at=0 name=aaa prio=2 route=B1,P9,A3
        RELEASE at=0 name=bbb prio=6 route=A3
    """
    # aaa takes P9 at 1 after its operation at B, so it has priority 9 and weight 3 when A1 is free at 3: its ratio
    # 3/3 is smaller than the ratio 3/2 of bbb (3 × 2 < 3 × 3). With priority 2 it would weigh 1.
    spec = wspt("QUEUE", stations=(1, 1), extra={"promote": {"scope": "ROUTE", "mode": "SET"}})
    assert run(spec, workload) == [
        "0 RELEASE xxx", "0 QUEUE xxx A", "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A",
        "0 START xxx A1", "0 START aaa B1",
        "1 FINISH aaa B1", "1 PROMOTED aaa 9", "1 QUEUE aaa A",
        "3 FINISH xxx A1", "3 DONE xxx", "3 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa", "6 START bbb A1",
        "9 FINISH bbb A1", "9 DONE bbb",
        "END 9", "JOB xxx DONE 3 3 0", "JOB aaa DONE 6 4 2", "JOB bbb DONE 9 3 6", "MACHINE A1 9 3",
        "MACHINE B1 1 1",
    ]


def test_wspt_smoke_and_witnesses():
    smoke(["wspt"], n_specs=10, n_workloads=10)
    smoke(["wspt", "fixinherit", "promote", "join", "qtime", "expedite"], n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("wspt", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 8, found
