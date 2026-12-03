"""Pressed and priority calls on hand-derived workloads: the car of a pressed call (Repress NEAREST) with the
preferences of Priority, the ROUND turn of a pressed priority call, crowded pressed and priority calls under ROOM,
and groups in the up-peak count."""

from elevator_sim_helpers import run, spec_of


def test_a_pressed_call_goes_to_the_nearest_car_even_if_it_has_a_priority_call():
    # Repress NEAREST, Priority LAST. At tick 1 (2, UP) avoids A, which has the priority call (0, UP): B. rid boards
    # A, which leaves up, and lob's call (0, UP) goes to A at tick 2 (NEAREST, a priority call). bbb presses at tick 3
    # (press count 3) and its call loses B. At tick 4 B halts at 4, and the pressed call goes to the nearest of all
    # the cars that can take it: A at 3, although A has a priority call and B has none.
    spec = spec_of(starts=(0, 7, 0), features={
        "repress": {"after": 3, "assign": "NEAREST", "repeat": "ONCE"},
        "priority": {"floors": "LOBBY", "pick": "POLICY", "others": "LAST"}})
    out = run(spec, """
        CALL at=0 name=rid from=0 to=4
        CALL at=1 name=bbb from=2 to=6
        CALL at=2 name=lob from=0 to=3
    """)
    assert out[:15] == [
        "0 CALL rid 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 2 UP", "1 ASSIGN 2 UP B", "1 BOARD rid A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "1 DEPART B 7 DOWN",
        "2 CALL lob 0 UP", "2 ASSIGN 0 UP A",
        "3 REPRESS bbb 2",
        "4 HALT B 4", "4 ASSIGN 2 UP A", "4 REPRESS lob 0",
    ]


def test_a_pressed_priority_call_does_not_count_for_round():
    # ROUND, Repress NEAREST, Priority NEAREST. The lobby call goes to A (both cars at 7, car order) by the rule of
    # Priority, which does not count for ROUND. p presses at tick 1 and the call loses A; A halts at 6 at tick 2 and
    # gets the pressed priority call again, by the rule of Priority, which does not count either. So the first call
    # that ROUND assigns, (4, UP) at tick 3, goes to A, the first car.
    spec = spec_of(starts=(7, 7, 0), travel=2, policy="ROUND", features={
        "repress": {"after": 2, "assign": "NEAREST", "repeat": "ONCE"},
        "priority": {"floors": "LOBBY", "pick": "NEAREST", "others": "ANY"}})
    out = run(spec, """
        CALL at=0 name=pas from=0 to=5
        CALL at=3 name=que from=4 to=6
    """)
    assert out[:9] == [
        "0 CALL pas 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "1 REPRESS pas 0",
        "2 HALT A 6", "2 ASSIGN 0 UP A", "2 DEPART A 6 DOWN",
        "3 CALL que 4 UP", "3 ASSIGN 4 UP A",
    ]


def test_a_crowded_pressed_call_goes_by_room_not_by_the_policy():
    # LEAST, Repress POLICY, Crowding ROOM. (6, UP) goes to A at tick 0 (no calls, nearer). At tick 1 ccc makes
    # floor 6 crowded and (6, DOWN) goes to A by ROOM (no riders, nearer). aaa and bbb press at tick 1, so (6, UP)
    # loses A. At tick 2 the pressed crowded call goes by ROOM to A (no riders, floor 3 against 0), although LEAST
    # would pick B, which has fewer calls.
    spec = spec_of(starts=(2, 0, 0), travel=2, policy="LEAST", features={
        "repress": {"after": 2, "assign": "POLICY", "repeat": "ONCE"},
        "crowding": {"crowd": 3, "mode": "ROOM"}})
    out = run(spec, """
        CALL at=0 name=aaa from=6 to=7
        CALL at=0 name=bbb from=6 to=7
        CALL at=1 name=ccc from=6 to=1
    """)
    assert out[:11] == [
        "0 CALL aaa 6 UP", "0 CALL bbb 6 UP", "0 ASSIGN 6 UP A", "0 DEPART A 2 UP",
        "1 CALL ccc 6 DOWN", "1 CROWDED 6", "1 ASSIGN 6 DOWN A", "1 REPRESS aaa 6", "1 REPRESS bbb 6",
        "2 ASSIGN 6 UP A", "2 REPRESS ccc 6",
    ]


def test_a_crowded_priority_call_goes_by_room_not_by_the_policy():
    # LEAST, Priority POLICY, Crowding ROOM. (1, UP) goes to A at tick 0, which opens at 1 at tick 1. Three
    # passengers make the lobby crowded at tick 1: the priority call (0, UP) goes by ROOM to A (no riders yet, floor 1
    # against 6), although LEAST would pick B, which has no call.
    spec = spec_of(starts=(2, 6, 0), policy="LEAST", features={
        "priority": {"floors": "LOBBY", "pick": "POLICY", "others": "ANY"},
        "crowding": {"crowd": 3, "mode": "ROOM"}})
    out = run(spec, """
        CALL at=0 name=eve from=1 to=3
        CALL at=1 name=fab from=0 to=3
        CALL at=1 name=fec from=0 to=4
        CALL at=1 name=fid from=0 to=5
    """)
    assert out[:9] == [
        "0 CALL eve 1 UP", "0 ASSIGN 1 UP A", "0 DEPART A 2 DOWN",
        "1 OPEN A 1 UP", "1 CALL fab 0 UP", "1 CALL fec 0 UP", "1 CALL fid 0 UP", "1 CROWDED 0",
        "1 ASSIGN 0 UP A",
    ]


def test_a_group_counts_as_one_passenger_for_up_peak():
    # The group gow of 3 is the only passenger at the lobby, so fewer than 2 passengers wait there: no PEAK UP. A
    # comes down from 5 and opens at the lobby at tick 5.
    spec = spec_of(starts=(5, 5, 0), features={"groups": {"mode": "SKIP"},
                                               "uppeak": {"on": 2, "mode": "OPEN", "hold": 1}})
    out = run(spec, "CALL at=0 name=gow from=0 to=3 group=3")
    assert out == [
        "0 CALL gow 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 5 DOWN",
        "5 OPEN A 0 UP", "5 BOARD gow A", "5 CLOSE A 0", "5 DEPART A 0 UP",
        "8 OPEN A 3 NONE", "8 ALIGHT gow A", "8 CLOSE A 3",
        "END 9", "PASSENGER gow DONE 8 5 3", "CAR A 3 8 2 3", "CAR B 5 0 0 0", "PEAKS 0 0",
    ]
