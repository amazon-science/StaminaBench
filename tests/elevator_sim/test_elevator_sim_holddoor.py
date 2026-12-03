"""Holddoor on hand-derived workloads: HOLD for an open, idle, moving, closing car and for a missing car."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    CALL at=0 name=aaa from=0 to=2
    HOLD at=1 car=A ticks=2
    HOLD at=2 car=C ticks=1
    HOLD at=3 car=A ticks=1
    HOLD at=5 car=A ticks=2
    HOLD at=10 car=B ticks=1
"""


def test_holds_of_an_open_a_moving_and_an_idle_car():
    # A opens at 0 with 1 open tick. HOLD at 1 (open): 3 ticks; aaa boards, 2 left. C does not exist: HOLD_FAILED.
    # HOLD at 3: 1 + 1 = 2, then 1; A closes at 4 and departs. At 5 A is moving: the hold of 2 waits for its next
    # OPEN, at 2 at tick 6, where it gets 1 + 2 = 3 open ticks: CLOSE at 8. At 10 B is idle: it opens at once at its
    # floor with NONE (no work, no call) and 1 + 1 = 2 open ticks, so it closes at 11.
    out = run(spec_of(features={"holddoor": {"moving": "NEXT"}}), WORKLOAD)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 HOLD A", "1 BOARD aaa A",
        "2 HOLD_FAILED C",
        "3 HOLD A",
        "4 CLOSE A 0", "4 DEPART A 0 UP",
        "5 HOLD A",
        "6 OPEN A 2 NONE", "6 ALIGHT aaa A",
        "8 CLOSE A 2",
        "10 HOLD B", "10 OPEN B 0 NONE",
        "11 CLOSE B 0",
        "END 12", "PASSENGER aaa DONE 6 1 5", "CAR A 2 2 2 3", "CAR B 0 0 1 1",
    ]


def test_a_hold_for_a_moving_car_fails():
    # With FAIL, the HOLD at 5 for the moving A fails, so A has 1 open tick at 2 and closes at 6.
    out = run(spec_of(features={"holddoor": {"moving": "FAIL"}}), WORKLOAD)
    assert out[9:13] == ["5 HOLD_FAILED A", "6 OPEN A 2 NONE", "6 ALIGHT aaa A", "6 CLOSE A 2"]
    assert out[-2:] == ["CAR A 2 2 2 2", "CAR B 0 0 1 1"]


def test_a_hold_reopens_a_closing_car():
    # Doortime with reopen OFF: A begins to close at 2 (2 closing ticks). HOLD at 3 reopens it anyway: REOPEN, OPEN
    # with the core's 1 open tick plus 2. Doors steps of 3, 4, 5 count them down: CLOSING at 5, CLOSE at 7.
    spec = spec_of(features={"doortime": {"opening": 1, "closing": 2, "reopen": "OFF"},
                             "holddoor": {"moving": "NEXT"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        HOLD at=3 car=A ticks=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0",
        "1 OPEN A 0 UP",
        "2 BOARD aaa A", "2 CLOSING A 0",
        "3 HOLD A", "3 REOPEN A",
        "5 CLOSING A 0",
        "7 CLOSE A 0", "7 DEPART A 0 UP",
        "9 OPENING A 2", "9 OPEN A 2 NONE", "9 ALIGHT aaa A",
        "10 CLOSING A 2",
        "12 CLOSE A 2",
        "END 13", "PASSENGER aaa DONE 9 2 7", "CAR A 2 2 2 6 1", "CAR B 0 0 0 0 0",
    ]


def test_holddoor_smoke_and_witnesses():
    smoke(["holddoor"], n_specs=10, n_workloads=10)
    smoke(["service", "doortime", "nudging", "holddoor"], n_specs=10, n_workloads=10, seed=2)
    found = witnessed_changes("holddoor", n_specs=6)
    assert found.get("add", 0) >= 5 and found.get("A HOLD command for a moving car", 0) >= 4, found
