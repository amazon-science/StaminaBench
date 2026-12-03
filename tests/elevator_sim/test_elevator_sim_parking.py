"""Parking on hand-derived workloads (expected lines derived from the texts of the Parking section)."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.elevator_sim.describe import describe_spec


def parking(after=2, floors="LOBBY", arrive="HALT"):
    return {"parking": {"after": after, "floors": floors, "arrive": arrive}}


def test_a_car_that_parks_keeps_the_run_going():
    # A takes aaa (0 -> 1) and is idle at 1 from tick 2: its parking count is 1 at the tally of 2, 4 at the tally
    # of 5, so it parks then (after 4). B delivers bbb at 2 and closes at 5, so at the end check of tick 6 every
    # passenger has terminated and every car is IDLE, but A is parking: the run goes on. A departs toward the lobby
    # at 6 (direction NONE, nearest stop 0) and halts there at 7, as it has no other stop. B's count is 3 at the
    # tally of 7, below 4, so it does not park, and the run ends at 8.
    spec = spec_of(starts=(0, 7, 0), features=parking(after=4))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=0 name=bbb from=6 to=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 6 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 6 DOWN B", "0 OPEN A 0 UP",
        "0 DEPART B 7 DOWN",
        "1 OPEN B 6 DOWN", "1 BOARD aaa A", "1 CLOSE A 0", "1 BOARD bbb B", "1 CLOSE B 6", "1 DEPART A 0 UP",
        "1 DEPART B 6 DOWN",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1",
        "5 OPEN B 2 NONE", "5 ALIGHT bbb B", "5 CLOSE B 2", "5 PARK A 0",
        "6 DEPART A 1 DOWN",
        "7 HALT A 0",
        "END 8", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 5 1 4", "CAR A 0 2 2 1", "CAR B 2 5 2 0",
    ]


def test_spread_floors_and_opening_at_the_parking_floor():
    # SPREAD with 8 floors and 2 cars: A parks at 0, B at ⌊1 × 8 / 2⌋ = 4. B, idle at 0 with no work, has the count
    # 2 at the tally of 1 and parks; it departs up at 2 and reaches 4 at 6, where it stops parking and, as arrive is
    # OPEN, stops and opens with NONE; nobody waits there, so it closes in the same doors step (dwell 1). A, idle
    # at 2 from tick 3, parks at the tally of 4, departs at 5 and opens at the lobby at 7.
    spec = spec_of(starts=(0, 0, 0), features=parking(floors="SPREAD", arrive="OPEN"))
    out = run(spec, "CALL at=0 name=aaa from=0 to=2")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 PARK B 4",
        "2 DEPART B 0 UP",
        "3 OPEN A 2 NONE", "3 ALIGHT aaa A", "3 CLOSE A 2",
        "4 PARK A 0",
        "5 DEPART A 2 DOWN",
        "6 OPEN B 4 NONE", "6 CLOSE B 4",
        "7 OPEN A 0 NONE", "7 CLOSE A 0",
        "END 8", "PASSENGER aaa DONE 3 1 2", "CAR A 0 4 3 1", "CAR B 4 4 1 1",
    ]


def test_a_call_assigned_to_a_parking_car_ends_its_parking():
    # A (at 5) parks at the tally of 1 and departs down at 2. At 3, bbb's call (3, UP) goes to A, the nearest car
    # (floor 4 against 1): A stops parking, and stops at 3 for its call in the opposite direction, as it has no
    # work beyond 3 downward. B, idle at 1 from tick 2, parks at the tally of 3 and halts at the lobby at 5.
    spec = spec_of(starts=(5, 0, 0), features=parking())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=1
        CALL at=3 name=bbb from=3 to=4
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP B", "0 OPEN B 0 UP",
        "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART B 0 UP", "1 PARK A 0",
        "2 OPEN B 1 NONE", "2 ALIGHT aaa B", "2 CLOSE B 1", "2 DEPART A 5 DOWN",
        "3 CALL bbb 3 UP", "3 ASSIGN 3 UP A", "3 PARK B 0",
        "4 OPEN A 3 UP", "4 BOARD bbb A", "4 CLOSE A 3", "4 DEPART A 3 UP", "4 DEPART B 1 DOWN",
        "5 OPEN A 4 NONE", "5 ALIGHT bbb A", "5 HALT B 0", "5 CLOSE A 4",
        "END 6", "PASSENGER aaa DONE 2 1 1", "PASSENGER bbb DONE 5 1 1", "CAR A 4 3 2 1", "CAR B 0 2 2 1",
    ]


def test_with_stop_any_a_parking_car_stops_on_its_way_and_a_rider_ends_its_parking():
    # stop_any: A parks at the tally of 1 and departs down from 5 at 2. bbb's call (2, DOWN) goes to B (floor 1
    # against 5), which rides up to 7 with aaa. A reaches 2 at 5 with work beyond (its parking floor 0) and room,
    # so it stops for bbb's call; bbb boards A, which stops parking, and the call goes off. A opens at 1 for bbb and
    # stays there: it parks again at the tally of 7 and halts at the lobby at 9. B parks at the tally of 9; the run
    # goes on while it travels from 7 to the lobby.
    spec = spec_of(starts=(5, 0, 0), stop_any=True, features=parking())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=7
        CALL at=2 name=bbb from=2 to=1
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP B", "0 OPEN B 0 UP",
        "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART B 0 UP", "1 PARK A 0",
        "2 CALL bbb 2 DOWN", "2 ASSIGN 2 DOWN B", "2 DEPART A 5 DOWN",
        "5 OPEN A 2 DOWN", "5 BOARD bbb A", "5 CLOSE A 2", "5 DEPART A 2 DOWN",
        "6 OPEN A 1 NONE", "6 ALIGHT bbb A", "6 CLOSE A 1",
        "7 PARK A 0",
        "8 OPEN B 7 NONE", "8 ALIGHT aaa B", "8 CLOSE B 7", "8 DEPART A 1 DOWN",
        "9 HALT A 0", "9 PARK B 0",
        "10 DEPART B 7 DOWN",
        "17 HALT B 0",
        "END 18", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 6 3 1", "CAR A 0 5 2 2", "CAR B 0 14 2 1",
    ]


def test_service_ends_parking():
    # Service EMPTY: A parks at the tally of 1 and departs at 2. The SERVICE command at 3 ends its parking, so A,
    # moving with no stop, halts at the next floor, 3, at 4 and goes out there in the departure step. It comes back
    # at 6 with the parking count 0, parks again at the tally of 7 (count 2) and halts at the lobby at 11. B parks
    # at the tally of 9, after it delivered aaa at 8.
    spec = spec_of(starts=(5, 0, 0), features={**parking(), "service": {"mode": "EMPTY"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=7
        SERVICE at=3 car=A ticks=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP B", "0 OPEN B 0 UP",
        "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART B 0 UP", "1 PARK A 0",
        "2 DEPART A 5 DOWN",
        "3 SERVICE A",
        "4 HALT A 3", "4 OUT A 3",
        "6 BACK A",
        "7 PARK A 0",
        "8 OPEN B 7 NONE", "8 ALIGHT aaa B", "8 CLOSE B 7", "8 DEPART A 3 DOWN",
        "9 PARK B 0",
        "10 DEPART B 7 DOWN",
        "11 HALT A 0",
        "17 HALT B 0",
        "END 18", "PASSENGER aaa DONE 8 1 7", "CAR A 0 5 0 2 2", "CAR B 0 14 2 0 1",
    ]


def test_the_express_car_halts_at_a_parking_floor_that_it_does_not_serve():
    # Express car B (the last car) serves 0 and 5 to 7; its SPREAD parking floor is ⌊1 × 8 / 2⌋ = 4, which it does
    # not serve. B parks at the tally of 1 and departs at 2; at 5 it reaches 4, stops parking and, by the rule of
    # Express, halts there without opening, although arrive is OPEN. A parks at the tally of 3 and opens at the
    # lobby at 5. aaa's call (0, UP) cannot go to B, as aaa's destination 1 is a floor that B does not serve.
    spec = spec_of(starts=(0, 7, 0), features={"express": {"car": "LAST", "low": 5, "serves": "HIGH"},
                                               **parking(floors="SPREAD", arrive="OPEN")})
    assert "halts there without opening its door" in describe_spec(spec)
    out = run(spec, "CALL at=0 name=aaa from=0 to=1")
    assert out[:out.index("END 6")] == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 PARK B 4",
        "2 OPEN A 1 NONE", "2 ALIGHT aaa A", "2 CLOSE A 1", "2 DEPART B 7 DOWN",
        "3 PARK A 0",
        "4 DEPART A 1 DOWN",
        "5 OPEN A 0 NONE", "5 HALT B 4", "5 CLOSE A 0",
    ]


def test_parking_smoke_and_witnesses():
    smoke(["parking", "patience", "service", "weights"], n_specs=8, n_workloads=10)
    found = witnessed_changes("parking", n_specs=6)
    assert found.get("add", 0) >= 5, found
    for key in ("Idle cars", "A parking car that reaches its parking floor", "A car"):
        assert found.get(key, 0) >= 4, (key, found)
