"""Crowding on hand-derived workloads: the check at the end of the commands step, crowded calls first, the extra open
tick, the car with the most room, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def crowding(mode="TICK", crowd=3):
    return {"crowding": {"crowd": crowd, "mode": mode}}


FLOOR_FOUR = """
    CALL at=0 name=aaa from=1 to=7
    CALL at=0 name=bbb from=4 to=0
    CALL at=0 name=ccc from=4 to=0
    CALL at=0 name=ddd from=4 to=6
"""


def test_crowded_calls_first_and_the_extra_tick():
    # Three passengers wait at 4 at the end of the commands step of tick 0: CROWDED 4. With LEAST the crowded calls
    # come first, in waiting order: (4, DOWN) to B (no calls, distance 3), (4, UP) to A (no calls against B's one),
    # then (1, UP) to A (1 call each, A nearer). B opens at 4 at tick 3 with 2 open ticks, 1 more for the crowded
    # floor. A opens there at tick 4 in the motion step, before the check of tick 4, so the floor is still crowded
    # and A gets 2 open ticks too; the check of tick 4 then finds 1 passenger: CLEARED 4. Floor 4 was crowded at the
    # tally steps of ticks 0 to 3.
    spec = spec_of(starts=(0, 7, 0), policy="LEAST", features=crowding())
    assert run(spec, FLOOR_FOUR) == [
        "0 CALL aaa 1 UP", "0 CALL bbb 4 DOWN", "0 CALL ccc 4 DOWN", "0 CALL ddd 4 UP", "0 CROWDED 4",
        "0 ASSIGN 4 DOWN B", "0 ASSIGN 4 UP A", "0 ASSIGN 1 UP A", "0 DEPART A 0 UP", "0 DEPART B 7 DOWN",
        "1 OPEN A 1 UP", "1 BOARD aaa A", "1 CLOSE A 1", "1 DEPART A 1 UP",
        "3 OPEN B 4 DOWN", "3 BOARD bbb B", "3 BOARD ccc B",
        "4 OPEN A 4 UP", "4 CLEARED 4", "4 BOARD ddd A", "4 CLOSE B 4", "4 DEPART B 4 DOWN",
        "5 CLOSE A 4", "5 DEPART A 4 UP",
        "7 OPEN A 6 UP", "7 ALIGHT ddd A", "7 CLOSE A 6", "7 DEPART A 6 UP",
        "8 OPEN A 7 NONE", "8 ALIGHT aaa A", "8 OPEN B 0 NONE", "8 ALIGHT bbb B", "8 ALIGHT ccc B",
        "8 CLOSE A 7", "8 CLOSE B 0",
        "END 9", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 8 3 5", "PASSENGER ccc DONE 8 3 5",
        "PASSENGER ddd DONE 7 4 3", "CAR A 7 7 4", "CAR B 0 7 2", "CROWDING 1 4",
    ]


def test_without_the_order_least_gives_both_calls_of_floor_four_to_b():
    # With 4 passengers needed, floor 4 is never crowded: (1, UP) goes first to A, then (4, DOWN) to B (no calls) and
    # (4, UP) to B (1 call each, B nearer).
    out = run(spec_of(starts=(0, 7, 0), policy="LEAST", features=crowding(crowd=4)), FLOOR_FOUR)
    assert out[4:7] == ["0 ASSIGN 1 UP A", "0 ASSIGN 4 DOWN B", "0 ASSIGN 4 UP B"]
    assert out[-1] == "CROWDING 0 0"


def test_room_gives_the_crowded_calls_to_the_car_with_the_fewest_riders():
    # aaa and bbb ride A up from the lobby. At tick 2 three passengers wait at 3: CROWDED 3. NEAREST would give
    # (3, UP) to A (floor 1, distance 2, against 4 for B), but with ROOM both crowded calls go to B, which has no
    # riders. B opens at 3 at tick 6 with DOWN (both calls of 3 are its calls), takes eee and closes; (3, UP) loses
    # B (keep is off), the check of tick 7 clears the floor, and (3, UP), no longer crowded, goes to the nearest
    # car: B at 2 (A is at 6).
    spec = spec_of(starts=(0, 7, 0), features=crowding(mode="ROOM"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=7
        CALL at=0 name=bbb from=0 to=7
        CALL at=2 name=ccc from=3 to=5
        CALL at=2 name=ddd from=3 to=6
        CALL at=2 name=eee from=3 to=1
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL ccc 3 UP", "2 CALL ddd 3 UP", "2 CALL eee 3 DOWN", "2 CROWDED 3", "2 ASSIGN 3 UP B",
        "2 ASSIGN 3 DOWN B", "2 DEPART B 7 DOWN",
        "6 OPEN B 3 DOWN", "6 BOARD eee B", "6 CLOSE B 3", "6 DEPART B 3 DOWN",
        "7 CLEARED 3", "7 ASSIGN 3 UP B",
        "8 OPEN A 7 NONE", "8 ALIGHT aaa A", "8 ALIGHT bbb A", "8 OPEN B 1 UP", "8 ALIGHT eee B", "8 CLOSE A 7",
        "8 CLOSE B 1", "8 DEPART B 1 UP",
        "10 OPEN B 3 UP", "10 BOARD ccc B", "10 BOARD ddd B", "10 CLOSE B 3", "10 DEPART B 3 UP",
        "12 OPEN B 5 UP", "12 ALIGHT ccc B", "12 CLOSE B 5", "12 DEPART B 5 UP",
        "13 OPEN B 6 NONE", "13 ALIGHT ddd B", "13 CLOSE B 6",
        "END 14", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 8 1 7", "PASSENGER ccc DONE 12 8 2",
        "PASSENGER ddd DONE 13 8 3", "PASSENGER eee DONE 8 4 2", "CAR A 7 7 2", "CAR B 6 11 5", "CROWDING 1 5",
    ]


def test_room_does_not_move_the_round_turn():
    # ROUND, with the doors step before the assignment step: (0, UP) at tick 0 goes to A, the first car. At tick 1
    # aaa boards A, and then the crowded calls of floor 5 go by ROOM to the car with the fewest riders, B, for both.
    # These assignments do not count for ROUND: the next call that ROUND assigns, (2, UP) at tick 2, goes to the car
    # after A, the last car that ROUND itself chose: B again.
    spec = spec_of(policy="ROUND", dwell=2, assign_first=False, features=crowding(mode="ROOM"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=7
        CALL at=1 name=bbb from=5 to=6
        CALL at=1 name=ccc from=5 to=6
        CALL at=1 name=ddd from=5 to=1
        CALL at=2 name=eee from=2 to=3
    """)
    assert out[:15] == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 5 UP", "1 CALL ccc 5 UP", "1 CALL ddd 5 DOWN", "1 CROWDED 5", "1 BOARD aaa A",
        "1 ASSIGN 5 UP B", "1 ASSIGN 5 DOWN B", "1 DEPART B 0 UP",
        "2 CALL eee 2 UP", "2 CLOSE A 0", "2 ASSIGN 2 UP B", "2 DEPART A 0 UP",
    ]


def test_crowding_smoke_and_witnesses():
    smoke(["crowding"], n_specs=10, n_workloads=10)
    smoke(["crowding", "priority", "callage", "repress", "reassign", "groups", "uppeak", "doortime", "fire"],
          n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("crowding", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
