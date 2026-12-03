"""Boardtime on hand-derived workloads: the rate, KEEP and DOWN."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=3
    CALL at=0 name=ccc from=0 to=3
"""


def test_keep_holds_the_door_while_the_rate_cuts_the_boarding():
    # Rate 1, KEEP, dwell 1. One passenger boards per doors step: at 1 and 2 the rate cuts the boarding (someone is
    # left), so the open tick stays; at 3 ccc boards and nobody is left: the tick runs out, CLOSE. Cuts: 2.
    out = run(spec_of(features={"boardtime": {"rate": 1, "mode": "KEEP"}}), THREE)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "2 BOARD bbb A", "3 BOARD ccc A", "3 CLOSE A 0", "3 DEPART A 0 UP",
        "6 OPEN A 3 NONE", "6 ALIGHT aaa A", "6 ALIGHT bbb A", "6 ALIGHT ccc A", "6 CLOSE A 3",
        "END 7", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 6 2 4", "PASSENGER ccc DONE 6 3 3",
        "CAR A 3 3 2 2", "CAR B 0 0 0 0",
    ]


def test_down_closes_and_leaves_passengers_behind():
    # DOWN: at 1 aaa boards, the tick runs out and A closes; (0, UP) loses A (keep off) and goes to B at 2 (floor 0
    # against A's 1). B boards bbb at 3 and closes too; the call goes to B again at 4 (B at 1, A at 3). B serves bbb
    # at 3, opening with DOWN for its call behind it, and comes back for ccc at 9.
    out = run(spec_of(features={"boardtime": {"rate": 1, "mode": "DOWN"}}), THREE)
    assert out[:17] == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP B", "2 OPEN B 0 UP",
        "3 BOARD bbb B", "3 CLOSE B 0", "3 DEPART B 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 ASSIGN 0 UP B", "4 CLOSE A 3",
    ]
    assert out[17:23] == ["6 OPEN B 3 DOWN", "6 ALIGHT bbb B", "6 CLOSE B 3", "6 DEPART B 3 DOWN",
                          "9 OPEN B 0 UP", "9 BOARD ccc B"]
    assert out[-2:] == ["CAR A 3 3 2 1", "CAR B 3 9 4 1"]


def test_boardtime_smoke_and_witnesses():
    smoke(["boardtime"], n_specs=10, n_workloads=10)
    smoke(["service", "weights", "reopen", "nudging", "boardtime"], n_specs=10, n_workloads=10, seed=5)
    found = witnessed_changes("boardtime", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The open ticks of a car whose boarding the rate cut in a doors step", 0) >= 4, found
