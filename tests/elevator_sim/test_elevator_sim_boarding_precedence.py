"""Which rule comes first when the rules of several sections on boarding, alighting and arrivals of passengers meet: a
pending cancel at a closed floor, the riders of a car that goes out of service during a quake, the passengers who may
board a car after CLEAR, after a transfer or at a floor that it is sent to, and a walk that ends at the sky lobby. Every
expected line is derived from the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

CANCEL_NEXT = {"cancel": {"riders": "NEXT"}}


def test_rider_whose_cancel_is_pending_is_cancelled_at_a_closed_floor():
    # Closed floors says that a rider who alights at a closed floor before its destination "begins to wait there, and so
    # leaves at once" (SHUT_OUT), and Cancel that a rider whose cancel is pending is cancelled right after its ALIGHT
    # event, at whatever floor. Cancel comes first, as both sections say. A reaches 2 at tick 2 and opens (ann's call);
    # ann boards in the doors step, and with 2 open ticks the car is still OPEN at tick 3, when CLOSEFLOOR closes floor
    # 2 and CANCEL makes ann alight at once (Cancel: its car is OPEN): ALIGHT, then CANCELLED, and no CALL or SHUT_OUT
    # for her. The car closes in the doors step of tick 3.
    spec = spec_of(floors=8, starts=(0, 7), dwell=2,
                   features={**CANCEL_NEXT, "floorclose": {"waiting": "KEEP", "riders": "NEAREST"}})
    text = describe_spec(spec)
    assert ("a rider who alights there before its destination begins to wait there, and so leaves at once, but a "
            "rider whose cancel is pending (see Cancel) and who alights there before its destination is cancelled "
            "right after its `ALIGHT` event instead, and does not begin to wait there.") in text
    assert "alights the next time its car opens, at whatever floor, also a closed floor (see Closed floors)" in text
    out = run(spec, """
        CALL at=0 name=ann from=2 to=6
        CLOSEFLOOR at=3 floor=2
        CANCEL at=3 name=ann
    """)
    assert out[:9] == ["0 CALL ann 2 UP", "0 ASSIGN 2 UP A", "0 DEPART A 0 UP", "2 OPEN A 2 UP", "2 BOARD ann A",
                       "3 CLOSEFLOOR 2", "3 ALIGHT ann A", "3 CANCELLED ann", "3 CLOSE A 2"]


def test_riders_of_a_car_going_out_of_service_do_not_escape_during_a_quake():
    # Earthquake (riders LEAVE) says that when a car opens during a quake, the riders who alight by the rules of Cars
    # alight and every other rider leaves with ESCAPE, and Service (mode NOW) that every rider of a car that is going
    # out of service alights where it stops and begins to wait there. Service comes first, as both sections say. ann (to
    # 6) and bob (to 3) board A at tick 1; A departs, reaches 1 at tick 2 and goes on; SERVICE and QUAKE at tick 2. At
    # tick 3 A reaches 2 and stops (quake and service), opens with NONE, and both riders alight and wait at 2 in
    # boarding order; no one boards, the car closes at tick 3 and goes out of service.
    spec = spec_of(floors=8, starts=(0, 7), features={"service": {"mode": "NOW"},
                                                       "earthquake": {"riders": "LEAVE", "calls": "KEEP"}})
    text = describe_spec(spec)
    assert ("A car that is going out of service follows these rules too, but when it opens its door during a quake, "
            "all its riders alight by the rules of Service, which come before the rules above on the riders of a car "
            "that opens during a quake: none of them leaves the car with an `ESCAPE` event, and each of them arrives "
            "there or begins to wait there as Service says.") in text
    assert ("This holds also when the car opens its door during a quake (see Earthquake): none of its riders leaves "
            "the building then.") in text
    out = run(spec, """
        CALL at=0 name=ann from=0 to=6
        CALL at=0 name=bob from=0 to=3
        SERVICE at=2 car=A ticks=5
        QUAKE at=2 ticks=4
    """)
    assert out[:17] == ["0 CALL ann 0 UP", "0 CALL bob 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 BOARD ann A",
                        "1 BOARD bob A", "1 CLOSE A 0", "1 DEPART A 0 UP", "2 SERVICE A", "2 QUAKE 6",
                        "3 OPEN A 2 NONE", "3 ALIGHT ann A", "3 CALL ann 2 UP", "3 ALIGHT bob A", "3 CALL bob 2 UP",
                        "3 CLOSE A 2", "3 OUT A 2"]


def test_car_that_clear_ends_the_recall_of_takes_no_passenger_while_a_quake_lasts():
    # Fire says that at CLEAR a parked car "is an ordinary open car again, and passengers may board it from the next
    # doors step on", and Earthquake that no passenger may board a car while a quake lasts, and that the rules of the
    # quake act on a car under recall from the end of fire service on. Earthquake comes first, as Fire says. A, idle at
    # the recall floor 0, opens there at tick 0 and parks; B arrives at tick 5 and parks. ann waits at 0 from tick 2.
    # The QUAKE at tick 6 lasts until tick 10. CLEAR at tick 7 gives both cars 2 open ticks, but ann does not board: the
    # cars close at tick 8 and stay idle (no assignment during the quake). At tick 10 the quake ends, A gets the call
    # (nearest, car order) and opens for it in the departure step, and ann boards at tick 11.
    spec = spec_of(floors=6, starts=(0, 5), dwell=2, features={"fire": {"floor": "LOBBY", "riders": "WAIT"},
                                                                "earthquake": {"riders": "WAIT", "calls": "KEEP"}})
    text = describe_spec(spec)
    assert ("passengers may board it from the next doors step on as any open car, by the rules of Cars and of the "
            "other sections on who may board a car, so that no passenger boards it while a quake lasts, as the rules "
            "of the quake act on it from then on (see Earthquake).") in text
    out = run(spec, """
        FIRE at=0
        CALL at=2 name=ann from=0 to=3
        QUAKE at=6 ticks=4
        CLEAR at=7
    """)
    assert out[:15] == ["0 FIRE", "0 OPEN A 0 NONE", "0 RECALL A 0", "0 DEPART B 5 DOWN", "2 CALL ann 0 UP",
                        "5 OPEN B 0 NONE", "5 RECALL B 0", "6 QUAKE 10", "7 CLEAR", "8 CLOSE A 0", "8 CLOSE B 0",
                        "10 QUAKE_END", "10 ASSIGN 0 UP A", "10 OPEN A 0 UP", "11 BOARD ann A"]


def test_express_car_that_clear_ends_the_recall_of_takes_no_passenger_at_a_floor_that_it_does_not_serve():
    # The same sentence of Fire against Express: the express car A serves 0, 1, 3 and 5, and the recall floor is 6.
    # Both cars depart at FIRE (tick 1) and park at 6 at tick 7; ann waits at 6 from tick 2 (no assignment during fire
    # service). CLEAR at tick 9: the call of 6 DOWN goes to B (the express car takes no call of a floor it does not
    # serve), and in the doors step ann may not board A at 6 (Express), so A keeps the direction NONE and closes; ann
    # boards B, which closes and departs.
    spec = spec_of(floors=7, starts=(0, 0), features={"express": {"car": "A", "serves": "ODD", "low": 2},
                                                       "fire": {"floor": "TOP", "riders": "WAIT"}})
    text = describe_spec(spec)
    assert ("passengers may board it from the next doors step on as any open car, by the rules of Cars and of the "
            "other sections on who may board a car.") in text
    out = run(spec, """
        FIRE at=1
        CALL at=2 name=ann from=6 to=5
        CLEAR at=9
    """)
    assert out[8:14] == ["9 CLEAR", "9 ASSIGN 6 DOWN B", "9 CLOSE A 6", "9 BOARD ann B", "9 CLOSE B 6",
                         "9 DEPART B 6 DOWN"]


def test_passenger_who_transfers_misses_the_car_it_left_by_the_rule_of_walk_in():
    # Transfers (board ANY) says that a passenger who transfers "may board any car at the sky lobby, the car it has just
    # left included", and Walk-in (FIRST) that a passenger who began to wait at tick t may not board any car at tick t.
    # Walk-in comes first, as do Express, Closed floors, Fire, Earthquake, Maintenance and Service, since Transfers says
    # that its rule is subject to the other rules on who may board a car. The sky lobby is 4. ann (2 to 6) goes to
    # transfer; A, with 2 open ticks, opens at 2 at tick 2, ann boards, A closes at tick 3, departs and opens at 4 at
    # tick 5 with NONE; ann alights, transfers and waits for 6, and her call goes to A, but in the doors step of tick 5
    # she may not board, so A keeps NONE; at tick 6 she boards, A takes UP, closes and departs.
    spec = spec_of(floors=8, starts=(0, 0), dwell=2, features={"transfers": {"trips": "ALL", "board": "ANY"},
                                                                "walkin": {"mode": "FIRST", "press": "OFF"}})
    text = describe_spec(spec)
    assert ("A passenger who transfers may board any car at the sky lobby, the car it has just left included, as far "
            "as the rules of Cars and of the other sections on who may board a car allow, as for any waiting "
            "passenger.") in text
    out = run(spec, "CALL at=0 name=ann from=2 to=6")
    assert out[:15] == ["0 CALL ann 2 UP", "0 ASSIGN 2 UP A", "0 DEPART A 0 UP", "2 OPEN A 2 UP", "2 BOARD ann A",
                        "3 CLOSE A 2", "3 DEPART A 2 UP", "5 OPEN A 4 NONE", "5 ALIGHT ann A", "5 TRANSFER ann",
                        "5 CALL ann 4 UP", "5 ASSIGN 4 UP A", "6 BOARD ann A", "6 CLOSE A 4", "6 DEPART A 4 UP"]


def test_passenger_bound_for_a_closed_floor_does_not_board_a_car_that_parks_at_its_floor():
    # Parking, Up-peak and Down-peak (arrive OPEN) say that when a car sent to a floor opens there, "the passengers who
    # wait at that floor may board it by the rules of Cars", and Closed floors that a passenger whose destination is
    # closed may not board a car, so Closed floors comes first. ann waits at the lobby for the closed floor 4 and puts
    # on no call. A parks (parking floor 0), departs at tick 2 and opens at 0 at tick 4 with NONE; ann may not board, so
    # A takes no direction and closes in the same doors step. At OPENFLOOR (tick 9) ann counts again, her call goes to A
    # (both cars at 0, car order), A opens for it in the departure step and ann boards at tick 10.
    spec = spec_of(floors=6, starts=(2, 0), features={"parking": {"after": 2, "floors": "LOBBY", "arrive": "OPEN"},
                                                       "floorclose": {"waiting": "KEEP", "riders": "NEAREST"}})
    text = describe_spec(spec)
    assert "and the passengers who wait at that floor may board it by the rules of Cars." in text
    out = run(spec, """
        CLOSEFLOOR at=0 floor=4
        CALL at=0 name=ann from=0 to=4
        OPENFLOOR at=9 floor=4
    """)
    assert out[4:10] == ["4 OPEN A 0 NONE", "4 CLOSE A 0", "9 OPENFLOOR 4", "9 ASSIGN 0 UP A", "9 OPEN A 0 UP",
                         "10 BOARD ann A"]


def test_walk_in_lets_no_passenger_board_a_car_that_another_rule_bars():
    # Walk-in (OPENED) says only that its own rule does not keep a passenger who began to wait at tick t from boarding a
    # car whose OPEN event was written at tick t, and Transfers (board OTHER) that a passenger who transfers may not
    # board the car it left until that car closes. Transfers comes first, as does every other rule on who may board. ann
    # transfers at the sky lobby 4 at tick 5 from A, which opened there at tick 5 (2 open ticks): she does not board A
    # at tick 5 or 6, A closes at tick 6 and her call loses A; at tick 7 the call goes to A again (nearest), A opens for
    # it and ann boards at tick 8.
    spec = spec_of(floors=8, starts=(0, 0), dwell=2, features={"transfers": {"trips": "ALL", "board": "OTHER"},
                                                                "walkin": {"mode": "OPENED", "press": "OFF"}})
    text = describe_spec(spec)
    assert ("is not such a car, and this rule does not keep the passenger from boarding it in the doors step of tick "
            "t.") in text
    out = run(spec, "CALL at=0 name=ann from=2 to=6")
    assert out[7:16] == ["5 OPEN A 4 NONE", "5 ALIGHT ann A", "5 TRANSFER ann", "5 CALL ann 4 UP", "5 ASSIGN 4 UP A",
                         "6 CLOSE A 4", "7 ASSIGN 4 UP A", "7 OPEN A 4 UP", "8 BOARD ann A"]


def test_passenger_who_walks_to_the_sky_lobby_transfers_there():
    # Stairs says that a passenger whose walk ends "enters the state DONE", and points to Couriers, Transfers and
    # Errands, whose sections say what such a passenger does when its walk ends at its destination. The sky lobby is 4:
    # ann (3 to 6) goes to transfer, with a trip of 1 floor. Her wait at 3 reaches 3 in the tally step of tick 2 and she
    # walks (UP: 3 ticks), A halts at 2 as her call went off, and at tick 5 she arrives at 4, transfers there and waits
    # for 6.
    spec = spec_of(floors=8, starts=(0, 0), travel=2, features={
        "stairs": {"reach": 1, "after": 3, "per": 2, "trips": "ALL"}, "transfers": {"trips": "ALL", "board": "ANY"}})
    text = describe_spec(spec)
    assert ("and the passenger enters the state `DONE`, unless the rules of other sections on a passenger who arrives "
            "at its destination say otherwise: a passenger who is going to transfer transfers there (see "
            "Transfers).") in text
    out = run(spec, "CALL at=0 name=ann from=3 to=6")
    assert out[:8] == ["0 CALL ann 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 0 UP", "2 WALK ann 3", "4 HALT A 2",
                       "5 ARRIVE ann 4", "5 TRANSFER ann", "5 CALL ann 4 UP"]


def test_cars_points_to_the_rules_by_which_every_rider_alights():
    # Cars says that the riders "whose destination is the floor" alight when a car opens, and points to Cancel and
    # Earthquake for the riders who alight elsewhere, and to Service (NOW) and Fire, whose sections make every rider
    # alight.
    spec = spec_of(features={"service": {"mode": "NOW"}, "fire": {"floor": "TOP", "riders": "WAIT"}})
    text = describe_spec(spec)
    assert ("When a car that is going out of service opens its door, or is open at its SERVICE command, all its riders "
            "alight, also those whose destination is another floor (see Service).") in text
    assert ("When a car under recall opens its door at the recall floor, all its riders alight, also those whose "
            "destination is another floor (see Fire).") in text
    leave = describe_spec(spec_of(features={"service": {"mode": "EMPTY"}, "fire": {"floor": "TOP", "riders": "LEAVE"}}))
    assert ("When a car under recall opens its door at the recall floor, its riders who do not alight leave the car "
            "and the building (see Fire).") in leave
    assert "When a car that is going out of service opens its door" not in leave
