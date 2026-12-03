"""Repress on hand-derived workloads: the press, the lost car, the next assignment by the policy or by the nearest
car, presses every `after` ticks, and the order with patience in the tally step."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

FAR = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=0 name=bbb from=1 to=0
"""


def _far(assign, repeat):
    spec = spec_of(starts=(0, 7, 0), policy="ROUND", ties="IDLE",
                   features={"repress": {"after": 4, "assign": assign, "repeat": repeat}})
    return run(spec, FAR)


# ROUND gives (0, UP) to A and (1, DOWN) to B, which comes down from 7. bbb's press count reaches 4 in the tally
# step of tick 3: REPRESS, and (1, DOWN) loses B, which has no work left and halts at 3 at tick 4.
START = [
    "0 CALL aaa 0 UP", "0 CALL bbb 1 DOWN", "0 ASSIGN 0 UP A", "0 ASSIGN 1 DOWN B", "0 OPEN A 0 UP",
    "0 DEPART B 7 DOWN",
    "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
    "3 REPRESS bbb 1",
    "4 HALT B 3",
]


def test_policy_gives_the_pressed_call_to_the_next_car_of_round():
    # POLICY: ROUND goes on after B, so A, moving up at 3, gets (1, DOWN). A opens at 5 with DOWN and fetches bbb.
    assert _far("POLICY", "ONCE") == START + [
        "4 ASSIGN 1 DOWN A",
        "6 OPEN A 5 DOWN", "6 ALIGHT aaa A", "6 CLOSE A 5", "6 DEPART A 5 DOWN",
        "10 OPEN A 1 DOWN", "10 BOARD bbb A", "10 CLOSE A 1", "10 DEPART A 1 DOWN",
        "11 OPEN A 0 NONE", "11 ALIGHT bbb A", "11 CLOSE A 0",
        "END 12", "PASSENGER aaa DONE 6 1 5 0", "PASSENGER bbb DONE 11 10 1 1", "CAR A 0 10 4", "CAR B 3 4 0",
    ]


def test_nearest_gives_the_pressed_call_to_the_nearest_car():
    # NEAREST: A (moving, at 3) and B (idle, at 3) are equally near, and with ties IDLE the idle B comes first. B
    # departs down at once (it kept the direction DOWN when it halted). At tick 6 A opens at 5 and B at 1 (motion,
    # car order), then the doors step closes A and lets bbb board B.
    assert _far("NEAREST", "ONCE") == START + [
        "4 ASSIGN 1 DOWN B", "4 DEPART B 3 DOWN",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 OPEN B 1 DOWN", "6 CLOSE A 5", "6 BOARD bbb B", "6 CLOSE B 1",
        "6 DEPART B 1 DOWN",
        "7 OPEN B 0 NONE", "7 ALIGHT bbb B", "7 CLOSE B 0",
        "END 8", "PASSENGER aaa DONE 6 1 5 0", "PASSENGER bbb DONE 7 6 1 1", "CAR A 5 5 2", "CAR B 0 7 2",
    ]


def test_every_presses_again_at_each_multiple():
    # EVERY with POLICY: as in the POLICY test up to tick 7, when bbb's count reaches 8 and it presses again; A,
    # moving down at 4 with no rider, loses (1, DOWN) and halts at 3. ROUND goes on after A: B gets the call.
    assert _far("POLICY", "EVERY") == START + [
        "4 ASSIGN 1 DOWN A",
        "6 OPEN A 5 DOWN", "6 ALIGHT aaa A", "6 CLOSE A 5", "6 DEPART A 5 DOWN",
        "7 REPRESS bbb 1",
        "8 HALT A 3", "8 ASSIGN 1 DOWN B", "8 DEPART B 3 DOWN",
        "10 OPEN B 1 DOWN", "10 BOARD bbb B", "10 CLOSE B 1", "10 DEPART B 1 DOWN",
        "11 OPEN B 0 NONE", "11 ALIGHT bbb B", "11 CLOSE B 0",
        "END 12", "PASSENGER aaa DONE 6 1 5 0", "PASSENGER bbb DONE 11 10 1 2", "CAR A 3 7 2", "CAR B 0 7 2",
    ]


def test_patience_comes_first_in_the_tally_step():
    # Travel 2, both cars at 7: A gets (1, DOWN). In the tally step of tick 3, ccc (patience 4) gives up first and
    # does not press; ddd, whose count is 4 too, presses, and the call loses A. A halts at 5 at tick 4 and, as the
    # nearest car, gets the pressed call again.
    spec = spec_of(travel=2, starts=(7, 7, 7), features={
        "patience": {"limit": 20, "counts": "ALL"}, "repress": {"after": 4, "assign": "NEAREST", "repeat": "ONCE"}})
    out = run(spec, """
        CALL at=0 name=ccc from=1 to=0 patience=4
        CALL at=0 name=ddd from=1 to=0
    """)
    assert out == [
        "0 CALL ccc 1 DOWN", "0 CALL ddd 1 DOWN", "0 ASSIGN 1 DOWN A", "0 DEPART A 7 DOWN",
        "3 GIVEUP ccc 1", "3 REPRESS ddd 1",
        "4 HALT A 5", "4 ASSIGN 1 DOWN A", "4 DEPART A 5 DOWN",
        "12 OPEN A 1 DOWN", "12 BOARD ddd A", "12 CLOSE A 1", "12 DEPART A 1 DOWN",
        "14 OPEN A 0 NONE", "14 ALIGHT ddd A", "14 CLOSE A 0",
        "END 15", "PASSENGER ccc LEFT 3 4 0 0", "PASSENGER ddd DONE 14 12 2 1", "CAR A 0 7 2", "CAR B 7 0 0",
        "GAVEUP 1",
    ]


def test_pressed_calls_are_taken_first():
    # LEAST, capacity 1, doors before assignment. (5, DOWN) goes to B, (4, UP) to A. aaa and ccc press at tick 5,
    # B halts at 5 at 6 and gets the pressed call again (A has a call), and opens there; bbb presses at 6 and A, which
    # lost (4, UP), halts at 4 at 7. In the doors step of 7 only aaa boards B (capacity 1), so (5, DOWN) loses B at
    # the close. The assignment step of 7 then takes the pressed (4, UP) first although ccc, the first passenger of
    # (5, DOWN), has the smaller waiting number: A (no call, distance 0) gets it, then B (no call) gets (5, DOWN).
    # At 9 A opens at 5 with NONE, takes the direction DOWN of ccc, who boards, and the call goes off.
    spec = spec_of(floors=7, starts=(0, 1, 0), capacity=1, policy="LEAST", assign_first=False,
                   features={"repress": {"after": 4, "assign": "POLICY", "repeat": "ONCE"}})
    out = run(spec, """
        CALL at=2 name=aaa from=5 to=0
        CALL at=2 name=ccc from=5 to=3
        CALL at=3 name=bbb from=4 to=5
    """)
    assert out == [
        "2 CALL aaa 5 DOWN", "2 CALL ccc 5 DOWN", "2 ASSIGN 5 DOWN B", "2 DEPART B 1 UP",
        "3 CALL bbb 4 UP", "3 ASSIGN 4 UP A", "3 DEPART A 0 UP",
        "5 REPRESS aaa 5", "5 REPRESS ccc 5",
        "6 HALT B 5", "6 ASSIGN 5 DOWN B", "6 OPEN B 5 DOWN", "6 REPRESS bbb 4",
        "7 HALT A 4", "7 BOARD aaa B", "7 CLOSE B 5", "7 ASSIGN 4 UP A", "7 ASSIGN 5 DOWN B", "7 OPEN A 4 UP",
        "7 DEPART B 5 DOWN",
        "8 BOARD bbb A", "8 CLOSE A 4", "8 DEPART A 4 UP",
        "9 OPEN A 5 NONE", "9 ALIGHT bbb A", "9 BOARD ccc A", "9 CLOSE A 5", "9 DEPART A 5 DOWN",
        "11 OPEN A 3 NONE", "11 ALIGHT ccc A", "11 CLOSE A 3",
        "12 OPEN B 0 NONE", "12 ALIGHT aaa B", "12 CLOSE B 0",
        "END 13", "PASSENGER aaa DONE 12 5 5 1", "PASSENGER ccc DONE 11 7 2 1", "PASSENGER bbb DONE 9 5 1 1",
        "CAR A 3 7 3", "CAR B 0 9 2",
    ]


def test_repress_smoke_and_witnesses():
    smoke(["repress"], n_specs=10, n_workloads=10)
    smoke(["repress", "balk", "patience", "service", "groups"], n_specs=10, n_workloads=10, seed=4)
    found = witnessed_changes("repress", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A hall call that a passenger pressed again", 0) >= 3, found
    assert found.get("A waiting passenger", 0) >= 12, found
