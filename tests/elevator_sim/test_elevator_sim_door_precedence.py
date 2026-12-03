"""Which rule comes first when the rules of several sections on the doors of a car meet: opening, open ticks, keeping
the door open and closing. Every expected line is derived from the texts of the sections named in the comments, not
copied from the engine."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

DOORTIME_ON = {"doortime": {"opening": 1, "closing": 2, "reopen": "ON"}}
DOORTIME_OFF = {"doortime": {"opening": 1, "closing": 2, "reopen": "OFF"}}
HOLDDOOR = {"holddoor": {"moving": "FAIL"}}


def test_car_that_reopens_at_the_lobby_in_up_peak_gets_no_up_peak_ticks():
    # Up-peak (mode HOLD) says that a car that opens its door at the lobby "for whatever reason" gets 2 more open
    # ticks than the rules of the other sections give it, and Doortime that a car that reopens becomes OPEN again
    # "with 1 open tick". Up-peak, Cars and Doortime say that a car that reopens does not get these ticks.
    # Tick 0: five passengers wait at the lobby; 0 UP goes to A (nearest), which begins to open; in the tally step,
    # 5 >= 2 wait at the lobby: PEAK UP, and B (idle, no stops) is sent to the lobby.
    # Tick 1: A's door is open in up-peak: 1 + 2 = 3 open ticks. Boardtime lets 1 passenger board per doors step,
    # and its open ticks go down also when the rate cuts the boarding (mode DOWN): 3 -> 2 (tick 2), 1 (tick 3),
    # 0 (tick 4): A begins to close at tick 4 with dan and eve still waiting, so the group stays in up-peak.
    # Tick 5: fay begins to wait at the lobby, in A's direction, A has 3 < 4 riders: A reopens with 1 open tick and
    # no up-peak ticks; dan boards and its open tick goes down to 0: A begins to close in the same doors step (with
    # the up-peak ticks, it would have stayed open and taken eve at tick 6).
    spec = spec_of(floors=6, starts=(0, 5), capacity=4, dwell=1,
                   features={**DOORTIME_ON, "boardtime": {"rate": 1, "mode": "DOWN"},
                             "uppeak": {"on": 2, "mode": "HOLD", "hold": 2}})
    text = describe_spec(spec)
    assert ("A car that reopens (see Doortime) does not open its door in this way and does not get these ticks."
            in text)
    assert ("While the group is in up-peak, a car that opens at the lobby gets 2 more open ticks (see Up-peak); a car "
            "that reopens (see Doortime) does not.") in text
    assert "It gets no more open ticks than these by the rules of Up-peak." in text
    out = run(spec, """
        CALL at=0 name=amy from=0 to=3
        CALL at=0 name=bob from=0 to=4
        CALL at=0 name=cal from=0 to=5
        CALL at=0 name=dan from=0 to=2
        CALL at=0 name=eve from=0 to=2
        CALL at=5 name=fay from=0 to=2
    """)
    assert out[:22] == ["0 CALL amy 0 UP", "0 CALL bob 0 UP", "0 CALL cal 0 UP", "0 CALL dan 0 UP", "0 CALL eve 0 UP",
                        "0 ASSIGN 0 UP A", "0 OPENING A 0", "0 PEAK UP", "0 LOBBY B", "1 OPEN A 0 UP",
                        "1 DEPART B 5 DOWN", "2 BOARD amy A", "3 BOARD bob A", "4 BOARD cal A", "4 CLOSING A 0",
                        "5 CALL fay 0 UP", "5 REOPEN A", "5 BOARD dan A", "5 CLOSING A 0", "6 HALT B 0",
                        "7 CLOSE A 0", "7 DEPART A 0 UP"]


def test_parked_car_gets_up_peak_ticks_at_clear():
    # Up-peak says, as Crowding does, that a parked car that gets open ticks at CLEAR gets them as a car that
    # opens, with the up-peak ticks when the group is in up-peak. Both cars park at the lobby (A at tick 0, B at 5);
    # amy and bob wait at the lobby from tick 1: PEAK UP. CLEAR at tick 8: both cars get 1 + 2 = 3 open ticks; amy
    # and bob board A in the doors step of tick 8 (3 -> 2), then 1 (tick 9) and 0 (tick 10): both close at tick 10.
    spec = spec_of(floors=6, starts=(0, 5), dwell=1, features={"fire": {"floor": "LOBBY", "riders": "WAIT"},
                                                               "uppeak": {"on": 2, "mode": "HOLD", "hold": 2}})
    assert ("A parked car that gets open ticks at a CLEAR command (see Fire) gets them as a car that opens, so it gets "
            "these ticks too when the group is in up-peak at that moment.") in describe_spec(spec)
    out = run(spec, """
        FIRE at=0
        CALL at=1 name=amy from=0 to=3
        CALL at=1 name=bob from=0 to=4
        CLEAR at=8
    """)
    assert out[:16] == ["0 FIRE", "0 OPEN A 0 NONE", "0 RECALL A 0", "0 DEPART B 5 DOWN", "1 CALL amy 0 UP",
                        "1 CALL bob 0 UP", "1 PEAK UP", "5 OPEN B 0 NONE", "5 RECALL B 0", "8 CLEAR",
                        "8 ASSIGN 0 UP A", "8 BOARD amy A", "8 BOARD bob A", "8 PEAK OFF", "10 CLOSE A 0",
                        "10 CLOSE B 0"]


def test_car_that_reopens_with_a_wheelchair_rider_gets_no_wheelchair_ticks():
    # Cars says that "when a car opens" with a wheelchair rider it gets 1 more open tick, and Doortime that a car that
    # reopens gets 1 open tick. Cars and Doortime say that a car that reopens gets no such tick.
    # Tick 1: A opens at the lobby with no rider yet: 1 open tick. Tick 2: wes boards (its open ticks grow by 1 after
    # its BOARD event, to 2), then go down to 1. Tick 3: 1 -> 0, A begins to close (closing 1 tick).
    # Tick 4: ann begins to wait at the lobby before the doors step in which A would close: A reopens with 1 open
    # tick (no wheelchair tick), ann boards (0 UP went off at wes's boarding and was assigned again at tick 4), and its
    # open tick goes down to 0: A begins to close at tick 4 (with the wheelchair tick, it would have closed at 5).
    spec = spec_of(floors=6, starts=(0, 5), capacity=4, dwell=1,
                   features={"wheelchair": {"mode": "SHARE", "extra": 1},
                             "doortime": {"opening": 1, "closing": 1, "reopen": "ON"}})
    text = describe_spec(spec)
    assert ("it gets 1 more open tick; a car that reopens (see Doortime) does not open in this way and gets no such "
            "ticks.") in text
    assert "It gets no more open ticks than these by the rules of Wheelchair." in text
    out = run(spec, """
        CALL at=0 name=wes from=0 to=3 chair=1
        CALL at=4 name=ann from=0 to=2
    """)
    assert out[:13] == ["0 CALL wes 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0", "1 OPEN A 0 UP", "2 BOARD wes A",
                        "3 CLOSING A 0", "4 CALL ann 0 UP", "4 REOPEN A", "4 ASSIGN 0 UP A", "4 BOARD ann A",
                        "4 CLOSING A 0", "5 CLOSE A 0", "5 DEPART A 0 UP"]


def test_car_that_a_hold_reopens_during_a_quake_keeps_its_riders():
    # Earthquake says that "when a car opens its door during a quake, its riders leave it" and that it takes the
    # direction NONE, and Doortime that a car that reopens keeps its direction and that no rider alights, while the
    # REOPEN event says that the car "opened it again". Earthquake and Doortime say that a car that a HOLD
    # reopens during a quake keeps its direction and its riders.
    # Tick 2: amy boards A and A begins to close (2 closing ticks). Tick 3: QUAKE until 9; A is CLOSING, not OPEN, so
    # amy stays. HOLD: A reopens with 1 open tick, then 1 + 2 = 3; amy stays and nobody may board: 3 -> 2, 1, 0 at
    # tick 5: A begins to close and closes at tick 7. In the departure step of tick 7, A (idle, with a rider, in a
    # quake) opens its door: its door is open at tick 8, with the direction NONE, and amy escapes (riders LEAVE).
    spec = spec_of(floors=6, starts=(0, 5), dwell=1, features={"earthquake": {"riders": "LEAVE", "calls": "KEEP"},
                                                               **DOORTIME_OFF, **HOLDDOOR})
    text = describe_spec(spec)
    assert ("A `CLOSING` car that a HOLD command makes reopen during a quake (see Holddoor) writes no `OPEN` event "
            "(see Doortime), so it does not open its door for the rules above: it keeps its direction and its riders, "
            "and as no passenger may board it, it closes its door by the rules of Cars; the rules of the quake then "
            "act on it as on any other `IDLE` car.") in text
    assert "It keeps its direction and its riders also while a quake lasts (see Earthquake)." in text
    out = run(spec, """
        CALL at=0 name=amy from=0 to=3
        QUAKE at=3 ticks=6
        HOLD at=3 car=A ticks=2
    """)
    assert out[:16] == ["0 CALL amy 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0", "1 OPEN A 0 UP", "2 BOARD amy A",
                        "2 CLOSING A 0", "3 QUAKE 9", "3 HOLD A", "3 REOPEN A", "5 CLOSING A 0", "7 CLOSE A 0",
                        "7 OPENING A 0", "8 OPEN A 0 NONE", "8 ESCAPE amy A", "9 QUAKE_END", "9 CLOSING A 0"]


def test_car_under_recall_that_a_hold_reopens_at_the_recall_floor_is_not_parked():
    # Fire says that "a car under recall that opens its door at the recall floor" takes the direction NONE, lets every
    # rider alight and is parked, and Fire and Doortime say that a CLOSING car under recall that a HOLD reopens keeps
    # its direction and its riders and is not parked.
    # Tick 2: amy boards A (2 open ticks -> 1). Tick 3: FIRE; A, open at the recall floor, begins to close; HOLD: A
    # reopens with 2 open ticks, then 2 + 1 = 3, no RECALL, amy stays; B departs toward the recall floor.
    # A is not parked: 3 -> 2, 1, 0 at tick 5, it begins to close and closes at tick 7; then, idle under recall at
    # the recall floor, it opens its door in the departure step: open at tick 8 with NONE, amy alights and waits
    # (riders WAIT), RECALL. B reaches the lobby at tick 8, opens, and its door is open in the doors step of tick 8.
    spec = spec_of(floors=6, starts=(0, 5), dwell=2, features={"fire": {"floor": "LOBBY", "riders": "WAIT"},
                                                               **DOORTIME_OFF, **HOLDDOOR})
    text = describe_spec(spec)
    assert ("A `CLOSING` car under recall that a HOLD command makes reopen (see Holddoor) writes no `OPEN` event (see "
            "Doortime), so it does not open its door for these rules, also at the recall floor: it keeps its "
            "direction and its riders, it writes no `RECALL` event and is not parked") in text
    assert ("It keeps its direction and its riders also when it is under recall (see Fire), and a car under recall "
            "that reopens is not parked.") in text
    out = run(spec, """
        CALL at=0 name=amy from=0 to=3
        FIRE at=3
        HOLD at=3 car=A ticks=1
        CLEAR at=14
    """)
    assert out[:20] == ["0 CALL amy 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0", "1 OPEN A 0 UP", "2 BOARD amy A",
                        "3 FIRE", "3 CLOSING A 0", "3 HOLD A", "3 REOPEN A", "3 DEPART B 5 DOWN", "5 CLOSING A 0",
                        "7 CLOSE A 0", "7 OPENING A 0", "8 OPENING B 0", "8 OPEN A 0 NONE", "8 ALIGHT amy A",
                        "8 CALL amy 0 UP", "8 RECALL A 0", "8 OPEN B 0 NONE", "8 RECALL B 0"]


def test_hold_for_a_car_that_halted_before_its_service_stop_opens_it_as_that_stop():
    # Service (mode NOW) says that a moving car stops at the next floor it reaches that is open, with the direction
    # NONE so that all its riders alight, and Holddoor that a HOLD for an IDLE car opens it with the direction that the
    # rules of Cars give. Service and Holddoor say that a car that halted before that stop and opens its door by a
    # HOLD opens as at that stop. Tick 1: amy boards A for 4; A departs (2 ticks per floor). Tick 2: floors 1 and 4
    # close, SERVICE takes A out of service (it is moving), and amy, bound for the closed floor 4, gets the lobby.
    # Tick 3: A reaches the closed floor 1, does not stop there and has no work beyond in UP: it halts. HOLD: A opens
    # at 1 as at its stop: direction NONE (the rules of Cars would give DOWN), amy alights, begins to wait at the
    # closed floor 1 and leaves (shut out); 1 + 1 = 2 open ticks: A closes at tick 4 and goes out of service.
    spec = spec_of(floors=6, starts=(0, 5), travel=2, dwell=1,
                   features={"service": {"mode": "NOW"}, "floorclose": {"waiting": "KEEP", "riders": "LOBBY"},
                             **HOLDDOOR})
    text = describe_spec(spec)
    assert ("When it halts at such a floor instead (see Cars), it still has that stop to make: when a rule of another "
            "section makes it open its door before, such as a HOLD command for an `IDLE` car (see Holddoor), it takes "
            "the direction `NONE` and all its riders alight, as at that stop.") in text
    assert ("A car that is going out of service and halted before the stop that Service gives it opens its door as at "
            "that stop, with the direction `NONE`, and all its riders alight (see Service).") in text
    out = run(spec, """
        CALL at=0 name=amy from=0 to=4
        CLOSEFLOOR at=2 floor=1
        CLOSEFLOOR at=2 floor=4
        SERVICE at=2 car=A ticks=3
        HOLD at=3 car=A ticks=1
    """)
    assert out[:19] == ["0 CALL amy 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 BOARD amy A", "1 CLOSE A 0",
                        "1 DEPART A 0 UP", "2 CLOSEFLOOR 1", "2 CLOSEFLOOR 4", "2 SERVICE A", "2 REROUTE amy 0",
                        "3 HALT A 1", "3 HOLD A", "3 OPEN A 1 NONE", "3 ALIGHT amy A", "3 CALL amy 1 DOWN",
                        "3 SHUT_OUT amy 1", "4 CLOSE A 1", "4 OUT A 1", "7 BACK A"]
