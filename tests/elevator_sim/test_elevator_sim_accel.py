"""Accel on hand-derived workloads: the extra ticks of the first floor of a run, of a floor that is a stop, and the
moment when the ticks of a floor are decided."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def accel_spec(mode, extra):
    return spec_of(features={"accel": {"mode": mode, "extra": extra}})


def test_start_slows_the_first_floor_of_a_run():
    # A opens at 0 for its call at tick 0, aaa boards at 1 and A departs at 1. The first floor of the run takes
    # 1 + 1 ticks (reached at 3), the next ones 1 tick each: 2 at 4, 3 at 5, where A opens with NONE.
    out = run(accel_spec("START", 1), "CALL at=0 name=aaa from=0 to=3")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "5 OPEN A 3 NONE", "5 ALIGHT aaa A", "5 CLOSE A 3",
        "END 6", "PASSENGER aaa DONE 5 1 4", "CAR A 3 3 2 1", "CAR B 0 0 0 0",
    ]


def test_stop_slows_only_the_floor_that_is_a_stop():
    # STOP with 2 extra ticks: floors 1 and 2 are not stops of A (its only stop is 3), so they take 1 tick each
    # (reached at 2 and 3); when A goes on past 2, floor 3 is a stop, so it takes 1 + 2 ticks: reached at 6.
    out = run(accel_spec("STOP", 2), "CALL at=0 name=aaa from=0 to=3")
    assert out[3:] == [
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "6 OPEN A 3 NONE", "6 ALIGHT aaa A", "6 CLOSE A 3",
        "END 7", "PASSENGER aaa DONE 6 1 5", "CAR A 3 3 2 2", "CAR B 0 0 0 0",
    ]


def test_both_adds_once_to_a_first_floor_that_is_a_stop():
    # BOTH: floor 1 is the first floor of the run and a stop, so it takes 1 + 1 ticks, not 1 + 2: reached at 3.
    out = run(accel_spec("BOTH", 1), "CALL at=0 name=aaa from=0 to=1")
    assert out[3:] == [
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 1 NONE", "3 ALIGHT aaa A", "3 CLOSE A 1",
        "END 4", "PASSENGER aaa DONE 3 1 2", "CAR A 1 1 2 1", "CAR B 0 0 0 0",
    ]
    # To floor 3: the first floor gets 1 tick (reached at 3), floor 2 none (at 4), floor 3 is a stop and gets 1
    # (at 6).
    out = run(accel_spec("BOTH", 1), "CALL at=0 name=aaa from=0 to=3")
    assert out[6:] == ["6 OPEN A 3 NONE", "6 ALIGHT aaa A", "6 CLOSE A 3", "END 7", "PASSENGER aaa DONE 6 1 5",
                       "CAR A 3 3 2 2", "CAR B 0 0 0 0"]


def test_the_ticks_of_a_floor_are_decided_when_the_car_goes_on():
    # STOP with 2 extra ticks. A departs at 1 (floor 1 not a stop: reached at 2; floor 2 not a stop: reached at 3).
    # bbb's call at 3 comes after A went on past 2 in the motion step of tick 3, so the travel to 3 keeps its 1
    # tick: A reaches 3 at 4 and stops for its call, which it got at 3 (floor 2, distance 1, against B at 0).
    # From 3, floor 4 is not a stop (reached at 5) and floor 5 is: reached at 5 + 3 = 8.
    out = run(accel_spec("STOP", 2), """
        CALL at=0 name=aaa from=0 to=5
        CALL at=3 name=bbb from=3 to=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 CALL bbb 3 UP", "3 ASSIGN 3 UP A",
        "4 OPEN A 3 UP", "4 BOARD bbb A", "4 CLOSE A 3", "4 DEPART A 3 UP",
        "8 OPEN A 5 NONE", "8 ALIGHT aaa A", "8 ALIGHT bbb A", "8 CLOSE A 5",
        "END 9", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 8 1 4", "CAR A 5 5 3 2", "CAR B 0 0 0 0",
    ]


def test_accel_smoke_and_witnesses():
    smoke(["accel", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("accel", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("A car", 0) >= 8, found  # the mode changes, two per spec
    assert found.get("Each floor to which Accel adds ticks", 0) >= 5, found
