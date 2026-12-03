"""Rules where features meet: the SLA limit of a passenger who is going to transfer, priority calls before pressed
calls, texts that name no rule that the spec lacks, an idle car under recall with a rider bound for its floor, with and
without Redirect, an express car that opens for a rider bound for a floor that it does not serve, a parked car that
nudges and reopens, the walk-in ticks of Reopen, the order of WALKIN against SHUT_OUT and DENIED, the hall call of a
passenger who does not count, and the recall floor as a stop of a broken car. Every expected line is derived from the
texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

EXPRESS = {"express": {"car": "A", "serves": "EVEN", "low": 3}}
FIRE = {"fire": {"floor": "LOBBY", "riders": "WAIT"}}


def test_sla_limit_of_a_passenger_who_is_going_to_transfer():
    # SLA: d is the distance to "the destination that the passenger has right after that event, once the rules of
    # Transfers have acted on it". The sky lobby is floor ⌊8 / 2⌋ = 4, and hek (0 to 6) crosses it, so its limit is
    # 3 + 4 = 7, not 3 + 6 = 9. A comes down from 7 at 2 ticks per floor and opens at the lobby at tick 14; the SLA
    # count grows in each tally step from tick 0 and is 7 at tick 6: `6 LATE hek 0`.
    spec = spec_of(floors=8, starts=(7, 7), travel=2, features={
        "transfers": {"trips": "ALL", "board": "ANY"}, "sla": {"limit": 3, "target": "TRIP", "repeat": "ONCE"}})
    out = run(spec, "CALL at=0 name=hek from=0 to=6")
    assert [line for line in out if " LATE " in line] == ["6 LATE hek 0"]
    assert "14 BOARD hek A" in out and "SLA 1 1 1" in out


def test_priority_call_goes_before_a_pressed_call():
    # Dispatch policy: the pressed calls go before the other calls, and "Each rule below that puts the priority calls
    # ... before the other calls comes on top of this one". A comes down from 7 for vec (3 UP) at 2 ticks per floor. vec
    # presses again at tick 3 (press counts 1 to 4 in the tally steps of ticks 0 to 3), so 3 UP loses A, which has no
    # stop left and halts at 5 at tick 4. pim puts on 0 UP, a priority call, at tick 4. The assignment step of tick 4
    # takes 0 UP (priority, not pressed) before 3 UP (pressed, waiting number 1); both go to A, nearest (5 and 2 floors
    # against 7 and 4 for B).
    spec = spec_of(floors=8, starts=(7, 7), travel=2, features={
        "repress": {"after": 4, "assign": "POLICY", "repeat": "ONCE"},
        "priority": {"floors": "LOBBY", "pick": "POLICY", "others": "ANY"}})
    out = run(spec, """
        CALL at=0 name=vec from=3 to=5
        CALL at=4 name=pim from=0 to=2
    """)
    assert out[:9] == ["0 CALL vec 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 7 DOWN", "3 REPRESS vec 3", "4 HALT A 5",
                       "4 CALL pim 0 UP", "4 ASSIGN 0 UP A", "4 ASSIGN 3 UP A", "4 DEPART A 5 DOWN"]


def test_texts_name_no_rule_that_the_spec_lacks():
    # Night mode speaks of `ROUND` only under that policy, Trip logs of `EVACUATE` only with the riders LEAVE of Fire,
    # and Floor log of a pending cancel only with the riders NEXT of Cancel.
    text = describe_spec(spec_of(policy="NEAREST", features={
        "fire": {"floor": "LOBBY", "riders": "WAIT"}, "cancel": {"riders": "FAIL"},
        "nightmode": {"quiet": 10, "duty": "A", "calls": "KEEP"},
        "tripslog": {"floors": "REACHED", "tick": "FIRST_BOARD"}, "floorlog": {"order": "FLOOR", "floors": "USED"}}))
    assert "ROUND" not in text and "EVACUATE" not in text and "cancel is pending" not in text
    text = describe_spec(spec_of(policy="ROUND", features={
        "fire": {"floor": "LOBBY", "riders": "LEAVE"}, "cancel": {"riders": "NEXT"},
        "nightmode": {"quiet": 10, "duty": "A", "calls": "KEEP"},
        "tripslog": {"floors": "REACHED", "tick": "FIRST_BOARD"}, "floorlog": {"order": "FLOOR", "floors": "USED"}}))
    assert "counts as the previous call assigned by the policy `ROUND`" in text
    assert "An `EVACUATE` event (see Fire) is not an `ALIGHT` event." in text
    assert "such as a rider whose cancel is pending (see Cancel)" in text


def wek_sent_to_floor_3(first: str = "", more: str = "") -> str:
    """wek rides express car A up from the lobby to floor 4; at tick 3, as A has just reached floor 2, a GOTO gives it
    floor 3, which A does not serve. `first` comes after wek's CALL line and `more` after the GOTO line."""
    return f"""
        CALL at=0 name=wek from=0 to=4
        {first}
        GOTO at=3 name=wek to=3
        {more}
    """


def test_idle_car_under_recall_opens_for_a_rider_bound_for_its_floor():
    # Ticks, step 6: "each of them applies only to a car to which none of the rules before it applies", and with
    # Redirect the rule on a rider bound for the floor of the car comes before the rule on cars under recall (Fire: "But
    # an idle car under recall away from the recall floor ... opens its door there"). A opens at 0 at tick 0, wek boards
    # and A departs at tick 1, reaches 1 at tick 2 and 2 at tick 3 (GOTO). At tick 4 A reaches 3, which it does not
    # serve and with no work beyond: `4 HALT A 3`. FIRE comes in the commands step. In the departure step A opens at 3;
    # its direction is DOWN (Cars, rule 3: the recall floor 0 is a stop below), and wek alights. B departs toward the
    # lobby. A closes at tick 5 and departs toward the recall floor.
    spec = spec_of(floors=8, starts=(0, 7), features={**EXPRESS, **FIRE, "redirect": {"same": "KEEP"}})
    out = run(spec, wek_sent_to_floor_3(more="FIRE at=4\nCLEAR at=12"))
    assert out[7:15] == ["4 HALT A 3", "4 FIRE", "4 OPEN A 3 DOWN", "4 ALIGHT wek A", "4 DEPART B 7 DOWN",
                         "5 CLOSE A 3", "5 DEPART A 3 DOWN", "8 OPEN A 0 NONE"]


def test_idle_car_under_recall_departs_with_a_rerouted_rider_without_redirect():
    # Without Redirect, the rule on a rider bound for the floor of the car comes after the rule on cars under recall
    # (Ticks, step 6), and Closed floors: "A car that is IDLE at that floor opens its door there ..., unless it is under
    # recall away from the recall floor". CLOSEFLOOR 4 at tick 3 reroutes wek to 3 (floors 3 and 5 are equally near, the
    # lower one); A halts at 3 at tick 4 as above, FIRE comes, and A departs toward the lobby with wek, who alights
    # there at tick 7 and waits again (riders WAIT), bound for 3.
    spec = spec_of(floors=8, starts=(0, 7), features={
        **EXPRESS, **FIRE, "floorclose": {"waiting": "KEEP", "riders": "NEAREST"}})
    out = run(spec, """
        CALL at=0 name=wek from=0 to=4
        CLOSEFLOOR at=3 floor=4
        FIRE at=4
        CLEAR at=12
        OPENFLOOR at=12 floor=4
    """)
    assert out[6:16] == ["3 CLOSEFLOOR 4", "3 REROUTE wek 3", "4 HALT A 3", "4 FIRE", "4 DEPART A 3 DOWN",
                         "4 DEPART B 7 DOWN", "7 OPEN A 0 NONE", "7 ALIGHT wek A", "7 CALL wek 0 UP", "7 RECALL A 0"]


def test_express_car_opens_for_a_rider_bound_for_a_floor_that_it_does_not_serve():
    # Express: "While the car moves, it never stops at that floor ...: it goes on past the floor while it has work
    # beyond it in its direction, and halts there otherwise", and the rule of the departure step on a rider bound for
    # the floor of the car applies at a floor that the car does not serve. Alone, wek makes A halt at 3 at tick 4 and
    # open there in the departure step (direction NONE, no other stop); A closes at tick 5. With bom bound for 6, A goes
    # on past 3 (work beyond), opens at 6 at tick 7 with DOWN (rule 3, wek's floor 3 below), comes back down, goes on
    # past 5 and 4 and halts at 3 at tick 10, where it opens for wek.
    spec = spec_of(floors=8, starts=(0, 7), features={**EXPRESS, "redirect": {"same": "KEEP"}})
    out = run(spec, wek_sent_to_floor_3())
    assert out[7:11] == ["4 HALT A 3", "4 OPEN A 3 NONE", "4 ALIGHT wek A", "5 CLOSE A 3"]
    out = run(spec, wek_sent_to_floor_3(first="CALL at=0 name=bom from=0 to=6"))
    assert out[8:18] == ["3 GOTO wek 3", "7 OPEN A 6 DOWN", "7 ALIGHT bom A", "7 CLOSE A 6", "7 DEPART A 6 DOWN",
                         "10 HALT A 3", "10 OPEN A 3 NONE", "10 ALIGHT wek A", "11 CLOSE A 3", "END 12"]


def test_parked_car_that_nudges_and_reopens_is_not_parked_at_clear():
    # Fire: "A car that nudges is no longer parked from its NUDGE event on ... When a HOLD command makes it reopen
    # before its CLOSE event, it is an open car under recall that is not parked". FIRE at 0: A begins to open at the
    # lobby (1 opening tick), opens at tick 1 and is parked with 1 open tick; its nudge count grows at ticks 2, 3 and 4
    # and it nudges at tick 5. HOLD at tick 6 reopens it with 1 + 4 = 5 open ticks; the CLEAR after it gives open ticks
    # only to parked cars, so A keeps 5. pim's call goes to A (B is moving down, last at floor 1): ETA S = 5 (OPEN),
    # L = 0 (direction NONE). A nudges again at once (nudge count 3, no CLOSE), closes at tick 7, and the call, which
    # lost A, goes to A again at tick 8 (A and B idle at the lobby, car order) with ETA 0. So <eta>, the last field of
    # the CAR line, is 5 + 0 = 5 (1 + 0 if A were parked at the CLEAR).
    spec = spec_of(floors=8, starts=(0, 7), dwell=1, features={
        **FIRE, "nudging": {"limit": 3, "count": "TOTAL"}, "doortime": {"opening": 1, "closing": 1, "reopen": "OFF"},
        "holddoor": {"moving": "NEXT"}, "eta": {"way": "SAME", "count": "RIDERS"}})
    out = run(spec, """
        FIRE at=0
        HOLD at=6 car=A ticks=4
        CLEAR at=6
        CALL at=6 name=pim from=0 to=3
    """)
    assert out[:17] == ["0 FIRE", "0 OPENING A 0", "0 DEPART B 7 DOWN", "1 OPEN A 0 NONE", "1 RECALL A 0",
                        "5 NUDGE A", "5 CLOSING A 0", "6 HOLD A", "6 REOPEN A", "6 CLEAR", "6 CALL pim 0 UP",
                        "6 ASSIGN 0 UP A", "6 NUDGE A", "6 CLOSING A 0", "7 HALT B 0", "7 CLOSE A 0",
                        "8 ASSIGN 0 UP A"]
    car_a = next(line for line in out if line.startswith("CAR A "))
    assert car_a.split()[-1] == "5"


def test_reopen_counts_the_walkin_ticks_of_the_opening():
    # Reopen and Walk-in: "The open ticks that a car got at an OPEN event are those that it has once the riders who
    # alight at that event have alighted: they include the tick that each WALKIN event of that moment adds". hek
    # (0 to 6) rides A to the sky lobby, floor 4, where A opens at tick 6; hek transfers, begins to wait and, as it may
    # board no car at tick 6 (mode FIRST), presses: A has 1 + 1 = 2 open ticks, and 2 is the number that it got. Tick 6:
    # 2 to 1; tick 7: hek boards, 1 to 0, and RESET makes them 2 (<added> grows by 2, after 1 at the lobby); ticks 8 and
    # 9: A closes at tick 9. With ADD and an allowance of 2, nothing is left at tick 7 (2 + 0), so A closes at tick 7.
    walkin = {"transfers": {"trips": "ALL", "board": "ANY"}, "walkin": {"mode": "FIRST", "press": "ON"}}
    spec = spec_of(floors=8, starts=(0, 7), dwell=1, features={**walkin, "reopen": {"mode": "RESET", "max": 5}})
    out = run(spec, "CALL at=0 name=hek from=0 to=6")
    assert out[6:13] == ["6 OPEN A 4 NONE", "6 ALIGHT hek A", "6 TRANSFER hek", "6 CALL hek 4 UP",
                         "6 WALKIN hek A", "6 ASSIGN 4 UP A", "7 BOARD hek A"]
    assert "9 CLOSE A 4" in out and "CAR A 6 6 3 1 3" in out
    spec = spec_of(floors=8, starts=(0, 7), dwell=1, features={**walkin, "reopen": {"mode": "ADD", "max": 2}})
    out = run(spec, "CALL at=0 name=hek from=0 to=6")
    assert "7 CLOSE A 4" in out and "CAR A 6 6 3 1 1" in out


def test_walkin_comes_before_denied_and_shut_out():
    # Walk-in: "A passenger who is shut out ... or is refused ... right after its CALL event presses the button first:
    # its WALKIN events come before its SHUT_OUT or DENIED event". kol (no badge, bound for the secured top floor)
    # begins to wait at tick 1 where A is open going up: WALKIN, then DENIED; A has 2 open ticks at tick 1 and closes at
    # tick 2. B, held open at the closed floor 3 with 1 + 1 open ticks, gets a WALKIN from kol, who is then shut out;
    # its open ticks go 2, 1, back to 2 at tick 1, 1, 0 at tick 2.
    spec = spec_of(floors=8, starts=(0, 7), dwell=1, features={
        "walkin": {"mode": "FIRST", "press": "ON"}, "lockout": {"floors": "TOP", "check": "BOTH"}})
    out = run(spec, """
        CALL at=0 name=pim from=0 to=3
        CALL at=1 name=kol from=0 to=7
    """)
    assert out[3:9] == ["1 CALL kol 0 UP", "1 WALKIN kol A", "1 DENIED kol", "1 BOARD pim A", "2 CLOSE A 0",
                        "2 DEPART A 0 UP"]
    spec = spec_of(floors=8, starts=(0, 3), dwell=1, features={
        "walkin": {"mode": "FIRST", "press": "ON"}, "floorclose": {"waiting": "LEAVE", "riders": "LOBBY"},
        "holddoor": {"moving": "NEXT"}})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=3
        HOLD at=0 car=B ticks=1
        CALL at=1 name=kol from=3 to=5
    """)
    assert out[:8] == ["0 CLOSEFLOOR 3", "0 HOLD B", "0 OPEN B 3 NONE", "1 CALL kol 3 UP", "1 WALKIN kol B",
                       "1 SHUT_OUT kol 3", "2 CLOSE B 3", "END 3"]


def test_hall_call_of_a_passenger_who_does_not_count():
    # Hall calls: "The rules of Patience and Repress that speak of the hall call of a waiting passenger ... mean that
    # call also for a passenger who does not count". nos waits at 0 for the closed floor 2 and does not count; jup
    # counts, so 0 UP is on and goes to A, which comes down from 7 at 2 ticks per floor and opens at tick 14. Patience
    # (UNASSIGNED): nos's count stays while 0 UP has A; once jup boards at tick 14, the call is off, and the count grows
    # at ticks 14 to 18: `18 GIVEUP nos 0` (not 4). Repress: nos presses again at tick 3, and 0 UP, which jup puts on at
    # tick 1, loses A and is assigned again at tick 4.
    closed = {"floorclose": {"waiting": "KEEP", "riders": "LOBBY"}}
    spec = spec_of(floors=8, starts=(7, 7), travel=2, features={
        "patience": {"limit": 5, "counts": "UNASSIGNED"}, **closed})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=2
        CALL at=0 name=nos from=0 to=2
        CALL at=0 name=jup from=0 to=5
    """)
    assert out[3:10] == ["0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN", "14 OPEN A 0 UP", "14 BOARD jup A", "14 CLOSE A 0",
                         "14 DEPART A 0 UP", "18 GIVEUP nos 0"]
    spec = spec_of(floors=8, starts=(7, 7), travel=2, features={
        "repress": {"after": 4, "assign": "POLICY", "repeat": "ONCE"}, **closed})
    out = run(spec, """
        CLOSEFLOOR at=0 floor=2
        CALL at=0 name=nos from=0 to=2
        CALL at=1 name=jup from=0 to=5
        OPENFLOOR at=20 floor=2
    """)
    assert out[2:7] == ["1 CALL jup 0 UP", "1 ASSIGN 0 UP A", "1 DEPART A 7 DOWN", "3 REPRESS nos 0",
                        "4 ASSIGN 0 UP A"]


def test_recall_floor_is_a_stop_of_a_broken_car():
    # Fire: "A broken car is under recall too, and the recall floor is one of its stops". B breaks down at 5 with no
    # rider and no call; FIRE at 1, CLEAR at 3. Fewest stops: in the tally steps of ticks 1 and 2, A (parked at the
    # lobby) and B each have one stop, the lobby; at ticks 0, 3 and 4 they have none. Stop sums 2 and 2.
    spec = spec_of(floors=8, starts=(0, 5), features={
        **FIRE, "breakdowns": {"calls": "KEEP"}, "stopsrule": {"count": "ALL"}})
    out = run(spec, """
        BREAK at=0 car=B ticks=4
        FIRE at=1
        CLEAR at=3
    """)
    assert out == ["0 BROKEN B", "1 FIRE", "1 OPEN A 0 NONE", "1 RECALL A 0", "3 CLEAR", "3 CLOSE A 0",
                   "4 REPAIRED B", "END 5", "CAR A 0 0 1 0 2", "CAR B 5 0 0 4 2", "FIRETIME 2"]
