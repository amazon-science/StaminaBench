"""Nudging on hand-derived workloads: an obstructed full car, the two counts, and a hold cut short."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=3
    CALL at=0 name=ccc from=0 to=3
"""


def test_a_full_car_is_obstructed_until_it_nudges():
    # Capacity 2, limit 3, TOTAL. A opens at 0. At 1 aaa and bbb board, ccc is left: A is full and obstructed, its
    # 1 open tick stays; count 1. Ticks 2 and 3 the same: count 3. At the start of A's turn at 4: NUDGE and CLOSE;
    # with keep off, (0, UP) loses A. It goes to B (floor 0, A at 1) at 5; B opens at once and ccc boards at 6.
    spec = spec_of(capacity=2, features={"nudging": {"limit": 3, "count": "TOTAL"}})
    assert run(spec, THREE) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A",
        "4 NUDGE A", "4 CLOSE A 0", "4 DEPART A 0 UP",
        "5 ASSIGN 0 UP B", "5 OPEN B 0 UP",
        "6 BOARD ccc B", "6 CLOSE B 0", "6 DEPART B 0 UP",
        "7 OPEN A 3 NONE", "7 ALIGHT aaa A", "7 ALIGHT bbb A", "7 CLOSE A 3",
        "9 OPEN B 3 NONE", "9 ALIGHT ccc B", "9 CLOSE B 3",
        "END 10", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 7 1 6", "PASSENGER ccc DONE 9 6 3",
        "CAR A 3 3 2 1", "CAR B 3 3 2 0",
    ]


def test_the_quiet_count_restarts_when_someone_boards():
    # QUIET: the boarding at 1 puts the count back to 0; 1, 2, 3 at ticks 2, 3, 4; A nudges at 5, one tick later.
    spec = spec_of(capacity=2, features={"nudging": {"limit": 3, "count": "QUIET"}})
    out = run(spec, THREE)
    assert out[7:12] == ["5 NUDGE A", "5 CLOSE A 0", "5 DEPART A 0 UP", "6 ASSIGN 0 UP B", "6 OPEN B 0 UP"]
    assert out[-5:-2] == ["PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 8 1 7", "PASSENGER ccc DONE 10 7 3"]


def test_a_nudge_cuts_a_hold_short():
    # HOLD at 1 gives A 1 + 4 = 5 open ticks; aaa boards, 4 left, count 1; 3 and 2 at ticks 2 and 3 (count 3). At 4
    # A nudges before the boarding with 2 open ticks left.
    spec = spec_of(features={"nudging": {"limit": 3, "count": "TOTAL"}, "holddoor": {"moving": "NEXT"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        HOLD at=1 car=A ticks=4
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 HOLD A", "1 BOARD aaa A",
        "4 NUDGE A", "4 CLOSE A 0", "4 DEPART A 0 UP",
        "6 OPEN A 2 NONE", "6 ALIGHT aaa A", "6 CLOSE A 2",
        "END 7", "PASSENGER aaa DONE 6 1 5", "CAR A 2 2 2 1 1", "CAR B 0 0 0 0 0",
    ]


def test_with_doortime_a_nudged_car_begins_to_close():
    # Doortime (1, 1, OFF), capacity 2, limit 2 TOTAL. A begins to open at 0, is open at 1; at 2 aaa and bbb board,
    # ccc obstructs (count 1), at 3 count 2, and at 4 A nudges and begins to close; CLOSE at 5.
    spec = spec_of(capacity=2, features={"doortime": {"opening": 1, "closing": 1, "reopen": "OFF"},
                                         "nudging": {"limit": 2, "count": "TOTAL"}})
    out = run(spec, THREE)
    assert out[:12] == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0",
        "1 OPEN A 0 UP",
        "2 BOARD aaa A", "2 BOARD bbb A",
        "4 NUDGE A", "4 CLOSING A 0",
        "5 CLOSE A 0", "5 DEPART A 0 UP",
    ]


def test_nudging_smoke_and_witnesses():
    smoke(["nudging"], n_specs=10, n_workloads=10)
    smoke(["weights", "doortime", "reopen", "nudging", "boardtime"], n_specs=10, n_workloads=10, seed=4)
    found = witnessed_changes("nudging", n_specs=6)
    assert found.get("add", 0) >= 5 and found.get("The nudge count of a car", 0) >= 4, found
