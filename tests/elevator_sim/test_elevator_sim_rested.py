"""Rested on hand-derived workloads: the idle streak, idle cars by the longest streak, the reset at ASSIGN events, the
busy cars by `others`, the field <streak>, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def rested(others="NEAREST", reset="STATE"):
    return {"rested": {"others": others, "reset": reset}}


def test_the_car_idle_the_longest_gets_the_call():
    # Tick 0: both streaks are 0, so the nearest idle car, A, gets (0, UP). A is OPEN or MOVING at the tally steps
    # of ticks 0 to 2 and closes at 2 at tick 3: its streak is 1 after tick 3 and 2 after tick 4. B is idle at every
    # tally step: 5 after tick 4. At tick 5 both are idle, and B, with the longer streak, gets (3, UP) although A is
    # nearer. <streak>: A is idle at the tally steps of ticks 3 to 11, 9; B reached 5 before it departed.
    spec = spec_of(starts=(0, 7, 0), policy="RESTED", features=rested())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=5 name=bbb from=3 to=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2",
        "5 CALL bbb 3 UP", "5 ASSIGN 3 UP B", "5 DEPART B 7 DOWN",
        "9 OPEN B 3 UP", "9 BOARD bbb B", "9 CLOSE B 3", "9 DEPART B 3 UP",
        "11 OPEN B 5 NONE", "11 ALIGHT bbb B", "11 CLOSE B 5",
        "END 12", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 11 4 2", "CAR A 2 2 2 9", "CAR B 5 6 2 5",
    ]


def _reset_run(reset):
    spec = spec_of(starts=(0, 7, 0), policy="RESTED", features=rested(reset=reset))
    return run(spec, """
        CALL at=3 name=aaa from=1 to=4
        CALL at=3 name=bbb from=2 to=5
    """)


def test_streak_kept_at_an_assign_event():
    # At tick 3 both cars have the streak 3 (tally steps of ticks 0, 1, 2). With STATE the ASSIGN event of (1, UP)
    # to A, the nearer, does not change A's streak, so A, still the nearer with an equal streak, gets (2, UP) too.
    assert _reset_run("STATE") == [
        "3 CALL aaa 1 UP", "3 CALL bbb 2 UP", "3 ASSIGN 1 UP A", "3 ASSIGN 2 UP A", "3 DEPART A 0 UP",
        "4 OPEN A 1 UP", "4 BOARD aaa A", "4 CLOSE A 1", "4 DEPART A 1 UP",
        "5 OPEN A 2 UP", "5 BOARD bbb A", "5 CLOSE A 2", "5 DEPART A 2 UP",
        "7 OPEN A 4 UP", "7 ALIGHT aaa A", "7 CLOSE A 4", "7 DEPART A 4 UP",
        "8 OPEN A 5 NONE", "8 ALIGHT bbb A", "8 CLOSE A 5",
        "END 9", "PASSENGER aaa DONE 7 1 3", "PASSENGER bbb DONE 8 2 3", "CAR A 5 5 4 3", "CAR B 7 0 0 9",
    ]


def test_streak_reset_at_an_assign_event():
    # With ASSIGN, A's streak becomes 0 right after its ASSIGN event of (1, UP), so B, with 3, gets (2, UP). A
    # passes 2 at tick 5, and B stops there at tick 8 for its call in the opposite direction. <streak>: A is idle at
    # the tally steps of ticks 7 to 11, 5; B reached 3.
    assert _reset_run("ASSIGN") == [
        "3 CALL aaa 1 UP", "3 CALL bbb 2 UP", "3 ASSIGN 1 UP A", "3 ASSIGN 2 UP B", "3 DEPART A 0 UP",
        "3 DEPART B 7 DOWN",
        "4 OPEN A 1 UP", "4 BOARD aaa A", "4 CLOSE A 1", "4 DEPART A 1 UP",
        "7 OPEN A 4 NONE", "7 ALIGHT aaa A", "7 CLOSE A 4",
        "8 OPEN B 2 UP", "8 BOARD bbb B", "8 CLOSE B 2", "8 DEPART B 2 UP",
        "11 OPEN B 5 NONE", "11 ALIGHT bbb B", "11 CLOSE B 5",
        "END 12", "PASSENGER aaa DONE 7 1 3", "PASSENGER bbb DONE 11 5 3", "CAR A 4 4 2 5", "CAR B 5 8 2 3",
    ]


def _others_run(others):
    spec = spec_of(starts=(0, 7, 0), policy="RESTED", features=rested(others=others))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=0 name=bbb from=7 to=2
        CALL at=2 name=ddd from=5 to=1
        CALL at=2 name=ccc from=4 to=0
    """)


def test_busy_cars_nearest_first():
    # At tick 2 both cars are MOVING (A at 1 going up, B at 6 going down), so no car is idle: (5, DOWN) goes to the
    # nearest, B, and with NEAREST (4, DOWN) goes to B too (2 floors against 3).
    assert _others_run("NEAREST") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 7 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 7 DOWN B", "0 OPEN A 0 UP",
        "0 OPEN B 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART A 0 UP", "1 DEPART B 7 DOWN",
        "2 CALL ddd 5 DOWN", "2 CALL ccc 4 DOWN", "2 ASSIGN 5 DOWN B", "2 ASSIGN 4 DOWN B",
        "3 OPEN B 5 DOWN", "3 BOARD ddd B", "3 CLOSE B 5", "3 DEPART B 5 DOWN",
        "4 OPEN B 4 DOWN", "4 BOARD ccc B", "4 CLOSE B 4", "4 DEPART B 4 DOWN",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 OPEN B 2 DOWN", "6 ALIGHT bbb B", "6 CLOSE A 5", "6 CLOSE B 2",
        "6 DEPART B 2 DOWN",
        "7 OPEN B 1 DOWN", "7 ALIGHT ddd B", "7 CLOSE B 1", "7 DEPART B 1 DOWN",
        "8 OPEN B 0 NONE", "8 ALIGHT ccc B", "8 CLOSE B 0",
        "END 9", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 6 1 5", "PASSENGER ddd DONE 7 1 4",
        "PASSENGER ccc DONE 8 2 4", "CAR A 5 5 2 3", "CAR B 0 7 6 1",
    ]


def test_busy_cars_fewest_calls_first():
    # With LEAST, (4, DOWN) goes to A, which has no call, while B has (5, DOWN), assigned earlier in the step. A goes
    # on past 4 (it has work beyond), opens at 5 with DOWN and comes back to 4 at tick 7.
    assert _others_run("LEAST") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 7 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 7 DOWN B", "0 OPEN A 0 UP",
        "0 OPEN B 7 DOWN",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 7", "1 DEPART A 0 UP", "1 DEPART B 7 DOWN",
        "2 CALL ddd 5 DOWN", "2 CALL ccc 4 DOWN", "2 ASSIGN 5 DOWN B", "2 ASSIGN 4 DOWN A",
        "3 OPEN B 5 DOWN", "3 BOARD ddd B", "3 CLOSE B 5", "3 DEPART B 5 DOWN",
        "6 OPEN A 5 DOWN", "6 ALIGHT aaa A", "6 OPEN B 2 DOWN", "6 ALIGHT bbb B", "6 CLOSE A 5", "6 CLOSE B 2",
        "6 DEPART A 5 DOWN", "6 DEPART B 2 DOWN",
        "7 OPEN A 4 DOWN", "7 OPEN B 1 NONE", "7 ALIGHT ddd B", "7 BOARD ccc A", "7 CLOSE A 4", "7 CLOSE B 1",
        "7 DEPART A 4 DOWN",
        "11 OPEN A 0 NONE", "11 ALIGHT ccc A", "11 CLOSE A 0",
        "END 12", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 6 1 5", "PASSENGER ddd DONE 7 1 4",
        "PASSENGER ccc DONE 11 5 4", "CAR A 0 10 4 1", "CAR B 1 6 4 5",
    ]


def test_rested_smoke_and_witnesses():
    smoke(["rested"], n_specs=10, n_workloads=10)
    smoke(["rested", "sleep", "nightmode", "service", "breakdowns", "doortime"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("rested", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
