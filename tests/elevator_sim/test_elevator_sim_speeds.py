"""Speeds on hand-derived workloads: the slow car, loaded cars, cars going up, and the meeting with accel."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def speeds_spec(mode, heavy=2, car="A", **core):
    return spec_of(features={"speeds": {"mode": mode, "heavy": heavy, "car": car}}, **core)


def test_a_loaded_car_is_slower_until_it_has_fewer_riders():
    # Both board A at 1: with 2 riders when it departs, the floor 1 takes 2 ticks (reached at 3), and still 2 riders
    # when it goes on: floor 2 at 5. aaa alights there; from 2 with 1 rider the floor 3 takes 1 tick: reached at 6.
    out = run(speeds_spec("LOADED", heavy=2), """
        CALL at=0 name=aaa from=0 to=2
        CALL at=0 name=bbb from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "5 OPEN A 2 UP", "5 ALIGHT aaa A", "5 CLOSE A 2", "5 DEPART A 2 UP",
        "6 OPEN A 3 NONE", "6 ALIGHT bbb A", "6 CLOSE A 3",
        "END 7", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 6 1 5", "CAR A 3 3 3 2", "CAR B 0 0 0 0",
    ]


def test_cars_going_up_are_slower():
    # A at 3 is nearest; it goes down to 0 at 1 tick a floor (reached at 3), stops for its call in the opposite
    # direction, and goes up at 2 ticks a floor: 1 at 5, 2 at 7.
    out = run(speeds_spec("UP", starts=(3, 7, 0)), "CALL at=0 name=aaa from=0 to=2")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 3 DOWN",
        "3 OPEN A 0 UP", "3 BOARD aaa A", "3 CLOSE A 0", "3 DEPART A 0 UP",
        "7 OPEN A 2 NONE", "7 ALIGHT aaa A", "7 CLOSE A 2",
        "END 8", "PASSENGER aaa DONE 7 3 4", "CAR A 2 5 2 2", "CAR B 7 0 0 0",
    ]


def test_the_slow_car_is_the_last_car_of_the_group():
    # With 2 cars the slow car is B. B at 5 is nearer to 4 than A at 0, so it gets the call and takes 2 ticks for
    # every floor: it reaches 4 at 2, and from 4 at 2 it reaches 3, 2, 1 and 0 at 4, 6, 8 and 10.
    out = run(speeds_spec("CAR", car="LAST", starts=(0, 5, 0)), "CALL at=0 name=bbb from=4 to=0")
    assert out == [
        "0 CALL bbb 4 DOWN", "0 ASSIGN 4 DOWN B", "0 DEPART B 5 DOWN",
        "2 OPEN B 4 DOWN", "2 BOARD bbb B", "2 CLOSE B 4", "2 DEPART B 4 DOWN",
        "10 OPEN B 0 NONE", "10 ALIGHT bbb B", "10 CLOSE B 0",
        "END 11", "PASSENGER bbb DONE 10 2 8", "CAR A 0 0 0 0", "CAR B 0 5 2 5",
    ]


def test_speeds_comes_on_top_of_accel():
    # Accel START adds 1 tick to the first floor of the run and Speeds 1 to every floor of the slow car A: floor 1
    # takes 1 + 1 + 1 ticks (reached at 4), floor 2 takes 1 + 1 (reached at 6).
    spec = spec_of(features={"accel": {"mode": "START", "extra": 1},
                             "speeds": {"mode": "CAR", "heavy": 2, "car": "A"}})
    out = run(spec, "CALL at=0 name=aaa from=0 to=2")
    assert out[3:] == [
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "6 OPEN A 2 NONE", "6 ALIGHT aaa A", "6 CLOSE A 2",
        "END 7", "PASSENGER aaa DONE 6 1 5", "CAR A 2 2 2 1 2", "CAR B 0 0 0 0 0",
    ]


def test_speeds_smoke_and_witnesses():
    smoke(["speeds", "accel", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("speeds", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A car", 0) + found.get("One car", 0) >= 10, found  # the mode changes, two per spec
