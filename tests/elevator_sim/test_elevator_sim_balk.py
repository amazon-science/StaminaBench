"""Balk on hand-derived workloads: SAME and ALL, a group counted with its companions, and a rider whom a car going
out of service lets out at a crowded floor."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

MIXED = """
    CALL at=0 name=aaa from=4 to=6
    CALL at=0 name=bbb from=4 to=1
    CALL at=0 name=ccc from=4 to=7
    CALL at=0 name=ddd from=4 to=5
"""


def test_same_counts_only_the_passengers_in_its_direction():
    # Limit 2, SAME. ccc finds aaa (UP) and bbb (DOWN) at 4: one in its direction, it waits. ddd finds aaa and ccc
    # going UP and balks right after its CALL event. Both calls of 4 go to A (equally near, car order). A opens at 4
    # with UP (both calls are its calls), takes aaa and ccc, and (4, DOWN) loses A at the close and gets it again at
    # 5. A opens at 6 with UP (ccc goes to 7), at 7 with DOWN, and comes back down for bbb.
    out = run(spec_of(features={"balk": {"limit": 2, "count": "SAME"}}), MIXED)
    assert out == [
        "0 CALL aaa 4 UP", "0 CALL bbb 4 DOWN", "0 CALL ccc 4 UP", "0 CALL ddd 4 UP", "0 BALK ddd 4",
        "0 ASSIGN 4 UP A", "0 ASSIGN 4 DOWN A", "0 DEPART A 0 UP",
        "4 OPEN A 4 UP", "4 BOARD aaa A", "4 BOARD ccc A", "4 CLOSE A 4", "4 DEPART A 4 UP",
        "5 ASSIGN 4 DOWN A",
        "6 OPEN A 6 UP", "6 ALIGHT aaa A", "6 CLOSE A 6", "6 DEPART A 6 UP",
        "7 OPEN A 7 DOWN", "7 ALIGHT ccc A", "7 CLOSE A 7", "7 DEPART A 7 DOWN",
        "10 OPEN A 4 DOWN", "10 BOARD bbb A", "10 CLOSE A 4", "10 DEPART A 4 DOWN",
        "13 OPEN A 1 NONE", "13 ALIGHT bbb A", "13 CLOSE A 1",
        "END 14", "PASSENGER aaa DONE 6 4 2", "PASSENGER bbb DONE 13 10 3", "PASSENGER ccc DONE 7 4 3",
        "PASSENGER ddd LEFT 0 0 0", "CAR A 1 13 5", "CAR B 0 0 0", "BALKED 1",
    ]


def test_all_counts_the_passengers_of_both_directions():
    # Limit 2, ALL: ccc finds aaa and bbb and balks; ddd finds aaa and bbb too (ccc has left) and balks.
    out = run(spec_of(features={"balk": {"limit": 2, "count": "ALL"}}), MIXED)
    assert out == [
        "0 CALL aaa 4 UP", "0 CALL bbb 4 DOWN", "0 CALL ccc 4 UP", "0 BALK ccc 4", "0 CALL ddd 4 UP", "0 BALK ddd 4",
        "0 ASSIGN 4 UP A", "0 ASSIGN 4 DOWN A", "0 DEPART A 0 UP",
        "4 OPEN A 4 UP", "4 BOARD aaa A", "4 CLOSE A 4", "4 DEPART A 4 UP",
        "5 ASSIGN 4 DOWN A",
        "6 OPEN A 6 DOWN", "6 ALIGHT aaa A", "6 CLOSE A 6", "6 DEPART A 6 DOWN",
        "8 OPEN A 4 DOWN", "8 BOARD bbb A", "8 CLOSE A 4", "8 DEPART A 4 DOWN",
        "11 OPEN A 1 NONE", "11 ALIGHT bbb A", "11 CLOSE A 1",
        "END 12", "PASSENGER aaa DONE 6 4 2", "PASSENGER bbb DONE 11 8 3", "PASSENGER ccc LEFT 0 0 0",
        "PASSENGER ddd LEFT 0 0 0", "CAR A 1 11 4", "CAR B 0 0 0", "BALKED 2",
    ]


def test_a_group_counts_with_its_companions():
    # Limit 3: aaa is a group of 3, so bbb finds 3 passengers waiting and balks. people of A: 3.
    out = run(spec_of(features={"groups": {"mode": "SKIP"}, "balk": {"limit": 3, "count": "SAME"}}), """
        CALL at=0 name=aaa from=0 to=3 group=3
        CALL at=0 name=bbb from=0 to=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 BALK bbb 0", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3",
        "END 5", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb LEFT 0 0 0", "CAR A 3 3 2 3", "CAR B 0 0 0 0",
        "BALKED 1",
    ]


def test_a_rider_let_out_at_a_crowded_floor_balks():
    # Service NOW, limit 2, SAME. A carries rrr; xxx and yyy wait at 2 going UP (yyy found one passenger and
    # waited). SERVICE at 2: (2, UP) loses A and goes to B; A, moving, stops at 2 at tick 3 and opens with NONE;
    # rrr alights, begins to wait at 2 and finds xxx and yyy in its direction: it balks right after its CALL. A
    # closes and goes out; it comes back at 6. B comes down from 7 for its call in the opposite direction.
    spec = spec_of(starts=(0, 7, 0), features={"balk": {"limit": 2, "count": "SAME"}, "service": {"mode": "NOW"}})
    out = run(spec, """
        CALL at=0 name=rrr from=0 to=5
        CALL at=1 name=xxx from=2 to=6
        CALL at=1 name=yyy from=2 to=6
        SERVICE at=2 car=A ticks=3
    """)
    assert out == [
        "0 CALL rrr 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL xxx 2 UP", "1 CALL yyy 2 UP", "1 ASSIGN 2 UP A", "1 BOARD rrr A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 SERVICE A", "2 ASSIGN 2 UP B", "2 DEPART B 7 DOWN",
        "3 OPEN A 2 NONE", "3 ALIGHT rrr A", "3 CALL rrr 2 UP", "3 BALK rrr 2", "3 CLOSE A 2", "3 OUT A 2",
        "6 BACK A",
        "7 OPEN B 2 UP", "7 BOARD xxx B", "7 BOARD yyy B", "7 CLOSE B 2", "7 DEPART B 2 UP",
        "11 OPEN B 6 NONE", "11 ALIGHT xxx B", "11 ALIGHT yyy B", "11 CLOSE B 6",
        "END 12", "PASSENGER rrr LEFT 3 1 2", "PASSENGER xxx DONE 11 6 4", "PASSENGER yyy DONE 11 6 4",
        "CAR A 2 2 2 3", "CAR B 6 9 2 0", "BALKED 1",
    ]


def test_a_passenger_who_pressed_again_balks_on_a_new_wait():
    # Repress (after 4, NEAREST, ONCE), balk (limit 2, SAME), service NOW, both cars at 7. rrr presses at tick 3,
    # A halts at 3 and gets (0, UP) again as the nearest car, and carries rrr up. At 8 xxx and yyy begin to wait at
    # 2 and SERVICE takes A, so (2, UP) goes to B. A stops at 2 at tick 9, rrr alights, begins to wait at 2 and balks
    # (its presses stay 1). xxx and yyy press at 11; B loses the call and halts at 3, A comes back at 12 and, at
    # distance 0, gets the pressed call and opens at once.
    spec = spec_of(starts=(7, 7, 7), features={
        "balk": {"limit": 2, "count": "SAME"}, "repress": {"after": 4, "assign": "NEAREST", "repeat": "ONCE"},
        "service": {"mode": "NOW"}})
    out = run(spec, """
        CALL at=0 name=rrr from=0 to=6
        CALL at=8 name=xxx from=2 to=5
        CALL at=8 name=yyy from=2 to=5
        SERVICE at=8 car=A ticks=3
    """)
    assert out == [
        "0 CALL rrr 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "3 REPRESS rrr 0",
        "4 HALT A 3", "4 ASSIGN 0 UP A", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD rrr A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "8 CALL xxx 2 UP", "8 CALL yyy 2 UP", "8 SERVICE A", "8 ASSIGN 2 UP B", "8 DEPART B 7 DOWN",
        "9 OPEN A 2 NONE", "9 ALIGHT rrr A", "9 CALL rrr 2 UP", "9 BALK rrr 2", "9 CLOSE A 2", "9 OUT A 2",
        "11 REPRESS xxx 2", "11 REPRESS yyy 2",
        "12 HALT B 3", "12 BACK A", "12 ASSIGN 2 UP A", "12 OPEN A 2 UP",
        "13 BOARD xxx A", "13 BOARD yyy A", "13 CLOSE A 2", "13 DEPART A 2 UP",
        "16 OPEN A 5 NONE", "16 ALIGHT xxx A", "16 ALIGHT yyy A", "16 CLOSE A 5",
        "END 17", "PASSENGER rrr LEFT 9 7 2 1", "PASSENGER xxx DONE 16 5 3 1", "PASSENGER yyy DONE 16 5 3 1",
        "CAR A 5 12 4 3", "CAR B 3 4 0 0", "BALKED 1",
    ]


def test_balk_smoke_and_witnesses():
    smoke(["balk"], n_specs=10, n_workloads=10)
    smoke(["balk", "groups", "service", "patience", "repress"], n_specs=10, n_workloads=10, seed=3)
    found = witnessed_changes("balk", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A passenger who begins to wait at a floor", 0) >= 6, found
    assert found.get("A passenger", 0) >= 6, found
