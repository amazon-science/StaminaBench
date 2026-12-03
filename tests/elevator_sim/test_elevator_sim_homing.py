"""Homing on hand-derived workloads (expected lines derived from the texts of the Homing section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def homing(after=2, ties="LOW", full="STAY"):
    return {"homing": {"after": after, "ties": ties, "full": full}}


# aaa makes the busy count of floor 1 one, bbb that of floor 7: the two floors are equally busy.
WORKLOAD = """
    CALL at=0 name=aaa from=1 to=0
    CALL at=0 name=bbb from=7 to=6
"""

# A (at 0) is nearest to floor 1 and B (at 5) to floor 7: A delivers aaa to the lobby at 2 and is idle there from
# then on; B takes bbb at 7 and delivers it at 6 at 3, idle there from then on.
HEAD = [
    "0 CALL aaa 1 DOWN", "0 CALL bbb 7 DOWN", "0 ASSIGN 1 DOWN A", "0 ASSIGN 7 DOWN B", "0 DEPART A 0 UP",
    "0 DEPART B 5 UP",
    "1 OPEN A 1 DOWN", "1 BOARD aaa A", "1 CLOSE A 1", "1 DEPART A 1 DOWN",
    "2 OPEN A 0 NONE", "2 ALIGHT aaa A", "2 OPEN B 7 DOWN", "2 CLOSE A 0", "2 BOARD bbb B", "2 CLOSE B 7",
    "2 DEPART B 7 DOWN",
    "3 OPEN B 6 NONE", "3 ALIGHT bbb B", "3 CLOSE B 6",
]
PASSENGERS = ["PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 3 2 1"]


def test_lowest_busiest_floor_and_a_covered_floor_with_stay():
    # A is idle with no stops at the tallies of 2 and 3: its homing count is 2 at the tally of 3. Floors 1 and 7
    # have the largest busy count, 1, and the lowest of them is 1, which no other car covers (B is idle at 6 with
    # no stops): HOME A 1. The simulation goes on while A is homing; A departs at 4 and halts at 1 at 5, as
    # reaching that floor is no reason to stop. B's count is 2 at the tally of 4; its busiest floor is 1 again,
    # which A covers (a stop of A), so B stays where it is. At the tally of 5 A covers 1 by its floor. Nobody is
    # homing at the end check of 6.
    out = run(spec_of(starts=(0, 5, 0), features=homing()), WORKLOAD)
    assert out == HEAD + [
        "3 HOME A 1",
        "4 DEPART A 0 UP",
        "5 HALT A 1",
        "END 6", *PASSENGERS, "CAR A 1 3 2 1", "CAR B 6 3 2 0",
    ]


# B goes home to 7: with NEXT the busiest floor that no other car covers, with NEAR the nearer of the two equally
# busy floors. B departs at 5, after A halted at 1 in the motion step, and halts at 7 at 6. At the tally of 6, A's
# home floor is its own floor 1 (with NEXT, floor 7 is covered by B, idle there; with NEAR, 1 is the nearest of the
# two), so A stays, and the simulation ends at 7.
TAIL = [
    "3 HOME A 1",
    "4 DEPART A 0 UP", "4 HOME B 7",
    "5 HALT A 1", "5 DEPART B 6 UP",
    "6 HALT B 7",
    "END 7", *PASSENGERS, "CAR A 1 3 2 1", "CAR B 7 4 2 1",
]


def test_next_goes_to_the_busiest_floor_that_no_other_car_covers():
    out = run(spec_of(starts=(0, 5, 0), features=homing(full="NEXT")), WORKLOAD)
    assert out == HEAD + TAIL


def test_near_ties_go_to_the_nearest_floor():
    out = run(spec_of(starts=(0, 5, 0), features=homing(ties="NEAR")), WORKLOAD)
    assert out == HEAD + TAIL


def test_zones_limit_the_floors_a_car_goes_home_to():
    # Zones, PREFER, car A has the lowest part: the zone of A is the lobby and floors 1 to 3, that of B the lobby
    # and floors 4 to 7. The calls go to the same cars as without zones (each call floor is in the zone of one idle
    # car). B can go home only to 7, the only floor of its zone with a busy count above 0, so even with LOW and STAY
    # it goes there.
    spec = spec_of(starts=(0, 5, 0), features={**homing(), "zones": {"mode": "PREFER", "order": "UP"}})
    out = run(spec, WORKLOAD)
    assert out == HEAD + TAIL


def test_parking_wins_over_homing():
    # Parking at the lobby after 3 ticks. A's homing count is 2 at the tally of 3, but A is at its parking floor, so
    # it does not go home, and nobody is parking or homing at the end check of 4.
    parking = {"parking": {"after": 3, "floors": "LOBBY", "arrive": "HALT"}}
    out = run(spec_of(starts=(0, 5, 0), features={**parking, **homing()}), WORKLOAD)
    assert out == HEAD + ["END 4", *PASSENGERS, "CAR A 0 2 2 0 0", "CAR B 6 3 2 0 0"]
    # B, idle at 7, reaches the homing count 2 at the tally of 1, but its busiest floor 3 is a stop of A; at the
    # tally of 2 its parking count reaches 3 first in the step, so it parks and its homing count becomes 0. A
    # delivers aaa at 7 at tick 7; its homing count reaches 2 at the tally of 8, before its parking count reaches
    # 3, and floor 3 is not covered (B moves to the lobby, and a moving car covers only its stops): HOME A 3. A halts
    # at 3 at 13, and at the end check of 14 no car is parking or homing.
    out = run(spec_of(starts=(0, 7, 0), features={**parking, **homing()}), "CALL at=0 name=aaa from=3 to=7")
    assert out == [
        "0 CALL aaa 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 0 UP",
        "2 PARK B 0",
        "3 OPEN A 3 UP", "3 BOARD aaa A", "3 CLOSE A 3", "3 DEPART A 3 UP", "3 DEPART B 7 DOWN",
        "7 OPEN A 7 NONE", "7 ALIGHT aaa A", "7 CLOSE A 7",
        "8 HOME A 3",
        "9 DEPART A 7 DOWN",
        "10 HALT B 0",
        "13 HALT A 3",
        "END 14", "PASSENGER aaa DONE 7 3 4", "CAR A 3 11 2 0 1", "CAR B 0 7 0 1 0",
    ]


def test_homing_smoke_and_witnesses():
    smoke(["homing", "parking", "sleep", "uppeak", "nightmode", "zones", "express", "service", "patience"],
          n_specs=8, n_workloads=10)
    found = witnessed_changes("homing", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("Among equally busy floors, a car", "When another car covers the busiest floor, a car", "A car"):
        assert found.get(key, 0) >= 3, (key, found)
