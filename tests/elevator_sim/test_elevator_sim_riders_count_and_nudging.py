"""Rules where features meet: whether Bypass, Reassign, Nudging, Speeds and Car statistics count the passengers who
ride in a car or its riders count, the nudging of parked and independent cars, the direction that an independent car
takes at its OPEN event with Doortime, the PASS event of a car under recall that turns back, WRONGWAY before SERVED, and
the stops of an inspection car with a VIP rider. Every expected line is derived from the texts of the sections named in
the comments."""

from elevator_sim_helpers import run, spec_of

GROUPS = {"groups": {"mode": "SKIP"}}


def calls_on_the_way(alone: bool) -> str:
    """Two or three passengers board car A at the lobby, bound for floor 6; at tick 2, while A moves up near floor 1,
    a passenger begins to wait at floor 3. With `alone` off, the first passenger is a group of 2, so A has 2
    passengers and the riders count 3; with `alone` on, A has 3 passengers who travel alone."""
    first = "CALL at=0 name=gab from=0 to=6" + ("" if alone else " group=2")
    third = "CALL at=0 name=dut from=0 to=6" if alone else ""
    return f"""
        {first}
        CALL at=0 name=bok from=0 to=6
        {third}
        CALL at=2 name=pim from=3 to=5
    """


def test_bypass_counts_the_passengers_who_ride_in_a_car():
    # Bypass: "A car is loaded when 3 passengers ride in it, each passenger counted once, whatever number of riders it
    # counts as". Tick 0: 0 UP goes to A, which opens; tick 1: the passengers board, A closes and departs UP; tick 2: A
    # reaches 1 and pim puts on 3 UP. With a group of 2 and one more passenger, A has 2 passengers: it is not loaded
    # and, nearest (2 floors against 4 for B at 7), it gets the call. With 3 passengers it is loaded, cannot take a hall
    # call, and B gets it.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3,
                   features={**GROUPS, "bypass": {"load": "FULL", "calls": "KEEP"}})
    out = run(spec, calls_on_the_way(alone=False))
    assert "1 BOARD gab A" in out and "1 BOARD bok A" in out
    assert "2 ASSIGN 3 UP A" in out
    out = run(spec, calls_on_the_way(alone=True))
    assert "2 ASSIGN 3 UP B" in out


def test_reassign_full_counts_the_passengers_who_ride_in_a_car():
    # Reassign (FULL): "When 3 passengers ride in the car of the call ... the better cars are the cars other than its
    # car in which fewer than 3 passengers ride". As above, 3 UP goes to A at tick 2 (no Bypass here). At the check of
    # tick 3, A has 2 passengers with the group (riders count 3): the call has no better car and stays with A. With 3
    # passengers, B (no passenger) is a better car: `3 REASSIGN 3 UP A B` and its ASSIGN.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={**GROUPS, "reassign": {"mode": "FULL", "gap": 2}})
    out = run(spec, calls_on_the_way(alone=False))
    assert "2 ASSIGN 3 UP A" in out
    assert not any(" REASSIGN " in line for line in out)
    out = run(spec, calls_on_the_way(alone=True))
    assert "2 ASSIGN 3 UP A" in out
    assert out.index("3 REASSIGN 3 UP A B") + 1 == out.index("3 ASSIGN 3 UP B")


def test_nudging_obstructed_by_the_riders_count():
    # Nudging: "A car is obstructed in a doors step when, after the boarding of that step, its riders count (see Cars)
    # is 3 and a passenger who waits ... is still waiting there". Tick 0: A opens at 0 UP with 1 open tick. Tick 1: gab
    # (group of 2) and bok board, riders count 3, and kel has no room: A is obstructed, its open ticks stay 1, its nudge
    # count grows to 1; the same at ticks 2 and 3 (counts 2 and 3). Tick 4: count 3 and open ticks above 0: `NUDGE A`,
    # `CLOSE A 0`, and A departs UP. Read as 3 passengers, A would close at tick 1.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={**GROUPS, "nudging": {"limit": 3, "count": "TOTAL"}})
    out = run(spec, """
        CALL at=0 name=gab from=0 to=5 group=2
        CALL at=0 name=bok from=0 to=5
        CALL at=0 name=kel from=0 to=5
    """)
    assert out[out.index("0 OPEN A 0 UP"):out.index("0 OPEN A 0 UP") + 7] == [
        "0 OPEN A 0 UP", "1 BOARD gab A", "1 BOARD bok A", "4 NUDGE A", "4 CLOSE A 0", "4 DEPART A 0 UP",
        "5 ASSIGN 0 UP A"]


def test_carstats_count_passengers_and_occupancy_the_riders_count():
    # Car statistics: the rider floors grow by "the number of passengers who ride in it as it reaches the floor ... each
    # passenger counted once", and most is "the largest number of passengers who rode in the car right after one of its
    # BOARD events". gab (group of 2) and bok ride A from 0 to 3: tick 0 OPEN, tick 1 BOARD, CLOSE, DEPART, A reaches 1,
    # 2 and 3 at ticks 2, 3 and 4 with 2 passengers each: carried 6, most 2. Tally states of A: OPEN at 0, MOVING at 1
    # to 3, IDLE at 4 (it opens at 3 in the motion step and closes in the doors step); END 5. people is 3 (Groups).
    # Occupancy ("In this section, the number of riders of a car is its riders count") counts the riders count: A has 0
    # at ticks 0 and 4 and 3 at ticks 1 to 3; the first busiest tick is 1, with 3.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        **GROUPS, "carstats": {"carried": "FLOORS", "moving": "ALL"},
        "occupancy": {"states": "ALL", "peak": "FIRST"}})
    out = run(spec, """
        CALL at=0 name=gab from=0 to=3 group=2
        CALL at=0 name=bok from=0 to=3
    """)
    assert "CAR A 3 3 2 3 1 0 6 2 3 1 1" in out
    assert "CAR B 7 0 0 0 0 0 0 0 0 0 5" in out
    assert "OCCUPANCY A 2 0 0 3" in out and "OCCUPANCY B 5 0 0 0" in out
    assert "BUSIEST 1 3" in out


def test_carried_leaves_out_a_rider_denied_while_the_car_moves():
    # Car statistics and Lockout: the rider floors grow by the riders of the car "as it reaches the floor". mab and sen
    # board A at tick 1, A departs UP and reaches floor 1 at tick 2 with both (2). In the commands step of tick 2, the
    # GOTO to the secured floor 7 refuses mab (Lockout): `DENIED mab`, it leaves the car, and the GOTO fails. A then
    # reaches 2, 3, 4 and 5 with sen only (1 each): carried 2 + 4 = 6. A opens at 5 at tick 6 and closes in the same
    # doors step; tally states of A: OPEN at 0, MOVING at 1 to 5, IDLE at 6; END 7.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        "redirect": {"same": "KEEP"}, "lockout": {"floors": "TOP", "check": "BOTH"},
        "carstats": {"carried": "FLOORS", "moving": "ALL"}})
    out = run(spec, """
        CALL at=0 name=mab from=0 to=5
        CALL at=0 name=sen from=0 to=5
        GOTO at=2 name=mab to=7
    """)
    assert out[out.index("2 DENIED mab"):out.index("2 DENIED mab") + 2] == ["2 DENIED mab", "2 GOTO_FAILED mab"]
    assert "6 OPEN A 5 NONE" in out and "END 7" in out
    assert "CAR A 5 5 2 1 0 6 2 5 1 1" in out


def test_speeds_loaded_counts_the_passengers_who_ride_in_a_car():
    # Speeds (LOADED, heavy 2) counts passengers, as Bypass does: "A car in which at least 2 passengers ride at the
    # moment when the ticks to travel to a floor are decided ... takes 1 more tick". A group of 2 is one passenger: A
    # departs at tick 1 and takes 1 tick per floor, so it opens at 3 at tick 4 (by the riders count 2, it would be tick
    # 7).
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        **GROUPS, "speeds": {"mode": "LOADED", "heavy": 2, "car": "A"}})
    out = run(spec, "CALL at=0 name=gab from=0 to=3 group=2")
    assert "1 DEPART A 0 UP" in out and "4 OPEN A 3 NONE" in out


def test_parked_car_nudges_and_parks_again():
    # Fire: "A parked car still nudges by the rules of Nudging ...: it then closes its door, so that it is no longer
    # parked, and ... it opens its door again by the rules of the departure step, takes the direction NONE and is parked
    # again, with a new RECALL event." FIRE at 0: A opens at the lobby in the departure step and is parked (1 open tick,
    # kept at 1); B departs from 2 and opens at the lobby at tick 2, in the motion step. Nudge counts grow in the doors
    # steps from tick 1 (A) and from tick 2 (B): A nudges at tick 4, B at tick 5, and each opens again in the departure
    # step of that tick. CLEAR at 8 gives both 1 open tick: A has count 3 and nudges, B (count 2) closes when its open
    # ticks reach 0. FIRETIME counts the tally steps of ticks 0 to 7.
    spec = spec_of(floors=8, starts=(0, 2), capacity=3, features={
        "fire": {"floor": "LOBBY", "riders": "LEAVE"}, "nudging": {"limit": 3, "count": "TOTAL"}})
    out = run(spec, """
        FIRE at=0
        CLEAR at=8
    """)
    assert out == [
        "0 FIRE", "0 OPEN A 0 NONE", "0 RECALL A 0", "0 DEPART B 2 DOWN",
        "2 OPEN B 0 NONE", "2 RECALL B 0",
        "4 NUDGE A", "4 CLOSE A 0", "4 OPEN A 0 NONE", "4 RECALL A 0",
        "5 NUDGE B", "5 CLOSE B 0", "5 OPEN B 0 NONE", "5 RECALL B 0",
        "8 CLEAR", "8 NUDGE A", "8 CLOSE A 0", "8 CLOSE B 0",
        "END 9", "CAR A 0 0 2 2", "CAR B 0 2 2 1", "FIRETIME 8"]


def test_independent_car_with_no_riders_nudges_and_opens_again():
    # Independent service: "Waiting with its door open does not keep an independent car with no riders from nudging: it
    # then closes its door, and ... it opens its door again in the departure step." A opens at tick 0 with NONE, its
    # open ticks stay 1, its nudge count reaches 3 at tick 3, it nudges at tick 4 and opens again. At tick 6 it is back
    # in group service: its open ticks reach 0 and it closes; END 7.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        "independent": {"board": "ALL"}, "nudging": {"limit": 3, "count": "TOTAL"}})
    out = run(spec, """
        INDEP at=0 car=A
        INDEP at=6 car=A
    """)
    assert out[:8] == ["0 INDEP A ON", "0 OPEN A 0 NONE", "4 NUDGE A", "4 CLOSE A 0", "4 OPEN A 0 NONE",
                       "6 INDEP A OFF", "6 CLOSE A 0", "END 7"]


def test_independent_direction_none_is_taken_at_the_open_event():
    # Independent service with Doortime: the rule on the direction NONE "holds for a car that is an independent car with
    # no riders at that event ... and not for a car that is no longer an independent car at that event". A enters
    # independent service at tick 0 and begins to open in the departure step. At tick 1 it goes back to group service,
    # and pip puts on 0 UP, which A, nearest, gets. Its opening ticks go down at ticks 1 and 2; at its OPEN event at
    # tick 2 it is no longer independent, so it takes the direction of its call, UP (Cars, rule 2). pip boards at tick
    # 3.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        "independent": {"board": "ALL"}, "doortime": {"opening": 2, "closing": 1, "reopen": "OFF"}})
    out = run(spec, """
        INDEP at=0 car=A
        INDEP at=1 car=A
        CALL at=1 name=pip from=0 to=5
    """)
    assert out[:7] == ["0 INDEP A ON", "0 OPENING A 0", "1 INDEP A OFF", "1 CALL pip 0 UP", "1 ASSIGN 0 UP A",
                       "2 OPEN A 0 UP", "3 BOARD pip A"]


def test_car_under_recall_writes_pass_where_it_turns_back():
    # Cars and Passing: a car under recall that moves away from the recall floor "turns back ... with no event for the
    # turn, and it goes on past that floor toward the next floor in its new direction", and Passing: it "goes on there
    # too". A carries pex up from 0 and passes 1 at tick 2; FIRE at 2; at tick 3 A reaches 2, turns back and writes
    # `PASS A 2`; it passes 1 again at tick 4 and opens at the lobby at tick 5, where pex is evacuated. B departs from 1
    # at tick 2 and opens at the lobby at tick 3. CLEAR at 8 closes both.
    spec = spec_of(floors=8, starts=(0, 1), capacity=3, features={
        "fire": {"floor": "LOBBY", "riders": "LEAVE"}, "passing": {"pass": "ALL", "reverse": "TRAVEL"}})
    out = run(spec, """
        CALL at=0 name=pex from=0 to=5
        FIRE at=2
        CLEAR at=8
    """)
    assert out[:19] == [
        "0 CALL pex 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 BOARD pex A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 PASS A 1", "2 FIRE", "2 DEPART B 1 DOWN", "3 PASS A 2", "3 OPEN B 0 NONE", "3 RECALL B 0",
        "4 PASS A 1", "5 OPEN A 0 NONE", "5 EVACUATE pex A", "5 RECALL A 0", "8 CLEAR", "8 CLOSE A 0",
        "8 CLOSE B 0"]
    assert "PASSED A 0 2 1 0 0 0 0 0" in out


def test_wrongway_comes_before_served():
    # Wrong way: `WRONGWAY` comes right after `BOARD`, "before any other event of that boarding: when the boarding also
    # makes the simulator write a SERVED event (see Call log), that event comes right after the WRONGWAY event". A
    # carries pod (to 3) and rab (to 5) up; kif puts on 3 DOWN at tick 2 (c = 2). A opens at 3 at tick 4 with UP (work
    # beyond, rab), pod alights, nobody waits UP, so kif, the last passenger of 3 DOWN, boards the wrong way: BOARD,
    # WRONGWAY, then SERVED with 4 - 2 = 2.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        "wrongway": {"mode": "ALWAYS", "after": 3}, "callog": {"at": "LAST"}})
    out = run(spec, """
        CALL at=0 name=pod from=0 to=3
        CALL at=0 name=rab from=0 to=5
        CALL at=2 name=kif from=3 to=1
    """)
    board = out.index("4 BOARD kif A")
    assert out[board - 2:board + 3] == ["4 OPEN A 3 UP", "4 ALIGHT pod A", "4 BOARD kif A", "4 WRONGWAY kif A",
                                        "4 SERVED 3 DOWN A 2"]


def test_inspection_car_with_a_vip_rider_stops_only_for_its_riders():
    # Cars: "A car in inspection mode also stops and opens its door at every floor it reaches (see Inspection), unless
    # it is ... a car with at least one VIP rider, which stops only at the destinations of its riders (see VIP)." A
    # opens at 0 for vos (VIP, to 3) at tick 0; INSPECT at 1 (A keeps its call), vos boards and A departs UP, 2 ticks
    # per floor in inspection mode. It goes on past 1 (tick 3) and 2 (tick 5) without stopping and opens at 3 at tick 7,
    # where vos alights; END 8, before the inspection ends, so no INSPECT_END.
    spec = spec_of(floors=8, starts=(0, 7), capacity=3, features={
        "vip": {"mode": "EXPRESS"}, "inspection": {"calls": "KEEP", "stops": "ALWAYS"}})
    out = run(spec, """
        CALL at=0 name=vos from=0 to=3 vip=1
        INSPECT at=1 car=A ticks=20
    """)
    assert out[:11] == ["0 CALL vos 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP", "1 INSPECT A", "1 BOARD vos A",
                        "1 CLOSE A 0", "1 DEPART A 0 UP", "7 OPEN A 3 NONE", "7 ALIGHT vos A", "7 CLOSE A 3", "END 8"]
    assert "CAR A 3 3 2 1" in out
