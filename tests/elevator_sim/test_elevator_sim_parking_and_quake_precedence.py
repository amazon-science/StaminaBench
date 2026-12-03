"""Which rule comes first when a command or a mode meets the state of a car set by another feature: an INDEP or FIRE
command for a car that is parking, the stop rules of Up-peak and Down-peak, and independent service, maintenance and
HOLD during a quake. Every expected line is derived from the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

PARKING_OPEN = {"parking": {"after": 2, "floors": "SPREAD", "arrive": "OPEN"}}
QUAKE = {"earthquake": {"riders": "LEAVE", "calls": "KEEP"}}


def test_independent_car_that_is_parking_does_not_stop_at_its_parking_floor():
    # Cars says that a car that reaches its parking floor while it is parking stops there and opens its door, unless it
    # is an independent car, and the stop rules of Parking, Up-peak and Down-peak name the independent car too. Here an
    # INDEP command comes for a car that is parking. The parking floor of B is ⌊1 × 7 / 2⌋ = 3; B parks in the tally
    # step of tick 1 (parking count 2) and departs at tick 2. The INDEP command at tick 3 does not end the parking. At
    # tick 5 B reaches 3, stops parking and, as an independent car with no riders and no other stop, halts there; it
    # opens in the departure step with the direction NONE and waits open. INDEP OFF at tick 7: its open ticks, 1, reach
    # 0 in the doors step and it closes.
    spec = spec_of(floors=7, starts=(0, 0), features={"independent": {"board": "ALL"}, **PARKING_OPEN})
    text = describe_spec(spec)
    assert ("A car that reaches its parking floor while it is parking also stops there and opens its door (see "
            "Parking), unless it is an independent car.") in text
    assert ("An independent car (see Independent service) does not stop at its parking floor by this rule, as it "
            "stops only at the destinations of its riders: as it has no riders and no other stop, it halts there, and "
            "it then opens its door in the departure step as an independent car with no riders. A car that enters "
            "independent service while it is parking stays parking.") in text
    out = run(spec, """
        INDEP at=3 car=B
        INDEP at=7 car=B
    """)
    assert out[:8] == ["1 PARK B 3", "2 DEPART B 0 UP", "3 INDEP B ON", "5 HALT B 3", "5 OPEN B 3 NONE",
                       "7 INDEP B OFF", "7 CLOSE B 3", "END 8"]


def test_car_under_recall_that_is_parking_goes_on_past_its_parking_floor():
    # The same stop rule against Fire: FIRE does not end the parking of B, and B, under recall, reaches its parking
    # floor 3 at tick 5, stops parking there, does not stop by the rule of Parking and goes on toward the recall floor
    # 6, where it opens at tick 8. A departs from 0 at the FIRE command's tick 3 and reaches 6 at tick 9. CLEAR at 14:
    # both parked cars get 1 open tick and close in the doors step; nothing is left, so the run ends at tick 15.
    spec = spec_of(floors=7, starts=(0, 0), features={"fire": {"floor": "TOP", "riders": "WAIT"}, **PARKING_OPEN})
    text = describe_spec(spec)
    assert "(see Parking), unless it is under recall." in text
    assert ("A car under recall (see Fire) does not stop at its parking floor by this rule: it takes the rules of Fire "
            "there, so that it stops there only when that floor is the recall floor (see Cars).") in text
    out = run(spec, """
        FIRE at=3
        CLEAR at=14
    """)
    assert out[:12] == ["1 PARK B 3", "2 DEPART B 0 UP", "3 FIRE", "3 DEPART A 0 UP", "8 OPEN B 6 NONE",
                        "8 RECALL B 6", "9 OPEN A 6 NONE", "9 RECALL A 6", "14 CLEAR", "14 CLOSE A 6", "14 CLOSE B 6",
                        "END 15"]


def test_stop_rules_of_up_peak_and_down_peak_name_cars_under_recall_and_independent_cars():
    spec = spec_of(floors=7, starts=(0, 0), features={"fire": {"floor": "TOP", "riders": "WAIT"},
                                                       "independent": {"board": "ALL"},
                                                       "uppeak": {"on": 2, "mode": "OPEN", "hold": 1},
                                                       "downpeak": {"on": 2, "floor": "TOP", "arrive": "OPEN"}})
    text = describe_spec(spec)
    assert ("A car that reaches the lobby while it is sent there for up-peak also stops there and opens its door (see "
            "Up-peak), unless it is under recall or an independent car.") in text
    assert ("A car that reaches the floor that it is sent to for down-peak also stops there and opens its door (see "
            "Down-peak), unless it is under recall or an independent car.") in text
    assert "A car that enters independent service while it is sent to the lobby stays sent to the lobby." in text
    assert "A car that enters independent service while it is sent for down-peak stays sent for down-peak." in text


def test_independent_car_with_no_riders_opens_during_a_quake():
    # Earthquake says that during a quake an IDLE car with no riders stays IDLE, but that the rules of the departure
    # step before its own apply first, and Independent service that an idle independent car with no riders opens in the
    # departure step. A enters independent service at tick 2, during the quake, and opens in the departure step of tick
    # 2 with the direction NONE; it stays open, as an independent car with no riders, until INDEP OFF at tick 6, when
    # its open ticks reach 0 in the doors step. The quake does not keep the run going.
    spec = spec_of(floors=7, starts=(3, 0), features={"independent": {"board": "ALL"}, **QUAKE})
    text = describe_spec(spec)
    assert ("in the departure step, an `IDLE` car does not depart: it opens its door at its floor when it has riders, "
            "and otherwise it stays `IDLE` (see Ticks). The rules of that step that come before this one apply first, "
            "also during a quake: an independent car with no riders opens its door at its floor (see Independent "
            "service).") in text
    assert "it opens its door at its floor in the departure step (see Ticks), also while a quake lasts" in text
    out = run(spec, """
        QUAKE at=1 ticks=4
        INDEP at=2 car=A
        INDEP at=6 car=A
    """)
    assert out[:7] == ["1 QUAKE 5", "2 INDEP A ON", "2 OPEN A 3 NONE", "5 QUAKE_END", "6 INDEP A OFF",
                       "6 CLOSE A 3", "END 7"]


def test_due_car_goes_into_maintenance_during_a_quake():
    # A is due at tick 3 at the lobby with no riders: the rule of Maintenance in the departure step comes before the
    # rule of the quake, so A goes into maintenance at tick 3 and ends it at tick 3 + 3. The quake ends at tick 7;
    # bob's call at tick 8 goes to A, the nearest car, which opens for it at the lobby.
    spec = spec_of(floors=7, starts=(0, 3), features={
        "maintenance": {"first": 3, "period": 30, "ticks": 3, "where": "LOBBY", "pick": "TURN"}, **QUAKE})
    text = describe_spec(spec)
    # With maintenance at the lobby, both sentences name the due car at the lobby.
    assert "also during a quake: a due car at the lobby goes into maintenance by the rules of Maintenance." in text
    assert "A due car at the lobby goes into maintenance by these rules also while a quake lasts" in text
    out = run(spec, """
        QUAKE at=1 ticks=6
        CALL at=8 name=bob from=0 to=2
    """)
    assert out[:8] == ["1 QUAKE 7", "3 DUE A", "3 MAINT A 0", "6 MAINT_END A", "7 QUAKE_END", "8 CALL bob 0 UP",
                       "8 ASSIGN 0 UP A", "8 OPEN A 0 UP"]


def test_hold_opens_an_idle_car_during_a_quake_with_the_direction_none():
    # Holddoor: a HOLD opens an IDLE car at once; Earthquake gives a car that opens during a quake the direction NONE.
    # The call 5 UP goes to A (distance 2) at tick 0. The quake at tick 1 keeps it (calls KEEP); A reaches 5 at tick 2
    # and opens there with NONE, nobody may board, and it closes at once; with keep on, the call stays A's. HOLD at
    # tick 3: by Cars, A would take UP, the direction of its call of the floor; it takes NONE, and gets 1 + 1 open
    # ticks, so it closes at tick 4. At QUAKE_END (tick 9) A opens for its call with UP and ann boards at tick 10.
    spec = spec_of(floors=7, starts=(3, 0), keep=True, features={"holddoor": {"moving": "FAIL"}, **QUAKE})
    text = describe_spec(spec)
    assert ("the car opens its door at its floor at once, with the direction that the rules of Cars give, or the "
            "direction `NONE` when the rules of Earthquake give that direction to a car that opens its door, whatever "
            "the rules of Cars give. This holds also while a quake lasts: the car opens its door, and its riders leave "
            "it as Earthquake says for a car that opens during a quake.") in text
    out = run(spec, """
        CALL at=0 name=ann from=5 to=6
        QUAKE at=1 ticks=8
        HOLD at=3 car=A ticks=1
    """)
    assert out[:16] == ["0 CALL ann 5 UP", "0 ASSIGN 5 UP A", "0 DEPART A 3 UP", "1 QUAKE 9", "2 OPEN A 5 NONE",
                        "2 CLOSE A 5", "3 HOLD A", "3 OPEN A 5 NONE", "4 CLOSE A 5", "9 QUAKE_END", "9 OPEN A 5 UP",
                        "10 BOARD ann A", "10 CLOSE A 5", "10 DEPART A 5 UP", "11 OPEN A 6 NONE", "11 ALIGHT ann A"]
