"""Rules where features meet: an open car at FIRE with Doortime, room and boarding in an independent car, loaded cars
with a VIP rider or in independent service that do not bypass a floor, the riders who arrive at the recall floor or at
the floor where a car goes out of service, a pending cancel at the recall floor, a HOLD of an opening car that waits
through service, a passenger bound for a closed floor who takes the stairs, and texts that point only to rules of
Service that the spec has. Every expected line is derived from the texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

FIRE_WAIT = {"fire": {"floor": "LOBBY", "riders": "WAIT"}}
COURIERS = {"couriers": {"resume": "NOW", "pause": 2}}


def test_open_car_at_fire_begins_to_close_with_doortime():
    # Fire: "every car under recall that is `OPEN` begins to close its door at once, one by one in car order, by the
    # rules of Doortime". pud puts on 0 UP at tick 0; A opens at the lobby in the departure step (`OPENING`, 1 opening
    # tick) and is `OPEN` in the doors step of tick 1, so pud would board at tick 2. FIRE comes first, in the commands
    # step of tick 2: A begins to close, with 2 closing ticks, which go down in the doors steps of ticks 2 and 3, and B,
    # idle at the recall floor 7, begins to open in the departure step of tick 2. At tick 3 A closes, B opens and is
    # parked, and A departs toward the recall floor.
    spec = spec_of(floors=8, starts=(0, 7), features={
        "fire": {"floor": "TOP", "riders": "WAIT"}, "doortime": {"opening": 1, "closing": 2, "reopen": "OFF"}})
    out = run(spec, """
        CALL at=0 name=pud from=0 to=1
        FIRE at=2
        CLEAR at=10
    """)
    assert out[:11] == ["0 CALL pud 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0", "1 OPEN A 0 UP", "2 FIRE",
                        "2 CLOSING A 0", "2 OPENING B 7", "3 CLOSE A 0", "3 OPEN B 7 NONE", "3 RECALL B 7",
                        "3 DEPART A 0 UP"]


def test_passenger_who_has_no_room_in_an_independent_car_still_may_board_it():
    # Cars: "A passenger has room in an independent car only when the car has no riders ... a passenger who waits at the
    # floor of an independent car that has riders still may board it", and Boardtime: the rate cut the boarding when 1
    # passenger boarded and a passenger who may board the car still waits. Independent car A opens at the lobby at tick
    # 0 (direction `NONE`); 0 UP goes to B. At tick 1, A takes kim's direction, kim boards, and lob, who may board A but
    # has no room, still waits: the boarding was cut, so A keeps its 1 open tick. At tick 2 nobody boards, A closes and
    # departs. A reading of the rule as one on who may board closes A at tick 1.
    spec = spec_of(floors=8, starts=(0, 7), features={
        "independent": {"board": "ONE"}, "boardtime": {"rate": 1, "mode": "KEEP"}})
    out = run(spec, """
        INDEP at=0 car=A
        CALL at=0 name=kim from=0 to=3
        CALL at=0 name=lob from=0 to=4
        INDEP at=10 car=A
    """)
    assert out[:9] == ["0 INDEP A ON", "0 CALL kim 0 UP", "0 CALL lob 0 UP", "0 ASSIGN 0 UP B", "0 OPEN A 0 NONE",
                       "0 DEPART B 7 DOWN", "1 BOARD kim A", "2 CLOSE A 0", "2 DEPART A 0 UP"]


def test_loaded_car_with_a_vip_rider_does_not_bypass_its_call():
    # Cars (Bypass): "The rules above by which a car with a VIP rider ... do not stop at a floor ... come before this
    # one: such a car does not bypass the floor and writes no `BYPASS` event there, and no call loses its car by this
    # rule." With 2 riders a car, a car with 1 rider is loaded. Both calls go to A at tick 0 (3 UP: A is 3 floors away,
    # B 4). A opens at 1 at tick 1 and vic (VIP) boards; at tick 3 A reaches 3, its call, and goes on, as 3 is not vic's
    # destination; it keeps 3 UP (VIP: "Its calls of that floor stay its calls"). vic alights at 6 at tick 6 (direction
    # DOWN, rule 3 of Cars, as 3 is below), and A comes back down and opens at 3 at tick 9 by reason 3 for bob.
    spec = spec_of(floors=8, starts=(0, 7), capacity=2, features={
        "vip": {"mode": "EXPRESS"}, "bypass": {"load": "NEARLY", "calls": "DROP"}})
    out = run(spec, """
        CALL at=0 name=vic from=1 to=6 vip=1
        CALL at=0 name=bob from=3 to=5
    """)
    assert not any(" BYPASS " in line for line in out)
    assert out[:17] == ["0 CALL vic 1 UP", "0 CALL bob 3 UP", "0 ASSIGN 1 UP A", "0 ASSIGN 3 UP A",
                        "0 DEPART A 0 UP", "1 OPEN A 1 UP", "1 BOARD vic A", "1 CLOSE A 1", "1 DEPART A 1 UP",
                        "6 OPEN A 6 DOWN", "6 ALIGHT vic A", "6 CLOSE A 6", "6 DEPART A 6 DOWN", "9 OPEN A 3 UP",
                        "9 BOARD bob A", "9 CLOSE A 3", "9 DEPART A 3 UP"]


def test_loaded_independent_car_does_not_bypass_with_stop_any():
    # Same rule for an independent car, whose stop rule holds whatever the other reasons to stop give. kim boards
    # independent car A at tick 1 (loaded: 1 of 2 riders), lob puts on 3 UP at tick 2, which goes to B (halted at 5). At
    # tick 4 A reaches 3: reason 3 of stop_any holds (3 UP is on, A has 1 rider, lob may board it, work beyond), but A
    # does not stop there and writes no `BYPASS`, while B, moving down, stops there by reason 4.
    spec = spec_of(floors=8, starts=(0, 7), capacity=2, stop_any=True, features={
        "independent": {"board": "ALL"}, "bypass": {"load": "NEARLY", "calls": "KEEP"}})
    out = run(spec, """
        INDEP at=0 car=A
        CALL at=0 name=kim from=0 to=6
        CALL at=2 name=lob from=3 to=7
        INDEP at=20 car=A
    """)
    assert not any(" BYPASS " in line for line in out)
    assert out[5:13] == ["1 BOARD kim A", "1 CLOSE A 0", "1 DEPART A 0 UP", "2 HALT B 5", "2 CALL lob 3 UP",
                         "2 ASSIGN 3 UP B", "2 DEPART B 5 DOWN", "4 OPEN B 3 UP"]


def test_riders_at_the_recall_floor_arrive_as_usual():
    # Fire: "A rider whose destination is the recall floor arrives there as a rider who alights at its destination when
    # its car opens (see Cars)": jor, with an errand, goes on it, and buf, a courier whose first leg ends at the lobby,
    # finishes that leg and begins to wait for floor 5. Both board A at 3 at tick 1; A reaches 2 at tick 2, when FIRE
    # comes, and the recall floor 0 at tick 4, where every rider alights in boarding order. jor comes back from its
    # errand of 4 ticks at tick 8; B reaches the lobby at tick 9.
    spec = spec_of(floors=8, starts=(3, 7), features={**COURIERS, "errands": {"back": "ORIGIN"}, **FIRE_WAIT})
    out = run(spec, """
        CALL at=0 name=jor from=3 to=0 stay=4
        CALL at=0 name=buf from=3 to=5 via=0
        FIRE at=2
        CLEAR at=12
    """)
    assert out[10:19] == ["4 OPEN A 0 NONE", "4 ALIGHT jor A", "4 ERRAND jor 0 3", "4 ALIGHT buf A",
                          "4 CALL buf 0 UP", "4 RECALL A 0", "8 CALL jor 0 UP", "9 OPEN B 0 NONE", "9 RECALL B 0"]


def test_riders_of_a_car_going_out_of_service_arrive_as_usual():
    # Service: "A rider whose destination is the floor arrives there as a rider who alights at its destination when its
    # car opens (see Cars)". tam (0 to 6) crosses the sky lobby 4, so 4 is its destination; wib's first leg ends at 4.
    # SERVICE comes at tick 4, as A has just reached 3, so A stops at 4 at tick 5 with the direction `NONE`: tam
    # transfers there and wib finishes its first leg, both with a new `CALL`. Both calls go to B, and A closes and goes
    # out of service.
    spec = spec_of(floors=8, starts=(0, 7), features={
        **COURIERS, "transfers": {"trips": "ALL", "board": "ANY"}, "service": {"mode": "NOW"}})
    out = run(spec, """
        CALL at=0 name=tam from=0 to=6
        CALL at=0 name=wib from=0 to=2 via=4
        SERVICE at=4 car=A ticks=3
    """)
    assert out[8:20] == ["4 SERVICE A", "5 OPEN A 4 NONE", "5 ALIGHT tam A", "5 TRANSFER tam", "5 CALL tam 4 UP",
                         "5 ALIGHT wib A", "5 CALL wib 4 DOWN", "5 ASSIGN 4 UP B", "5 ASSIGN 4 DOWN B", "5 CLOSE A 4",
                         "5 OUT A 4", "5 DEPART B 7 DOWN"]


def test_rider_whose_cancel_is_pending_is_cancelled_at_the_recall_floor():
    # Fire: "A rider whose cancel is pending and whose destination is not the recall floor is cancelled right after its
    # `ALIGHT` event instead of waiting (see Cancel)". kim (3 to 6) rides A up; FIRE at tick 2, as A has reached 4; A
    # turns back at 5 at tick 3, when the CANCEL makes kim's cancel pending (A is moving, nothing is written), and opens
    # at the lobby at tick 8.
    spec = spec_of(floors=8, starts=(3, 7), features={"cancel": {"riders": "NEXT"}, **FIRE_WAIT})
    out = run(spec, """
        CALL at=0 name=kim from=3 to=6
        FIRE at=2
        CANCEL at=3 name=kim
        CLEAR at=12
    """)
    assert out[8:12] == ["8 OPEN A 0 NONE", "8 ALIGHT kim A", "8 CANCELLED kim", "8 RECALL A 0"]


def test_hold_of_an_opening_car_waits_through_service():
    # Holddoor: "a car that becomes `OPEN` without an `OPEN` event, such as ... an `OPENING` car that a SERVICE command
    # takes out of service (see Doortime), does not take the holds that wait, and they still wait for its next `OPEN`
    # event, also when the car goes out of service and comes back first". The HOLD makes idle A begin to open (2 opening
    # ticks); the SERVICE at tick 1 makes it `OPEN` without an event, and it begins to close (1 closing tick) and goes
    # out at its `CLOSE` event. Back at tick 4, it opens for kim at tick 8 with 1 + 2 open ticks: kim boards at tick 9
    # and A begins to close at tick 11 (at tick 9 without the hold).
    spec = spec_of(floors=8, starts=(0, 7), features={
        "service": {"mode": "NOW"}, "doortime": {"opening": 2, "closing": 1, "reopen": "OFF"},
        "holddoor": {"moving": "FAIL"}})
    out = run(spec, """
        HOLD at=0 car=A ticks=2
        SERVICE at=1 car=A ticks=3
        CALL at=6 name=kim from=0 to=2
    """)
    assert out[:14] == ["0 HOLD A", "0 OPENING A 0", "1 SERVICE A", "1 CLOSING A 0", "1 CLOSE A 0", "1 OUT A 0",
                        "4 BACK A", "6 CALL kim 0 UP", "6 ASSIGN 0 UP A", "6 OPENING A 0", "8 OPEN A 0 UP",
                        "9 BOARD kim A", "11 CLOSING A 0", "12 CLOSE A 0"]


def test_passenger_bound_for_a_closed_floor_takes_the_stairs():
    # Closed floors: "They take the stairs by the rules of Stairs as any waiting passenger does, and a walking passenger
    # arrives at its destination when its walk ends, whether that floor is closed then or not". CLOSEFLOOR 2 at tick 1
    # makes huz's call go off, and A, with no stop left, halts at 6 at tick 2. huz's wait at the lobby is 3 in the tally
    # step of tick 2, so it walks, 3 ticks per floor up, and arrives at 2 at tick 8, while 2 is still closed.
    spec = spec_of(floors=8, starts=(7, 7), travel=2, features={
        "stairs": {"after": 3, "per": 2, "reach": 2, "trips": "ALL"},
        "floorclose": {"waiting": "KEEP", "riders": "NEAREST"}})
    out = run(spec, """
        CALL at=0 name=huz from=0 to=2
        CLOSEFLOOR at=1 floor=2
        OPENFLOOR at=9 floor=2
    """)
    assert out[:8] == ["0 CALL huz 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN", "1 CLOSEFLOOR 2", "2 HALT A 6",
                       "2 WALK huz 0", "8 ARRIVE huz 2", "9 OPENFLOOR 2"]


def test_texts_point_only_to_service_rules_that_the_spec_has():
    # With the mode EMPTY, no rider alights by the rules of Service, so Earthquake, Wait statistics and Histograms do
    # not point to such rules; with Fire's riders WAIT, the last two point to Fire.
    def text(service, riders):
        return describe_spec(spec_of(features={
            "service": {"mode": service}, "fire": {"floor": "LOBBY", "riders": riders},
            "earthquake": {"calls": "DROP", "riders": "LEAVE"}, "waitstats": {"by": "FLOOR", "floors": "ALL"},
            "histogram": {"bounds": [3, 6, 11], "form": "BUCKETS", "who": "DONE"}}))
    empty = text("EMPTY", "LEAVE")
    assert "alight by the rules of Service" not in empty and "before its destination (see Service)" not in empty
    assert "begins to wait at that floor (see Service)" not in empty
    fire = text("EMPTY", "WAIT")
    assert "begins to wait at that floor (see Fire)" in fire and "before its destination (see Fire)" in fire
    both = text("NOW", "WAIT")
    assert "all its riders alight by the rules of Service" in both  # Earthquake LEAVE
    assert "begins to wait at that floor (see Service and Fire)" in both
