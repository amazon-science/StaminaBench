"""Which rule comes first for what a moving car does at the floor it reaches in the motion step, where Fire,
Earthquake, the rules by which a car goes on (Independent service, Closed floors, Express, VIP), the rules by which it
stops (Service, Inspection, the sending of Parking, Up-peak, Down-peak, Homing and Spread) and Bypass meet. Every
expected line is derived from the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

PARK_HALT = {"parking": {"after": 2, "floors": "LOBBY", "arrive": "HALT"}}
INSPECT_ALWAYS = {"inspection": {"calls": "KEEP", "stops": "ALWAYS"}}


# ---------------------------------------------------------------------------------------------------------------
# Independent and express cars at a floor where Parking, Up-peak or Inspection makes a car stop
# ---------------------------------------------------------------------------------------------------------------

def test_independent_parking_car_halts_at_its_parking_floor():
    # A parks at tick 1 (parking count 2 at its tally step) and departs at 2; INDEP at 3 makes it an independent car
    # that stays parking (Parking). Travel 2: it reaches 3, 2, 1 and 0 at ticks 4, 6, 8 and 10. At 0 it stops parking;
    # an independent car does not stop at its parking floor by the rule of Parking: with no riders and no other stop it
    # halts, and it opens in the departure step as an independent car with no riders, with the direction NONE
    # (Independent service). It stays open (open ticks 1) until INDEP OFF at 14, and closes in that doors step.
    spec = spec_of(floors=8, starts=(4, 0), travel=2, features={
        "parking": {"after": 2, "floors": "LOBBY", "arrive": "OPEN"}, "independent": {"board": "ALL"}})
    text = describe_spec(spec)
    assert ("A car that reaches its parking floor while it is parking also stops there and opens its door (see "
            "Parking), unless it is an independent car.") in text
    assert ("An independent car (see Independent service) does not stop at its parking floor by this rule, as it "
            "stops only at the destinations of its riders") in text
    out = run(spec, """
        INDEP at=3 car=A
        INDEP at=14 car=A
    """)
    assert out == ["1 PARK A 0", "2 DEPART A 4 DOWN", "3 INDEP A ON", "10 HALT A 0", "10 OPEN A 0 NONE",
                   "14 INDEP A OFF", "14 CLOSE A 0", "END 15", "CAR A 0 4 1 0 1", "CAR B 0 0 0 0 0"]


def test_independent_car_sent_to_the_lobby_halts_there():
    # The same rule for Up-peak in mode OPEN. Capacity 2 and keep on: A opens at the lobby for its call at tick 0, three
    # passengers wait there, so the group enters up-peak and B, idle at 1, is sent to the lobby. At 1, A takes ann and
    # bob and keeps the call of cid; B departs (travel 2). INDEP at 2: B is an independent car, still sent. At 3 it
    # reaches the lobby: an independent car does not stop there by the rule of Up-peak, so it halts, and it opens in the
    # departure step with the direction NONE (Independent service). cid boards it at 4.
    spec = spec_of(floors=6, starts=(0, 1), capacity=2, travel=2, keep=True, features={
        "uppeak": {"on": 2, "mode": "OPEN", "hold": 1}, "independent": {"board": "ALL"}})
    text = describe_spec(spec)
    assert ("A car that reaches the lobby while it is sent there for up-peak also stops there and opens its door "
            "(see Up-peak), unless it is an independent car.") in text
    out = run(spec, """
        CALL at=0 name=ann from=0 to=5
        CALL at=0 name=bob from=0 to=5
        CALL at=0 name=cid from=0 to=5
        INDEP at=2 car=B
        INDEP at=20 car=B
    """)
    assert out[:16] == ["0 CALL ann 0 UP", "0 CALL bob 0 UP", "0 CALL cid 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
                        "0 PEAK UP", "0 LOBBY B", "1 BOARD ann A", "1 BOARD bob A", "1 CLOSE A 0",
                        "1 DEPART A 0 UP", "1 DEPART B 1 DOWN", "2 INDEP B ON", "3 HALT B 0", "3 OPEN B 0 NONE",
                        "4 BOARD cid B"]


def test_express_car_in_inspection_mode_passes_the_floors_that_it_does_not_serve():
    # A, the express car, serves 0, 2, 4 and 6. ann boards it at 1, when it is already in inspection mode (stops
    # RIDERS), and it departs (travel 1 + 1). It never stops at 1 and 3, which it does not serve, also in inspection
    # mode (Express; Cars names the express car among the cars that the rule of Inspection does not make stop), and it
    # stops at 2 by the rule of Inspection (it has a rider) and at 4 for ann.
    spec = spec_of(floors=8, starts=(0, 7), features={"express": {"car": "A", "serves": "EVEN", "low": 2},
                                                      "inspection": {"calls": "KEEP", "stops": "RIDERS"}})
    text = describe_spec(spec)
    assert "This holds also when the express car is in inspection mode (see Inspection)." in text
    assert ("A car in inspection mode also stops and opens its door at every floor it reaches while it has riders "
            "(see Inspection), unless it is the express car at a floor that it does not serve (see Express).") in text
    out = run(spec, """
        CALL at=0 name=ann from=0 to=4
        INSPECT at=1 car=A ticks=30
    """)
    assert out == ["0 CALL ann 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 INSPECT A", "1 BOARD ann A",
                   "1 CLOSE A 0", "1 DEPART A 0 UP", "5 OPEN A 2 UP", "5 CLOSE A 2", "5 DEPART A 2 UP",
                   "9 OPEN A 4 NONE", "9 ALIGHT ann A", "9 CLOSE A 4", "END 10", "PASSENGER ann DONE 9 1 8",
                   "CAR A 4 4 3 2", "CAR B 7 0 0 0"]


def test_inspection_section_points_to_the_exceptions_of_cars():
    # Inspection says that a car in inspection mode stops "at every floor it reaches", but for the cars that Cars names
    # as cars that this rule does not make stop.
    spec = spec_of(features={"fire": {"floor": "LOBBY", "riders": "WAIT"}, **INSPECT_ALWAYS})
    assert ("stops and opens its door at every floor it reaches, but for the cars that Cars names (see Cars)."
            in describe_spec(spec))
    spec = spec_of(features=INSPECT_ALWAYS)
    assert "but for the cars that Cars names" not in describe_spec(spec)


# ---------------------------------------------------------------------------------------------------------------
# Parking (HALT) and Up-peak (HOLD): reaching the floor that a car is sent to is no reason to stop
# ---------------------------------------------------------------------------------------------------------------

HALT_SENTENCE = ("Reaching that floor is no reason to stop: the car stops there, goes on or halts by the rules of "
                 "Cars. As a parking car has no riders and no calls, it halts there when it has no other stop and no "
                 "rule of Cars makes it stop there.")


def test_parking_car_under_recall_stops_at_the_recall_floor():
    # Parking (HALT) says that reaching the parking floor is no reason to stop, and Cars that a car under recall stops
    # and opens at the recall floor. A parks at 1 and departs at 2 (travel 1); FIRE at 3 puts it under recall while it
    # moves toward the lobby, the recall floor; B, idle there, opens and is parked in the departure step of 3. A reaches
    # 0 at 6: it stops parking, reaching its parking floor is no reason to stop, and by the rules of Cars a car under
    # recall stops and opens at the recall floor (Fire). CLEAR at 10 gives both parked cars 1 open tick, and they close
    # in that doors step.
    spec = spec_of(floors=8, starts=(4, 0), features={**PARK_HALT, "fire": {"floor": "LOBBY", "riders": "WAIT"}})
    assert HALT_SENTENCE in describe_spec(spec)
    out = run(spec, """
        FIRE at=3
        CLEAR at=10
    """)
    assert out == ["1 PARK A 0", "2 DEPART A 4 DOWN", "3 FIRE", "3 OPEN B 0 NONE", "3 RECALL B 0",
                   "6 OPEN A 0 NONE", "6 RECALL A 0", "10 CLEAR", "10 CLOSE A 0", "10 CLOSE B 0", "END 11",
                   "CAR A 0 4 1 1", "CAR B 0 0 1 0", "FIRETIME 7"]


def test_parking_car_in_inspection_mode_stops_at_its_parking_floor():
    # The same sentence against the rule of Inspection (stops ALWAYS). A, in inspection mode from tick 0, parks at 1
    # and departs at 2 (travel 1 + 1). It stops at 1 by the rule of Inspection (direction DOWN, its parking floor is
    # below), and at 0, where it stops parking, it stops again by that rule, with the direction NONE as it has no
    # stop left. The failing INSPECT at 8 keeps the run going until then.
    spec = spec_of(floors=8, starts=(2, 0), features={**PARK_HALT, **INSPECT_ALWAYS})
    assert HALT_SENTENCE in describe_spec(spec)
    out = run(spec, """
        INSPECT at=0 car=A ticks=20
        INSPECT at=8 car=C ticks=1
    """)
    assert out == ["0 INSPECT A", "1 PARK A 0", "2 DEPART A 2 DOWN", "4 OPEN A 1 DOWN", "4 CLOSE A 1",
                   "4 DEPART A 1 DOWN", "6 OPEN A 0 NONE", "6 CLOSE A 0", "8 INSPECT_FAILED C", "END 9",
                   "CAR A 0 2 2 2 1", "CAR B 0 0 0 0 0"]


def test_car_sent_to_the_lobby_under_recall_turns_back_there():
    # The same sentence in Up-peak (HOLD). Capacity 2 and keep on: A takes ann and bob at the lobby at 1 and keeps the
    # call of cid, so the group stays in up-peak, and B, sent to the lobby at 0, departs at 1 (travel 2). FIRE at 2: the
    # recall floor is the top floor 5, and B moves away from it. B reaches the lobby at 3: it is no longer sent there,
    # reaching it is no reason to stop, and by the rules of Cars a car under recall that moves away from the recall
    # floor turns back and goes on (no HALT). A reaches 5 at 11 and B at 13 (3 + 5 × 2).
    spec = spec_of(floors=6, starts=(0, 1), capacity=2, travel=2, keep=True, features={
        "uppeak": {"on": 2, "mode": "HOLD", "hold": 1}, "fire": {"floor": "TOP", "riders": "WAIT"}})
    assert ("Reaching the lobby is no reason to stop: the car stops there, goes on or halts by the rules of Cars. As "
            "a car sent to the lobby has no riders and no calls, it halts there when it has no other stop and no "
            "rule of Cars makes it stop there.") in describe_spec(spec)
    out = run(spec, """
        CALL at=0 name=ann from=0 to=5
        CALL at=0 name=bob from=0 to=5
        CALL at=0 name=cid from=0 to=5
        FIRE at=2
        CLEAR at=20
    """)
    assert out[:19] == ["0 CALL ann 0 UP", "0 CALL bob 0 UP", "0 CALL cid 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
                        "0 PEAK UP", "0 LOBBY B", "1 BOARD ann A", "1 BOARD bob A", "1 CLOSE A 0",
                        "1 DEPART A 0 UP", "1 DEPART B 1 DOWN", "2 FIRE", "11 OPEN A 5 NONE", "11 ALIGHT ann A",
                        "11 ALIGHT bob A", "11 RECALL A 5", "13 OPEN B 5 NONE", "13 RECALL B 5"]


def test_homing_car_in_inspection_mode_stops_at_its_home_floor():
    # Homing, Spread and Down-peak (HALT) say that a car with no other stop halts at the floor it is sent to when no
    # rule of Cars makes it stop there; the rule of Inspection is such a rule, though not one of the numbered reasons to
    # stop. B takes the call of 3 (A, in inspection mode, can take none) and carries ann to 4. At the tally step of 3, B
    # no longer covers 3, and A, idle for 4 ticks, goes home to 3, the only busy floor. It departs at 4 (travel 2),
    # stops at 1 and 2 by the rule of Inspection, and at 3 it stops homing and stops again by that rule: a rule of Cars
    # makes it stop there.
    spec = spec_of(floors=8, starts=(0, 6), features={"homing": {"after": 2, "ties": "LOW", "full": "STAY"},
                                                      **INSPECT_ALWAYS})
    assert ("Reaching that floor is no reason to stop: the car stops there, goes on or halts by the rules of Cars, so "
            "that a car with no other stop halts there when no rule of Cars makes it stop there.") in describe_spec(
        spec)
    out = run(spec, """
        CALL at=0 name=ann from=3 to=4
        INSPECT at=0 car=A ticks=40
    """)
    assert out == ["0 CALL ann 3 UP", "0 INSPECT A", "0 ASSIGN 3 UP B", "0 DEPART B 6 DOWN", "3 OPEN B 3 UP",
                   "3 BOARD ann B", "3 CLOSE B 3", "3 DEPART B 3 UP", "3 HOME A 3", "4 OPEN B 4 NONE",
                   "4 ALIGHT ann B", "4 CLOSE B 4", "4 DEPART A 0 UP", "6 OPEN A 1 UP", "6 CLOSE A 1",
                   "6 DEPART A 1 UP", "8 OPEN A 2 UP", "8 CLOSE A 2", "8 DEPART A 2 UP", "10 OPEN A 3 NONE",
                   "10 CLOSE A 3", "END 11", "PASSENGER ann DONE 4 3 1", "CAR A 3 3 3 3 1", "CAR B 4 4 2 0 0"]


def test_express_car_under_recall_goes_on_past_its_unserved_parking_floor():
    # Parking says that the express car "halts there without opening its door" at a parking floor that it does not serve
    # when it has no other stop; under recall it has the recall floor as another stop. B, the express car, serves 0, 1,
    # 3, 5 and 7; its parking floor is 4. It parks at 1 and departs at 2; FIRE at 3 puts it under recall on its way down
    # to the lobby, the recall floor. At 4 (tick 5) it stops parking and does not stop there by the rule of Express, and
    # as it has another stop it goes on, to the lobby at 9. A, idle at the lobby, opens and is parked at 3.
    spec = spec_of(floors=8, starts=(0, 7), features={
        "parking": {"after": 2, "floors": "SPREAD", "arrive": "OPEN"},
        "express": {"car": "LAST", "serves": "ODD", "low": 2}, "fire": {"floor": "LOBBY", "riders": "WAIT"}})
    assert ("when it reaches floor 4 while parking, it stops parking and does not stop there, by the rule of Express, "
            "so that it halts there without opening its door when it has no other stop.") in describe_spec(spec)
    out = run(spec, """
        FIRE at=3
        CLEAR at=12
    """)
    assert out == ["1 PARK B 4", "2 DEPART B 7 DOWN", "3 FIRE", "3 OPEN A 0 NONE", "3 RECALL A 0",
                   "9 OPEN B 0 NONE", "9 RECALL B 0", "12 CLEAR", "12 CLOSE A 0", "12 CLOSE B 0", "END 13",
                   "CAR A 0 0 1 0", "CAR B 0 7 1 1", "FIRETIME 9"]


# ---------------------------------------------------------------------------------------------------------------
# Sections that point to the rules of Cars that come before their own: Closed floors against Parking and Down-peak,
# Earthquake against Independent service, the exceptions of Cars against VIP
# ---------------------------------------------------------------------------------------------------------------

def test_parking_car_does_not_stop_at_its_closed_parking_floor():
    # Parking (OPEN) says that a parking car stops and opens its door at its parking floor, and Cars that a moving car
    # never stops at a closed floor, naming the rule of Parking; Parking says so too. B's parking floor is 4 (SPREAD:
    # 1 × 8 / 2). B parks at 1, departs at 2, and 4 closes at 3. At 5 B reaches 4: it stops parking, does not stop
    # there, and with no stop left it halts (Cars). It is at its parking floor, so it does not park again.
    spec = spec_of(floors=8, starts=(0, 7), features={"parking": {"after": 2, "floors": "SPREAD", "arrive": "OPEN"},
                                                      "floorclose": {"waiting": "KEEP", "riders": "NEAREST"}})
    assert ("When its parking floor is closed (see Closed floors), the car does not stop there by this rule: it "
            "takes the rules of Cars on a closed floor there.") in describe_spec(spec)
    assert "When its parking floor is closed" not in describe_spec(spec_of(features={
        "parking": {"after": 2, "floors": "LOBBY", "arrive": "OPEN"}, "floorclose": {"waiting": "KEEP",
                                                                                    "riders": "NEAREST"}}))
    out = run(spec, """
        CLOSEFLOOR at=3 floor=4
        OPENFLOOR at=8 floor=4
    """)
    assert out == ["1 PARK B 4", "2 DEPART B 7 DOWN", "3 CLOSEFLOOR 4", "5 HALT B 4", "8 OPENFLOOR 4", "END 9",
                   "CAR A 0 0 0 0", "CAR B 4 3 0 1", "CLOSED 1 0 0"]


def test_down_peak_section_names_closed_floors():
    spec = spec_of(features={"downpeak": {"on": 2, "floor": "TOP", "arrive": "OPEN"},
                             "floorclose": {"waiting": "KEEP", "riders": "NEAREST"}})
    assert ("When that floor is closed (see Closed floors), the car does not stop there by this rule: it takes the "
            "rules of Cars on a closed floor there.") in describe_spec(spec)


def test_independent_car_stops_at_the_next_floor_in_a_quake():
    # Independent service says that an independent car "stops only at the destinations of its riders", and Cars that a
    # quake makes every moving car that is not under recall stop at the next floor, an independent car too. ann boards A
    # at 1, after INDEP; A departs at 1 and reaches 1 at 2, before the QUAKE command of that tick, so it goes on; at 3
    # it reaches 2, which is not ann's destination, and stops there for the quake: ann alights and waits again (riders
    # WAIT), and A takes the direction NONE.
    spec = spec_of(floors=8, starts=(0, 7), features={"independent": {"board": "ALL"},
                                                      "earthquake": {"riders": "WAIT", "calls": "KEEP"}})
    assert ("An independent car takes no hall call and stops only at the destinations of its riders (see Cars), but "
            "while a quake lasts, it stops at the next floor that it reaches, as every moving car does (see "
            "Earthquake).") in describe_spec(spec)
    out = run(spec, """
        CALL at=0 name=ann from=0 to=5
        INDEP at=1 car=A
        QUAKE at=2 ticks=3
        INDEP at=8 car=A
    """)
    assert out[:12] == ["0 CALL ann 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 INDEP A ON", "1 ASSIGN 0 UP B",
                        "1 BOARD ann A", "1 CLOSE A 0", "1 DEPART A 0 UP", "2 QUAKE 5", "3 OPEN A 2 NONE",
                        "3 ALIGHT ann A", "3 CALL ann 2 UP"]


def test_vip_section_points_to_the_exceptions_of_cars():
    vip = {"vip": {"mode": "EXPRESS"}}
    fire = {"fire": {"floor": "LOBBY", "riders": "WAIT"}}
    assert ("A car with a VIP rider stops only for the destinations of its riders, but for the exceptions that Cars "
            "names (see Cars).") in describe_spec(spec_of(features={**vip, **fire}))
    assert ("A car with a VIP rider stops only for the destinations of its riders, but for the exceptions that Cars "
            "names (see Cars).") in describe_spec(spec_of(features={**vip, "service": {"mode": "NOW"}}))
    assert ("A car with a VIP rider stops only for the destinations of its riders (see Cars)."
            in describe_spec(spec_of(features={**vip, "service": {"mode": "EMPTY"}})))


def test_due_parking_car_under_recall_goes_on_past_its_parking_floor():
    # The sentence of Parking "A car that is due for maintenance stops and opens its door at its parking floor by this
    # rule too" does not hold for a due car under recall. B parks at 1 for floor 4 and departs at 2; at 3 it becomes due
    # (pick MOST: it has reached 1 floor, A none), then FIRE puts it under recall on its way down to the lobby, the
    # recall floor. At 4 (tick 5) it stops parking and, like any other car under recall, does not stop there by the rule
    # of Parking: it goes on to the lobby (9). After CLEAR at 12 it closes and goes into maintenance in the departure
    # step, as it is due, has no riders and is no longer under recall.
    spec = spec_of(floors=8, starts=(0, 7), features={
        "parking": {"after": 2, "floors": "SPREAD", "arrive": "OPEN"}, "fire": {"floor": "LOBBY", "riders": "WAIT"},
        "maintenance": {"first": 3, "period": 30, "ticks": 3, "where": "HERE", "pick": "MOST"}})
    assert ("Like any other car, a due car does not stop at its parking floor by this rule when it is under "
            "recall.") in describe_spec(spec)
    out = run(spec, """
        FIRE at=3
        CLEAR at=12
    """)
    assert out == ["1 PARK B 4", "2 DEPART B 7 DOWN", "3 DUE B", "3 FIRE", "3 OPEN A 0 NONE", "3 RECALL A 0",
                   "9 OPEN B 0 NONE", "9 RECALL B 0", "12 CLEAR", "12 CLOSE A 0", "12 CLOSE B 0", "12 MAINT B 0",
                   "15 MAINT_END B", "END 16", "CAR A 0 0 1 0 0", "CAR B 0 7 1 3 1", "FIRETIME 9"]
