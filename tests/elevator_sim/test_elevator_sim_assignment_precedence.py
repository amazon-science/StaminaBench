"""Which rule comes first when the rules of several sections on hall calls and their assignment to cars meet: calls
that a car keeps and that still lose it by the rules of other sections, crowded calls between batch ticks, Reassign
and Call age in the same step, and the car that Priority and Call age pick. Every expected line is derived from the
texts of the sections named in the comments."""

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.describe import describe_spec

QUAKE_KEEP = {"earthquake": {"riders": "WAIT", "calls": "KEEP"}}
CALLAGE_5 = {"callage": {"limit": 5, "move": "ANY"}}
REPRESS_4 = {"repress": {"after": 4, "assign": "POLICY", "repeat": "ONCE"}}


def test_call_that_a_car_kept_at_a_quake_loses_it_when_the_car_closes_with_keep_off():
    # Earthquake (calls KEEP) says that "the calls that cars kept stay their calls" while a quake lasts, and that these
    # calls can still lose their car by the rules of other sections, such as those of Cars (keep off), by which each
    # call of the floor that is still on loses its car when the car closes its door there. A, at 1, gets 2 UP at tick 0
    # (distance 1 against 5) and opens there at tick 1 in the motion step, before the QUAKE command: the command gives
    # it the direction NONE, nobody may board, so its open tick runs out in the doors step and it closes; the call,
    # still on, loses A, and no car can take it until the quake ends at tick 6. Then the assignment step gives it to A
    # again (distance 0), which opens for it in the departure step with UP.
    spec = spec_of(floors=7, starts=(1, 6), features=QUAKE_KEEP)
    text = describe_spec(spec)
    assert ("The calls that cars kept stay their calls and stay their stops. These calls can still lose their car by "
            "the rules of other sections that take a call from its car, as any call can, such as those of Cars;") in text
    out = run(spec, """
        CALL at=0 name=ann from=2 to=5
        QUAKE at=1 ticks=5
    """)
    assert out[:10] == ["0 CALL ann 2 UP", "0 ASSIGN 2 UP A", "0 DEPART A 1 UP", "1 OPEN A 2 UP", "1 QUAKE 6",
                        "1 CLOSE A 2", "6 QUAKE_END", "6 ASSIGN 2 UP A", "6 OPEN A 2 UP", "7 BOARD ann A"]


def test_call_that_a_car_kept_at_a_quake_loses_it_at_a_repress():
    # The same sentence names Repress. A, at 0, departs at tick 0 toward 3, goes on past 1 at tick 1, and the quake
    # makes it stop at 2 at tick 2 (it opens with NONE and closes at once; it has no call of floor 2). ann's press
    # count reaches 4 in the tally step of tick 3, during the quake, and its call loses A. No car can take it until the
    # quake ends at tick 9, when the pressed call goes to A, the nearest car (distance 1 against 3), with an ASSIGN.
    spec = spec_of(floors=7, starts=(0, 6), features={**REPRESS_4, **QUAKE_KEEP})
    text = describe_spec(spec)
    assert ("These calls can still lose their car by the rules of other sections that take a call from its car, as any "
            "call can, such as those of Cars and Repress;") in text
    out = run(spec, """
        CALL at=0 name=ann from=3 to=5
        QUAKE at=1 ticks=8
    """)
    assert out[:11] == ["0 CALL ann 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 0 UP", "1 QUAKE 9", "2 OPEN A 2 NONE",
                        "2 CLOSE A 2", "3 REPRESS ann 3", "9 QUAKE_END", "9 ASSIGN 3 UP A", "9 DEPART A 2 UP",
                        "10 OPEN A 3 UP"]


def test_call_of_a_broken_car_that_keeps_its_calls_is_reassigned_when_it_becomes_urgent():
    # Breakdowns (calls KEEP) says that a broken car "keeps ... its calls ... as they were", and that these calls can
    # still lose their car by the rules of other sections, such as those of Call age, which reassigns an urgent call
    # whatever the state of its car. B (distance 1) gets 6 UP at tick 0 and departs; it breaks down at tick 1 between 5
    # and 6 for 10 ticks. The call is urgent at the tally step of tick 4 (age 5); at tick 5 B is BROKEN, neither IDLE
    # nor OPEN, and A is IDLE: the call goes to A, which departs from 2 (2 ticks per floor) and reaches 6 at tick 13. B,
    # repaired at tick 11, reaches 6 at tick 2 + 10 = 12 with no stop and halts there.
    spec = spec_of(floors=8, starts=(2, 5), travel=2, features={"breakdowns": {"calls": "KEEP"}, **CALLAGE_5})
    text = describe_spec(spec)
    assert ("keeps its floor, its direction, its riders, its calls and its door as they were. Its calls can still lose "
            "their car by the rules of other sections that take a call from its car, as any call can, such as those of "
            "Call age.") in text
    out = run(spec, """
        CALL at=0 name=ann from=6 to=7
        BREAK at=1 car=B ticks=10
    """)
    assert out[:17] == ["0 CALL ann 6 UP", "0 ASSIGN 6 UP B", "0 DEPART B 5 UP", "1 BROKEN B", "4 URGENT 6 UP",
                        "5 REASSIGN 6 UP B A", "5 ASSIGN 6 UP A", "5 DEPART A 2 UP", "11 REPAIRED B", "12 HALT B 6",
                        "13 OPEN A 6 UP", "13 BOARD ann A", "13 CLOSE A 6", "13 DEPART A 6 UP", "15 OPEN A 7 NONE",
                        "15 ALIGHT ann A", "15 CLOSE A 7"]


def test_call_of_a_frozen_car_is_reassigned_to_the_emergency_car_when_it_becomes_urgent():
    # Power (calls KEEP): a frozen car "keeps ... its calls ... as they were", and its calls can still lose their car by
    # the rules of other sections, such as those of Call age. B gets 7 DOWN at tick 0, goes on past 6 at tick 1 and
    # freezes at the POWER command. The call is urgent at tick 4; at tick 5 A, the emergency car, is IDLE and can take
    # it: REASSIGN, and A reaches 7 at tick 12, where it opens with DOWN, the direction of its call. Power comes back at
    # tick 13; B would have reached 7 at tick 2, froze at tick 1, so it reaches 7 at 2 + (13 - 1) = 14 and halts there.
    spec = spec_of(floors=8, starts=(0, 5), features={"power": {"car": "A", "calls": "KEEP"}, **CALLAGE_5})
    text = describe_spec(spec)
    assert ("keeps its floor, its direction, its riders, its calls and its door as they were. Its calls can still lose "
            "their car by the rules of other sections that take a call from its car, as any call can, such as those of "
            "Call age.") in text
    out = run(spec, """
        CALL at=0 name=ann from=7 to=6
        POWER at=1 ticks=12
    """)
    assert out[:17] == ["0 CALL ann 7 DOWN", "0 ASSIGN 7 DOWN B", "0 DEPART B 5 UP", "1 POWER_OFF A", "4 URGENT 7 DOWN",
                        "5 REASSIGN 7 DOWN B A", "5 ASSIGN 7 DOWN A", "5 DEPART A 0 UP", "12 OPEN A 7 DOWN",
                        "12 BOARD ann A", "12 CLOSE A 7", "12 DEPART A 7 DOWN", "13 OPEN A 6 NONE", "13 ALIGHT ann A",
                        "13 POWER_ON", "13 CLOSE A 6", "14 HALT B 7"]


def test_call_kept_by_a_car_in_inspection_mode_loses_it_at_a_repress():
    # Inspection (calls KEEP): "it keeps the calls that it has", and these calls can still lose their car by the rules
    # of other sections, such as those of Repress. A (distance 3 against 4) gets 3 UP and departs at tick 0, 2 ticks per
    # floor; INSPECT at tick 1 keeps the call. At 1 (tick 2), A has no rider and goes on, now 3 ticks per floor. ann
    # presses again at tick 3: the call loses A; at tick 4 only B can take it. A reaches 2 at tick 5 with no stop and
    # halts; B departs from 7 and reaches 3 at tick 12, where it stops for its call in the opposite direction and opens
    # with UP.
    spec = spec_of(floors=8, starts=(0, 7), travel=2, features={"inspection": {"calls": "KEEP", "stops": "RIDERS"},
                                                                 **REPRESS_4})
    text = describe_spec(spec)
    assert ("A car in inspection mode takes no hall call, but it keeps the calls that it has and stops for them by the "
            "rules of Cars. These calls can still lose their car by the rules of other sections that take a call from "
            "its car, as any call can, such as those of Cars and Repress.") in text
    out = run(spec, """
        CALL at=0 name=ann from=3 to=5
        INSPECT at=1 car=A ticks=20
    """)
    assert out[:12] == ["0 CALL ann 3 UP", "0 ASSIGN 3 UP A", "0 DEPART A 0 UP", "1 INSPECT A", "3 REPRESS ann 3",
                        "4 ASSIGN 3 UP B", "4 DEPART B 7 DOWN", "5 HALT A 2", "12 OPEN B 3 UP", "12 BOARD ann B",
                        "12 CLOSE B 3", "12 DEPART B 3 UP"]


def test_call_that_a_car_kept_at_the_night_goes_to_the_duty_car_when_it_becomes_urgent():
    # Night mode (calls KEEP): "The other cars keep the calls that they had when the night began and serve them", and
    # these calls can still lose their car by the rules of other sections, such as those of Call age. ROUND gives
    # 0 UP to A and 1 DOWN to B (at 8, 2 ticks per floor: it would reach 1 at tick 14). A carries ann to 2 by tick 5.
    # The night begins at the tally step of tick 8 (no CALL for 8 ticks) with A as duty car, and B keeps its call. The
    # call is urgent at tick 9 (age 10); at tick 10 B is MOVING and A, IDLE, can take it: REASSIGN to A, which reaches 1
    # at tick 12. B, at 3 at tick 10 with its next floor decided then, reaches 2 at tick 12 with no stop and halts; it
    # goes to rest in the tally step.
    spec = spec_of(floors=9, starts=(0, 8), travel=2, policy="ROUND", features={
        "nightmode": {"quiet": 8, "duty": "A", "calls": "KEEP"}, "callage": {"limit": 10, "move": "ANY"}})
    text = describe_spec(spec)
    assert ("The other cars keep the calls that they had when the night began and serve them by the rules of Cars. "
            "These calls can still lose their car by the rules of other sections that take a call from its car, as any "
            "call can, such as those of Cars and Call age.") in text
    out = run(spec, """
        CALL at=0 name=ann from=0 to=2
        CALL at=0 name=bob from=1 to=0
    """)
    assert out[12:22] == ["9 URGENT 1 DOWN", "10 REASSIGN 1 DOWN B A", "10 ASSIGN 1 DOWN A", "10 DEPART A 2 DOWN",
                          "12 OPEN A 1 DOWN", "12 HALT B 2", "12 BOARD bob A", "12 CLOSE A 1", "12 DEPART A 1 DOWN",
                          "12 NIGHT B"]


def test_crowded_calls_are_held_between_batch_ticks():
    # Batching holds every kind of call in the same way, the priority, urgent and VIP calls and also the crowded calls,
    # which Crowding puts before the other calls. Floor 3 is crowded at the end of the commands step of tick 1, which is
    # not a batch tick (period 2, mode ALL): both calls are held, and they are assigned at tick 2, both to A (distance 3
    # against 3, car order). A opens at 3 at tick 5 with 2 open ticks (1 more at a crowded floor); 3 DOWN loses A when A
    # closes at tick 6 (keep off), is held at tick 7 and goes to A at tick 8.
    spec = spec_of(floors=7, starts=(0, 6), features={"batching": {"period": 2, "mode": "ALL"},
                                                       "crowding": {"crowd": 3, "mode": "TICK"}})
    text = describe_spec(spec)
    assert "Every kind of call is held in the same way: crowded calls are held like the other calls." in text
    out = run(spec, """
        CALL at=1 name=ann from=3 to=5
        CALL at=1 name=bob from=3 to=6
        CALL at=1 name=cid from=3 to=0
    """)
    assert out[:18] == ["1 CALL ann 3 UP", "1 CALL bob 3 UP", "1 CALL cid 3 DOWN", "1 CROWDED 3", "2 ASSIGN 3 UP A",
                        "2 ASSIGN 3 DOWN A", "2 DEPART A 0 UP", "5 OPEN A 3 UP", "5 BOARD ann A", "5 BOARD bob A",
                        "6 CLEARED 3", "6 CLOSE A 3", "6 DEPART A 3 UP", "8 OPEN A 5 UP", "8 ALIGHT ann A",
                        "8 ASSIGN 3 DOWN A", "8 CLOSE A 5", "8 DEPART A 5 UP"]
    assert "BATCHING 3" in out


def test_call_that_reassign_moves_can_go_back_to_its_old_car_by_the_check_of_call_age_in_the_same_step():
    # Reassign says that a call can go back to the car it was taken from "in a later step", and also in the same step by
    # the check of Call age, which comes after it and can give it back; Call age says so too. LEAST gives 0 UP and 4
    # DOWN to A (4 DOWN: one call each, distance 4 against 4, car order) and 8 DOWN to B. A opens at the lobby at tick
    # 0; the HOLD at tick 1 gives it 1 + 4 open ticks, so it closes in the doors step of tick 5, which comes before the
    # assignment step. B departs from 8 at tick 1 and reaches 6 at tick 5 (2 ticks per floor). 4 DOWN is urgent at tick
    # 4 (age 5). At tick 5, Reassign (FAR, gap 2): A is 4 floors away, B 2 <= 4 - 2: the call goes to B (the urgent call
    # prefers an idle car, but no better car is idle). Then Call age: its car B is MOVING, A is IDLE and can take it:
    # back to A, which departs. At tick 6 Reassign takes it from A again (A's floor is still 0 while it moves).
    spec = spec_of(floors=9, starts=(0, 8), travel=2, policy="LEAST", assign_first=False, features={
        "holddoor": {"moving": "FAIL"}, "reassign": {"mode": "FAR", "gap": 2}, **CALLAGE_5})
    text = describe_spec(spec)
    assert ("it can go back to it in a later step, and in the same step by the checks of Call age, which come after "
            "the checks of this section (see Call age).") in text
    assert ("A call that the checks of Reassign reassigned in this step is checked with its new car, and it can go back "
            "to the car that it had before them by this check.") in text
    out = run(spec, """
        CALL at=0 name=pat from=0 to=1
        CALL at=0 name=ben from=8 to=0
        CALL at=0 name=cal from=4 to=0
        HOLD at=1 car=A ticks=4
    """)
    assert out[:22] == ["0 CALL pat 0 UP", "0 CALL ben 8 DOWN", "0 CALL cal 4 DOWN", "0 ASSIGN 0 UP A",
                        "0 ASSIGN 8 DOWN B", "0 ASSIGN 4 DOWN A", "0 OPEN A 0 UP", "0 OPEN B 8 DOWN", "1 HOLD A",
                        "1 BOARD pat A", "1 BOARD ben B", "1 CLOSE B 8", "1 DEPART B 8 DOWN", "4 URGENT 4 DOWN",
                        "5 CLOSE A 0", "5 REASSIGN 4 DOWN A B", "5 ASSIGN 4 DOWN B", "5 REASSIGN 4 DOWN B A",
                        "5 ASSIGN 4 DOWN A", "5 DEPART A 0 UP", "6 REASSIGN 4 DOWN A B", "6 ASSIGN 4 DOWN B"]


def test_priority_call_goes_to_the_car_whose_floor_is_nearest_whatever_the_positions_of_sectors():
    # Priority (pick NEAREST) gives a priority call to the car whose floor is nearest to the floor of the call, where
    # the floor of a moving car is the floor that it last reached or departed from, while the policy SECTOR measures
    # distances from positions, the next floor of a moving car (position NEXT). A takes ann at 3 (distance 0) and
    # departs DOWN at tick 1; at tick 2 it has reached 2, so its floor is 2 and its position 1. bob's lobby call goes to
    # B, whose floor 1 is nearer than 2 (by positions both would be at distance 1, and A would get it in car order).
    spec = spec_of(floors=8, starts=(3, 1), policy="SECTOR", features={
        "priority": {"floors": "LOBBY", "pick": "NEAREST", "others": "ANY"},
        "sectorpolicy": {"position": "NEXT", "rank": "NEAREST"}})
    text = describe_spec(spec)
    assert ("A priority call is not assigned by the dispatch policy: it goes to the car whose floor is nearest to the "
            "floor of the call among the cars that the policy would pick from by the rules of this section. The floor "
            "of a car is the floor where it is, or, while it moves, the floor that it last reached or departed from, "
            "whatever its position in the section Sectors.") in text
    out = run(spec, """
        CALL at=0 name=ann from=3 to=0
        CALL at=2 name=bob from=0 to=5
    """)
    assert out[:11] == ["0 CALL ann 3 DOWN", "0 ASSIGN 3 DOWN A", "0 OPEN A 3 DOWN", "1 BOARD ann A", "1 CLOSE A 3",
                        "1 DEPART A 3 DOWN", "2 CALL bob 0 UP", "2 ASSIGN 0 UP B", "2 DEPART B 1 DOWN",
                        "3 OPEN B 0 UP", "3 BOARD bob B"]


def test_urgent_call_of_a_car_that_is_opening_at_its_floor_goes_to_an_idle_car():
    # Call age keeps the car of a just-urgent call only when it is IDLE or OPEN at the floor of the call; with Doortime
    # it says that a car OPENING or CLOSING there does not keep it. B gets both calls at tick 0, opens at 7
    # (OPENING at tick 0, OPEN at tick 2), takes bob at tick 3, closes at tick 4 and departs. 6 DOWN is urgent at tick
    # 4 (age 5). At tick 5 B reaches 6 and begins to open: in the assignment step its state is OPENING, so the call
    # goes to A, IDLE, which departs. ann boards B at tick 7, the call goes off and A, with no stop left, halts at 3.
    spec = spec_of(floors=8, starts=(0, 7), features={"doortime": {"opening": 2, "closing": 1, "reopen": "OFF"},
                                                       **CALLAGE_5})
    text = describe_spec(spec)
    assert ("Otherwise, whatever the state of its car, also when it is `OPENING` or `CLOSING` at the floor of the call "
            "(see Doortime), when at least one `IDLE` car can take the call, the call is reassigned") in text
    out = run(spec, """
        CALL at=0 name=ann from=6 to=0
        CALL at=0 name=bob from=7 to=1
    """)
    assert out[:19] == ["0 CALL ann 6 DOWN", "0 CALL bob 7 DOWN", "0 ASSIGN 6 DOWN B", "0 ASSIGN 7 DOWN B",
                        "0 OPENING B 7", "2 OPEN B 7 DOWN", "3 BOARD bob B", "3 CLOSING B 7", "4 CLOSE B 7",
                        "4 DEPART B 7 DOWN", "4 URGENT 6 DOWN", "5 OPENING B 6", "5 REASSIGN 6 DOWN B A",
                        "5 ASSIGN 6 DOWN A", "5 DEPART A 0 UP", "6 OPEN B 6 DOWN", "7 BOARD ann B", "7 CLOSING B 6",
                        "8 HALT A 3"]
