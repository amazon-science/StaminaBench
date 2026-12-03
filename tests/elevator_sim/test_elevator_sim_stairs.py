"""Stairs on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_walk_down_and_the_call_goes_off():
    # Both cars are at 7 and take 2 ticks a floor; A gets the call (3, DOWN) and departs down at 0. aaa's trip is 1
    # floor, down. Its wait at the floor is 3 in the tally step of tick 2, so it walks there: the call goes off and A
    # loses it. A reaches 6 at tick 2 (it goes on, the call is still its call then) and 5 at tick 4, where it has no
    # work and halts. The walk of 1 floor down takes 2 × 1 ticks: aaa arrives at the end of the motion step of tick 4,
    # after the HALT. Its wait is 3 (tally steps of ticks 0, 1, 2) and it walked 1 floor.
    spec = spec_of(travel=2, starts=(7, 7, 7), features={"stairs": {"reach": 1, "after": 3, "per": 2, "trips": "DOWN"}})
    out = run(spec, "CALL at=0 name=aaa from=3 to=2")
    assert out == [
        "0 CALL aaa 3 DOWN", "0 ASSIGN 3 DOWN A", "0 DEPART A 7 DOWN",
        "2 WALK aaa 3",
        "4 HALT A 5", "4 ARRIVE aaa 2",
        "END 5", "PASSENGER aaa DONE 4 3 0 1", "CAR A 5 2 0", "CAR B 7 0 0",
    ]


def test_patience_first_and_a_walk_up_is_slower():
    # Both passengers wait in the call (0, UP), and both counts reach 3 in the tally step of tick 2. Patience comes
    # first: bbb (patience 3) gives up. Then aaa (patience 5, trip 2 up, at most 2 floors) walks; a walk up takes
    # (2 + 1) × 2 = 6 ticks, so it arrives at tick 8. The call goes off when aaa walks and A, which reached 6 at tick 2,
    # halts at 5 at tick 4.
    spec = spec_of(travel=2, starts=(7, 7, 7), features={
        "patience": {"limit": 3, "counts": "ALL"},
        "stairs": {"reach": 2, "after": 3, "per": 2, "trips": "ALL"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2 patience=5
        CALL at=0 name=bbb from=0 to=1
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "2 GIVEUP bbb 0", "2 WALK aaa 0",
        "4 HALT A 5",
        "8 ARRIVE aaa 2",
        "END 9", "PASSENGER aaa DONE 8 3 0 2", "PASSENGER bbb LEFT 2 3 0 0", "CAR A 5 2 0", "CAR B 7 0 0",
        "GAVEUP 1",
    ]


def test_only_trips_down_walk_and_long_trips_never():
    # With trips DOWN, aaa (1 floor up) never walks, and bbb (3 floors down) has a trip too long; both wait for A,
    # which comes down from 7, 1 tick a floor.
    spec = spec_of(starts=(7, 7, 7), features={"stairs": {"reach": 1, "after": 3, "per": 2, "trips": "DOWN"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=0 name=bbb from=4 to=1
    """)
    assert not [line for line in out if "WALK" in line or "ARRIVE" in line]
    assert [line for line in out if line.startswith("PASSENGER")] == [
        line for line in out if line.startswith("PASSENGER") and line.endswith(" 0")]


def test_a_walking_passenger_keeps_the_run_going():
    # A comes down from 7 for the call (4, DOWN), 1 tick a floor. aaa walks in the tally step of tick 2, so A, which
    # reached 5 at tick 2, halts at 4 at tick 3. The walk of 2 floors down takes 2 × 2 = 4 ticks: aaa arrives at tick
    # 6, and the run goes on until then although every car is idle.
    spec = spec_of(starts=(7, 7, 7), features={"stairs": {"reach": 2, "after": 3, "per": 2, "trips": "ALL"}})
    out = run(spec, "CALL at=0 name=aaa from=4 to=2")
    assert out == [
        "0 CALL aaa 4 DOWN", "0 ASSIGN 4 DOWN A", "0 DEPART A 7 DOWN",
        "2 WALK aaa 4",
        "3 HALT A 4",
        "6 ARRIVE aaa 2",
        "END 7", "PASSENGER aaa DONE 6 3 0 2", "CAR A 4 3 0", "CAR B 7 0 0",
    ]


def test_stairs_smoke_and_witnesses():
    smoke(["stairs", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("stairs", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("Waiting passengers", "A waiting passenger who may walk", "A walk down the stairs"):
        assert found.get(key, 0) >= 3, found
