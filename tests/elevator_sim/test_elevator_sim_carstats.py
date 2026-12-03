"""Car statistics (carstats), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# Events: 0 OPEN A 0 UP; 1 BOARD aaa A, BOARD bbb A, DEPART A 0 UP; 2 DEPART B 7 DOWN (for ccc at 5); A goes on at
# 1, 2; 4 OPEN A 3 UP (aaa alights), OPEN B 5 DOWN, BOARD ccc B, both close, DEPART A 3 UP, DEPART B 5 DOWN; A goes
# on at 4 and opens at 5 at tick 6 (NONE, bbb alights) and closes; B goes on at 4 to 1 and opens at 0 at tick 9;
# END 10.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# See test_elevator_sim_waitstats.py: bbb gives up at tick 0, B (which departed for it) halts at 6 at tick 1; A goes
# out of service at floor 2 at tick 3 after aaa alights, and is back at tick 6; B departs at 3 from 6 DOWN, opens at
# 2 at tick 7, takes aaa, departs UP and opens at 5 at tick 10; END 11.
MODELS = """
    CALL at=0 name=aaa from=0 to=5 patience=20
    CALL at=0 name=bbb from=6 to=7 patience=1
    SERVICE at=2 car=A ticks=3
"""


def car_lines(out):
    return [line for line in out if line.startswith("CAR ")]


def core_run(carried, moving):
    return car_lines(run(spec_of(starts=(0, 7, 0), features={"carstats": {"carried": carried, "moving": moving}}),
                         CORE))


def test_boards_and_every_moving_tick():
    # A: departs 2 (ticks 1, 4), halts 0, BOARD events 2, most 2 (after bbb boards). Its state at the tally steps of
    # ticks 0 to 9: OPEN at 0, MOVING at 1 to 5 (it closes and departs again at 4), IDLE at 6 to 9: moving 5, open 1,
    # idle 4. B: departs 2 (ticks 2, 4), carried 1, most 1, IDLE at 0 and 1, MOVING at 2 to 8, IDLE at 9: 7, 0, 3.
    # The core fields come first: floor, floors, opens.
    assert core_run("BOARDS", "ALL") == ["CAR A 5 5 3 2 0 2 2 5 1 4", "CAR B 0 7 2 2 0 1 1 7 0 3"]


def test_rider_floors_and_loaded_moving_ticks():
    # Rider floors of A: it reaches 1, 2 and 3 with 2 riders and 4, 5 with 1: 8. B reaches 6 and 5 empty, then 4 to 0
    # with ccc: 5. With LOADED, B's ticks 2 and 3 (empty) do not count in moving: 5; every moving tick of A has a
    # rider (bbb from tick 4 on): 5.
    assert core_run("FLOORS", "LOADED") == ["CAR A 5 5 3 2 0 8 2 5 1 4", "CAR B 0 7 2 2 0 5 1 5 0 3"]


def test_halts_and_out_of_service():
    # A: departs 1 (tick 1), BOARD 1, most 1; OPEN at tick 0, MOVING at 1 and 2, OUT at 3 to 5 (it went out in the
    # doors step of tick 3), counted in none of the three; IDLE at 6 to 10: 2, 1, 5. The service field out comes
    # before the car statistics: 3. B: departs 3 (ticks 0, 3, 7), halts 1 (tick 1), BOARD 1; MOVING at 0, 3 to 9
    # (it opens at 2 at tick 7 and closes and departs again in the same tick), IDLE at 1, 2 and 10: 8, 0, 3.
    spec = spec_of(starts=(0, 7, 0), features={"patience": {"limit": 9, "counts": "ALL"}, "service": {"mode": "NOW"},
                                               "carstats": {"carried": "BOARDS", "moving": "ALL"}})
    assert car_lines(run(spec, MODELS)) == ["CAR A 2 2 2 3 1 0 1 1 2 1 5", "CAR B 5 8 2 0 3 1 1 1 8 0 3"]
    # Rider floors: A reaches 1 and 2 with aaa: 2; B reaches 6, 5, 4, 3, 2 empty and 3, 4, 5 with aaa: 3. With LOADED,
    # A moved with aaa at 1 and 2, and B at 7, 8 and 9.
    spec = spec.with_param("carstats", "carried", "FLOORS").with_param("carstats", "moving", "LOADED")
    assert car_lines(run(spec, MODELS)) == ["CAR A 2 2 2 3 1 0 2 1 2 1 5", "CAR B 5 8 2 0 3 1 3 1 3 0 3"]


def test_carstats_smoke_and_witnesses():
    smoke(["carstats", "patience", "service", "weights"], n_specs=6, n_workloads=10)
    found = witnessed_changes("carstats", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The field carried of a CAR line", "The field moving of a CAR line"):
        assert found.get(key, 0) >= 5, found
