"""Inspection on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_riders_stops_at_every_floor_and_travels_slower():
    # INSPECT at tick 1 comes before A's departure, so A takes 1 + 1 = 2 ticks per floor and, with a rider, stops and
    # opens at 1 and 2. Inspection ends at the start of the commands step of tick 6, after A departed from 2 at tick 5
    # with 2 ticks for that floor, so it reaches 3 at tick 7. The inspected field counts the openings at 1 and 2.
    spec = spec_of(starts=(0, 7, 0), features={"inspection": {"calls": "KEEP", "stops": "RIDERS"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        INSPECT at=1 car=A ticks=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 INSPECT A", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 1 UP", "3 CLOSE A 1", "3 DEPART A 1 UP",
        "5 OPEN A 2 UP", "5 CLOSE A 2", "5 DEPART A 2 UP",
        "6 INSPECT_END A",
        "7 OPEN A 3 NONE", "7 ALIGHT aaa A", "7 CLOSE A 3",
        "END 8", "PASSENGER aaa DONE 7 1 6", "CAR A 3 3 4 2", "CAR B 7 0 0 0",
    ]


WORKLOAD = """
    CALL at=0 name=aaa from=4 to=6
    INSPECT at=1 car=A ticks=3
"""


def test_keep_the_car_keeps_its_call():
    # A (car order) gets the call of 4 and departs at 0. INSPECT at 1: it keeps the call. With no riders it does not
    # stop on the way; it reached 1 at tick 1 and goes on past 2 (tick 2) and 3 (tick 4) with 2 ticks per floor, and
    # inspection ends at tick 4 after it went on past 3, so it reaches 4 at tick 6.
    spec = spec_of(features={"inspection": {"calls": "KEEP", "stops": "RIDERS"}})
    assert run(spec, WORKLOAD) == [
        "0 CALL aaa 4 UP", "0 ASSIGN 4 UP A", "0 DEPART A 0 UP",
        "1 INSPECT A",
        "4 INSPECT_END A",
        "6 OPEN A 4 UP", "6 BOARD aaa A", "6 CLOSE A 4", "6 DEPART A 4 UP",
        "8 OPEN A 6 NONE", "8 ALIGHT aaa A", "8 CLOSE A 6",
        "END 9", "PASSENGER aaa DONE 8 6 2", "CAR A 6 6 2 0", "CAR B 0 0 0 0",
    ]


def test_drop_the_call_goes_to_the_other_car():
    # With DROP the call loses A at tick 1 and goes to B; A has no work and halts at 2.
    spec = spec_of(features={"inspection": {"calls": "DROP", "stops": "RIDERS"}})
    assert run(spec, WORKLOAD) == [
        "0 CALL aaa 4 UP", "0 ASSIGN 4 UP A", "0 DEPART A 0 UP",
        "1 INSPECT A", "1 ASSIGN 4 UP B", "1 DEPART B 0 UP",
        "2 HALT A 2",
        "4 INSPECT_END A",
        "5 OPEN B 4 UP", "5 BOARD aaa B", "5 CLOSE B 4", "5 DEPART B 4 UP",
        "7 OPEN B 6 NONE", "7 ALIGHT aaa B", "7 CLOSE B 6",
        "END 8", "PASSENGER aaa DONE 7 5 2", "CAR A 2 2 0 0", "CAR B 6 6 2 0",
    ]


def test_always_stops_without_riders_too():
    # With ALWAYS, A stops at 2 (tick 2) and, after a 2-tick floor, at 3 (tick 4, in the motion step, before its
    # inspection ends in the commands step). From 3 it departs with 1 tick per floor.
    spec = spec_of(features={"inspection": {"calls": "KEEP", "stops": "ALWAYS"}})
    assert run(spec, WORKLOAD) == [
        "0 CALL aaa 4 UP", "0 ASSIGN 4 UP A", "0 DEPART A 0 UP",
        "1 INSPECT A",
        "2 OPEN A 2 UP", "2 CLOSE A 2", "2 DEPART A 2 UP",
        "4 OPEN A 3 UP", "4 INSPECT_END A", "4 CLOSE A 3", "4 DEPART A 3 UP",
        "5 OPEN A 4 UP", "5 BOARD aaa A", "5 CLOSE A 4", "5 DEPART A 4 UP",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "END 8", "PASSENGER aaa DONE 7 5 2", "CAR A 6 6 4 2", "CAR B 0 0 0 0",
    ]


def test_inspect_failed():
    spec = spec_of(features={"inspection": {"calls": "KEEP", "stops": "RIDERS"}})
    out = run(spec, """
        INSPECT at=0 car=C ticks=2
        INSPECT at=0 car=B ticks=2
        INSPECT at=1 car=B ticks=2
    """)
    # The end check of tick 2 finds every command done and every car idle, so the run ends before B's inspection.
    assert out == ["0 INSPECT_FAILED C", "0 INSPECT B", "1 INSPECT_FAILED B",
                   "END 2", "CAR A 0 0 0 0", "CAR B 0 0 0 0"]


def test_inspection_smoke_and_witnesses():
    smoke(["inspection"], n_specs=6, n_workloads=10)
    smoke(["patience", "service", "breakdowns", "fire", "independent", "maintenance", "inspection", "weights"],
          n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("inspection", n_specs=5)
    assert found.get("add", 0) >= 4 and sum(v for k, v in found.items() if k != "add") >= 8, found
