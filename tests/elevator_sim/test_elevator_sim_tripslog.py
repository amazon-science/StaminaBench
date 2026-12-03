"""Trip logs (tripslog), on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

# Events (see test_elevator_sim_carstats.py): 0 OPEN A 0 UP; 1 BOARD aaa A, BOARD bbb A, DEPART A 0 UP; 2 DEPART B 7
# DOWN (for ccc at 5); A goes on at 1 and 2; 4 OPEN A 3 UP (aaa alights), OPEN B 5 DOWN, BOARD ccc B, both close and
# depart; A goes on at 4 and opens at 5 at tick 6 (bbb alights); B goes on at 4, 3, 2 and 1 and opens at 0 at tick 9
# (ccc alights); END 10. PASSENGER lines: aaa DONE 4 1 3, bbb DONE 6 1 5, ccc DONE 9 2 5.
CORE = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=5
    CALL at=2 name=ccc from=5 to=0
"""

# See test_elevator_sim_carstats.py: bbb gives up at tick 0; aaa boards A at tick 1, A reaches 1 and goes on, A
# (going out of service) stops at 2 at tick 3, where aaa alights and waits again; B opens at 2 at tick 7, aaa boards
# it, B goes on at 3 and 4 and opens at 5 at tick 10, where aaa alights; END 11.
MODELS = """
    CALL at=0 name=aaa from=0 to=5 patience=20
    CALL at=0 name=bbb from=6 to=7 patience=1
    SERVICE at=2 car=A ticks=3
"""


def passenger_lines(out):
    return [line for line in out if line.startswith("PASSENGER ")]


def core_spec(floors, tick):
    return spec_of(starts=(0, 7, 0), features={"tripslog": {"floors": floors, "tick": tick}})


def test_reached_floors_and_first_boarding():
    # aaa rides A to floors 1, 2 and 3 (it alights at 3, which counts): 3; bbb to 1, 2, 3, 4, 5: 5; ccc rides B to
    # 4, 3, 2, 1, 0: 5. Each boarded once, aaa and bbb at tick 1 into A, ccc at tick 4 into B.
    assert passenger_lines(run(core_spec("REACHED", "FIRST_BOARD"), CORE)) == [
        "PASSENGER aaa DONE 4 1 3 1 A 1 3", "PASSENGER bbb DONE 6 1 5 1 A 1 5", "PASSENGER ccc DONE 9 2 5 1 B 4 5"]


def test_passed_floors_and_last_alighting():
    # Only the floors that the car goes on past count: aaa 1 and 2 (A stops at 3): 2; bbb 1, 2 and 4 (A stops at 3
    # and 5): 3; ccc 4, 3, 2 and 1 (B stops at 0): 4. The tick is that of the ALIGHT event: 4, 6 and 9.
    assert passenger_lines(run(core_spec("PASSED", "LAST_ALIGHT"), CORE)) == [
        "PASSENGER aaa DONE 4 1 3 1 A 4 2", "PASSENGER bbb DONE 6 1 5 1 A 6 3", "PASSENGER ccc DONE 9 2 5 1 B 9 4"]


def test_two_boardings_after_a_service_stop():
    spec = spec_of(starts=(0, 7, 0), features={"patience": {"limit": 9, "counts": "ALL"}, "service": {"mode": "NOW"},
                                               "tripslog": {"floors": "REACHED", "tick": "FIRST_BOARD"}})
    # aaa: two BOARD events (A at tick 1, B at tick 7), the last into B; first boarding at tick 1. Floors: A reaches 1
    # and 2 with it (it alights at 2), B reaches 3, 4 and 5 with it: 5. bbb never boarded: 0 - - 0.
    assert passenger_lines(run(spec, MODELS)) == ["PASSENGER aaa DONE 10 5 5 2 B 1 5",
                                                  "PASSENGER bbb LEFT 0 1 0 0 - - 0"]
    # The last ALIGHT event of aaa is at tick 10, and its first one (forced, at floor 2) at tick 3 does not count.
    # Floors passed: A goes on at 1 (it stops at 2), B goes on at 3 and 4 (it stops at 5): 3.
    spec = spec.with_param("tripslog", "tick", "LAST_ALIGHT").with_param("tripslog", "floors", "PASSED")
    assert passenger_lines(run(spec, MODELS)) == ["PASSENGER aaa DONE 10 5 5 2 B 10 3",
                                                  "PASSENGER bbb LEFT 0 1 0 0 - - 0"]


def test_evacuation_is_not_an_alighting():
    # Fire service with the recall floor at the top, floor 7, and riders who leave. aaa boards A at tick 1 (see CORE)
    # and A departs UP; FIRE at tick 2: A, moving toward 7, goes on past every floor, its destination 3 too, and
    # opens at 7 at tick 8, where aaa leaves with EVACUATE (ride 7). Its floors: A reaches 1 to 7 with it, the recall
    # floor included: 7; the floors passed are 1 to 6: 6. It never alighted: its tick is `-`. CLEAR lets the run end.
    spec = spec_of(starts=(0, 7, 0), features={"fire": {"floor": "TOP", "riders": "LEAVE"},
                                               "tripslog": {"floors": "REACHED", "tick": "LAST_ALIGHT"}})
    workload = """
        CALL at=0 name=aaa from=0 to=3
        FIRE at=2
        CLEAR at=10
    """
    out = run(spec, workload)
    assert "8 EVACUATE aaa A" in out
    assert passenger_lines(out) == ["PASSENGER aaa LEFT 8 1 7 1 A - 7"]
    out = run(spec.with_param("tripslog", "floors", "PASSED"), workload)
    assert passenger_lines(out) == ["PASSENGER aaa LEFT 8 1 7 1 A - 6"]


def test_tripslog_smoke_and_witnesses():
    smoke(["tripslog", "patience", "service", "weights", "fire", "groups", "errands"], n_specs=6, n_workloads=10)
    found = witnessed_changes("tripslog", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("The field floors of a PASSENGER line", "The field tick of a PASSENGER line is"):
        assert found.get(key, 0) >= 5, found
