"""Spread on hand-derived workloads (expected lines derived from the texts of the Spread section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def spread(move="UP", stays="FIRST"):
    return {"spread": {"move": move, "stays": stays}}


WORKLOAD = "CALL at=0 name=aaa from=0 to=3"
HEAD = ["0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP"]
TRIP = ["1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP"]


def test_up_sends_the_later_cars_to_the_next_floor_with_no_car():
    # Three cars at 0. A opens for aaa at tick 0, so at the tally of 0 the free cars of floor 0 are B and C: B is the
    # first and stays, C goes to the lowest floor above 0 that is not the floor of any car, 1. The simulation goes
    # on while C is spreading; C halts at 1 at 2, as reaching that floor is no reason to stop.
    out = run(spec_of(cars=3, features=spread()), WORKLOAD)
    assert out == HEAD + ["0 SPREAD C 1"] + TRIP + ["1 DEPART C 0 UP", "2 HALT C 1",
                                                     "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3",
                                                     "END 5", "PASSENGER aaa DONE 4 1 3", "CAR A 3 3 2 0",
                                                     "CAR B 0 0 0 0", "CAR C 1 1 0 1"]


def test_half_goes_halfway_into_the_larger_gap():
    # At the tally of 0 no car's floor is above 0, so a is the top floor 7 and b the lobby: C goes to 0 + ⌊7 / 2⌋ =
    # 3. C reaches 3 at 4, right after A, which opens there for aaa; C halts. At the tally of 4 the free cars of 3
    # are A and C: C goes on, with a = 7 (no car above 3) and b = 0 (B): 7 − 3 = 4 is at least 3 − 0 = 3, so to
    # 3 + ⌊4 / 2⌋ = 5, where it halts at 7.
    out = run(spec_of(cars=3, features=spread(move="HALF")), WORKLOAD)
    assert out == HEAD + ["0 SPREAD C 3"] + TRIP + [
        "1 DEPART C 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 HALT C 3", "4 CLOSE A 3", "4 SPREAD C 5",
        "5 DEPART C 3 UP",
        "7 HALT C 5",
        "END 8", "PASSENGER aaa DONE 4 1 3", "CAR A 3 3 2 0", "CAR B 0 0 0 0", "CAR C 5 5 0 2",
    ]


def test_half_goes_down_when_the_gap_below_is_larger():
    # A and B at the top floor 7, C at 2, no passenger: at the tally of 0, B goes away from 7, with a = 7 (no car
    # above) and b = 2 (C): 7 − 7 = 0 is less than 7 − 2 = 5, so it goes to 7 − ⌊5 / 2⌋ = 5.
    out = run(spec_of(cars=3, starts=(7, 7, 2), features=spread(move="HALF")), "CALL at=0 name=aaa from=2 to=1")
    assert out == [
        "0 CALL aaa 2 DOWN", "0 ASSIGN 2 DOWN C", "0 OPEN C 2 DOWN", "0 SPREAD B 5",
        "1 BOARD aaa C", "1 CLOSE C 2", "1 DEPART B 7 DOWN", "1 DEPART C 2 DOWN",
        "2 OPEN C 1 NONE", "2 ALIGHT aaa C", "2 CLOSE C 1",
        "3 HALT B 5",
        "END 4", "PASSENGER aaa DONE 2 1 1", "CAR A 7 0 0 0", "CAR B 5 2 0 1", "CAR C 1 1 2 0",
    ]


def test_the_car_that_stays_is_the_first_or_the_one_free_the_longest():
    # B is free at the lobby from tick 0; A takes aaa from 7 and opens at the lobby at 8, where it closes in the
    # doors step. At the tally of 8 the free cars of the lobby are A (free count 1) and B (free count 9, tallies 0
    # to 8). With FIRST, A stays and B goes to 1, the lowest floor above 0 with no car; with OLDEST, B stays and A
    # goes there.
    workload = "CALL at=0 name=aaa from=7 to=0"
    head = ["0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN A", "0 OPEN A 7 DOWN", "1 BOARD aaa A", "1 CLOSE A 7",
            "1 DEPART A 7 DOWN", "8 OPEN A 0 NONE", "8 ALIGHT aaa A", "8 CLOSE A 0"]
    out = run(spec_of(starts=(7, 0, 0), features=spread()), workload)
    assert out == head + ["8 SPREAD B 1", "9 DEPART B 0 UP", "10 HALT B 1",
                          "END 11", "PASSENGER aaa DONE 8 1 7", "CAR A 0 7 2 0", "CAR B 1 1 0 1"]
    out = run(spec_of(starts=(7, 0, 0), features=spread(stays="OLDEST")), workload)
    assert out == head + ["8 SPREAD A 1", "9 DEPART A 0 UP", "10 HALT A 1",
                          "END 11", "PASSENGER aaa DONE 8 1 7", "CAR A 1 8 2 1", "CAR B 0 0 0 0"]


def test_the_express_car_spreads_to_a_floor_it_serves():
    # The express car C serves the lobby and the even floors, and it cannot take aaa's call (3 is odd). It goes to
    # the lowest floor above 0 that it serves with no car, 2, and passes 1 on its way.
    spec = spec_of(cars=3, features={**spread(), "express": {"car": "LAST", "serves": "EVEN", "low": 2}})
    out = run(spec, WORKLOAD)
    assert out == HEAD + ["0 SPREAD C 2"] + TRIP + ["1 DEPART C 0 UP", "3 HALT C 2",
                                                     "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3",
                                                     "END 5", "PASSENGER aaa DONE 4 1 3", "CAR A 3 3 2 0",
                                                     "CAR B 0 0 0 0", "CAR C 2 2 0 1"]


def test_parking_wins_over_spreading():
    # Parking at the lobby after 2 ticks: at the tally of 0, C is not the first free car of the lobby, but it is at
    # its parking floor, so it is not sent away. A's parking count is 1 at the tally of 4, and at the end check of 5
    # no car is parking or spreading.
    spec = spec_of(cars=3, features={"parking": {"after": 2, "floors": "LOBBY", "arrive": "HALT"}, **spread()})
    out = run(spec, WORKLOAD)
    assert out == HEAD + TRIP + ["4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3",
                                 "END 5", "PASSENGER aaa DONE 4 1 3", "CAR A 3 3 2 0 0", "CAR B 0 0 0 0 0",
                                 "CAR C 0 0 0 0 0"]


def test_spread_smoke_and_witnesses():
    smoke(["spread", "homing", "parking", "sleep", "uppeak", "nightmode", "downpeak", "express", "service"],
          n_specs=8, n_workloads=10)
    found = witnessed_changes("spread", n_specs=6)
    assert found.get("add", 0) >= 5, found
    stays = "Of the idle cars that stand at the same floor, the one that stays is"
    for key in ("A car that spreads out", stays):
        assert found.get(key, 0) >= 3, (key, found)
