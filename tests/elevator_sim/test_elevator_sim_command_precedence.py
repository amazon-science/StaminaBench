"""Which rule comes first when commands and modes meet the states of other features: power that comes back during a
quake, a SERVICE command for a car with a rider whose cancel is pending, and a car that becomes due for maintenance
while it is parking. Every expected line is derived from the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec


def test_frozen_open_car_keeps_its_riders_when_power_comes_back_during_a_quake():
    # Power and Earthquake: a car frozen while open with a rider gets back `OPEN` during a quake. Power says that it
    # does not open its door then: it keeps its riders until it closes, and opens again in the departure step. Tick 0:
    # ann's call 3 UP goes to B (distance 0), which opens there with UP in the departure step (3 open ticks). Tick 1:
    # ann boards B, its open ticks go down to 2. Tick 2: POWER, A is the emergency car and B freezes, open with 2 open
    # ticks. Tick 3: QUAKE until 11; B is frozen, not `OPEN`, so ann stays. Tick 5: POWER_ON, B is `OPEN` again with
    # ann; nobody may board, its open ticks go down to 1, and to 0 at tick 6: it closes, and in the departure step, an
    # `IDLE` car with a rider during a quake, it opens with `NONE` and ann escapes. It closes at tick 9.
    spec = spec_of(floors=7, starts=(0, 3), dwell=3, features={"power": {"car": "A", "calls": "KEEP"},
                                                                "earthquake": {"riders": "LEAVE", "calls": "KEEP"}})
    assert ("So a car that gets back the state `OPEN` while a quake lasts does not open its door then and keeps its "
            "riders until it closes its door; when the quake still lasts then, it opens its door again in the "
            "departure step, as an `IDLE` car with riders does during a quake, and its riders leave it.") in describe_spec(spec)
    out = run(spec, """
        CALL at=0 name=ann from=3 to=6
        POWER at=2 ticks=3
        QUAKE at=3 ticks=8
    """)
    assert out[:12] == ["0 CALL ann 3 UP", "0 ASSIGN 3 UP B", "0 OPEN B 3 UP", "1 BOARD ann B", "2 POWER_OFF A",
                        "3 QUAKE 11", "5 POWER_ON", "6 CLOSE B 3", "6 OPEN B 3 NONE", "6 ESCAPE ann B", "9 CLOSE B 3",
                        "END 10"]


def test_service_names_the_pending_cancel_of_a_rider_who_alights_at_a_forced_stop():
    # Service (NOW) and Cancel (NEXT): the rider whose cancel is pending alights at the forced stop and is cancelled
    # instead of waiting; Service says so, as Fire and Earthquake do. A takes ann and bob at the lobby at tick 1 and
    # departs UP; CANCEL at tick 2 makes ann's cancel pending (A is moving). SERVICE at tick 3: A, moving, stops at the
    # next floor it reaches, 3, at tick 4, with `NONE`: ann alights and is cancelled, bob alights and waits at 3.
    spec = spec_of(floors=7, starts=(0, 6), features={"cancel": {"riders": "NEXT"}, "service": {"mode": "NOW"}})
    assert ("A rider whose cancel is pending and whose destination is not that floor is cancelled right after its "
            "`ALIGHT` event instead of waiting (see Cancel).") in describe_spec(spec)
    out = run(spec, """
        CALL at=0 name=ann from=0 to=5
        CALL at=0 name=bob from=0 to=6
        CANCEL at=2 name=ann
        SERVICE at=3 car=A ticks=2
    """)
    assert out[:16] == ["0 CALL ann 0 UP", "0 CALL bob 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 BOARD ann A",
                        "1 BOARD bob A", "1 CLOSE A 0", "1 DEPART A 0 UP", "3 SERVICE A", "4 OPEN A 3 NONE",
                        "4 ALIGHT ann A", "4 CANCELLED ann", "4 ALIGHT bob A", "4 CALL bob 3 UP", "4 ASSIGN 3 UP B",
                        "4 CLOSE A 3"]


def test_parking_car_that_becomes_due_opens_at_its_parking_floor_toward_the_lobby():
    # Parking (OPEN) and Maintenance (LOBBY): a car that becomes due while it is parking still stops and opens at its
    # parking floor, but the lobby is one of its stops, so the rules of Cars give it `DOWN` there, not the `NONE` that
    # they give to a parking car with no other stop. B's parking floor is ⌊1 × 7 / 2⌋ = 3: it parks at tick 1 and
    # departs at tick 2 (travel 2). At the due tick 5, with pick MOST, B has reached 1 floor and A none: B is due. B
    # reaches 3 at tick 8 and opens with DOWN (rule 1: the lobby is beyond 3 in its direction), closes at once and
    # departs DOWN; it halts at the lobby at tick 14 and goes into maintenance there.
    spec = spec_of(floors=7, starts=(0, 6), travel=2, features={
        "maintenance": {"first": 5, "period": 25, "ticks": 3, "where": "LOBBY", "pick": "MOST"},
        "parking": {"after": 2, "floors": "SPREAD", "arrive": "OPEN"}})
    assert ("A car that is due for maintenance (see Maintenance) stops and opens its door at its parking floor by this "
            "rule too, but no passenger may board it, and as the lobby is one of its stops, the rules of Cars give it "
            "the direction `DOWN` there when that floor is above the lobby.") in describe_spec(spec)
    out = run(spec, """
        CALL at=9 name=ann from=0 to=1
    """)
    assert out[:6] == ["1 PARK B 3", "2 DEPART B 6 DOWN", "5 DUE B", "8 OPEN B 3 DOWN", "8 CLOSE B 3",
                       "8 DEPART B 3 DOWN"]
    assert "14 HALT B 0" in out and "14 MAINT B 0" in out
