"""Priority on hand-derived workloads: the order of the calls, the nearest car, cars kept free, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def priority(floors="LOBBY", pick="POLICY", others="ANY"):
    return {"priority": {"floors": floors, "pick": pick, "others": others}}


def test_priority_call_first_and_the_car_kept_free():
    # aaa's call (1, UP) has the smaller waiting number, but the lobby call of bbb is a priority call and is
    # assigned first: NEAREST gives A (distance 0 against 5). Then (1, UP) is not a priority call, and with LAST it
    # goes to a car without a priority call: B, although A is nearer. A opens at once at 0; B departs down from 5.
    # At tick 4 A opens at 3 for bbb and B stops at 1 for its call in the opposite direction, with no work below.
    spec = spec_of(starts=(0, 5, 0), features=priority(others="LAST"))
    out = run(spec, """
        CALL at=0 name=aaa from=1 to=4
        CALL at=0 name=bbb from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 1 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 1 UP B", "0 OPEN A 0 UP",
        "0 DEPART B 5 DOWN",
        "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT bbb A", "4 OPEN B 1 UP", "4 CLOSE A 3", "4 BOARD aaa B", "4 CLOSE B 1",
        "4 DEPART B 1 UP",
        "7 OPEN B 4 NONE", "7 ALIGHT aaa B", "7 CLOSE B 4",
        "END 8", "PASSENGER aaa DONE 7 4 3", "PASSENGER bbb DONE 4 1 3", "CAR A 3 3 2", "CAR B 4 7 2",
        "PRIORITY 1",
    ]


def test_with_any_the_car_with_a_priority_call_takes_other_calls():
    # Same workload with ANY: (1, UP) goes to A, the nearest car, which then serves both calls.
    out = run(spec_of(starts=(0, 5, 0), features=priority(others="ANY")), """
        CALL at=0 name=aaa from=1 to=4
        CALL at=0 name=bbb from=0 to=3
    """)
    assert out[:5] == ["0 CALL aaa 1 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 1 UP A", "0 OPEN A 0 UP"]


def test_nearest_pick_does_not_move_the_round_turn():
    # ENDS on 8 floors: (7, DOWN) is a priority call, assigned first, to the nearest car A (at 7) whatever ROUND
    # says, and this does not count for ROUND. So (3, UP) is the first call that ROUND assigns: A; then (4, UP) goes
    # to the car after A: B. A opens at 7 with DOWN at once; it passes 4 (B's call) and 3 (its call in the opposite
    # direction, with work below), opens at 2 for aaa with UP, the direction in which it has work, and comes back to
    # 3.
    spec = spec_of(starts=(7, 0, 0), policy="ROUND", features=priority(floors="ENDS", pick="NEAREST"))
    out = run(spec, """
        CALL at=0 name=aaa from=7 to=2
        CALL at=0 name=bbb from=3 to=5
        CALL at=0 name=ccc from=4 to=6
    """)
    assert out == [
        "0 CALL aaa 7 DOWN", "0 CALL bbb 3 UP", "0 CALL ccc 4 UP",
        "0 ASSIGN 7 DOWN A", "0 ASSIGN 3 UP A", "0 ASSIGN 4 UP B", "0 OPEN A 7 DOWN", "0 DEPART B 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 7", "1 DEPART A 7 DOWN",
        "4 OPEN B 4 UP", "4 BOARD ccc B", "4 CLOSE B 4", "4 DEPART B 4 UP",
        "6 OPEN A 2 UP", "6 ALIGHT aaa A", "6 OPEN B 6 NONE", "6 ALIGHT ccc B", "6 CLOSE A 2", "6 CLOSE B 6",
        "6 DEPART A 2 UP",
        "7 OPEN A 3 UP", "7 BOARD bbb A", "7 CLOSE A 3", "7 DEPART A 3 UP",
        "9 OPEN A 5 NONE", "9 ALIGHT bbb A", "9 CLOSE A 5",
        "END 10", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 9 7 2", "PASSENGER ccc DONE 6 4 2",
        "CAR A 5 8 4", "CAR B 6 6 2", "PRIORITY 1",
    ]


def test_round_without_priority_gives_the_calls_in_waiting_order():
    # Without the nearest rule, ROUND assigns (7, DOWN) first (it is still a priority call) to A, then (3, UP) to B
    # and (4, UP) to A.
    spec = spec_of(starts=(7, 0, 0), policy="ROUND", features=priority(floors="ENDS", pick="POLICY"))
    out = run(spec, """
        CALL at=0 name=aaa from=7 to=2
        CALL at=0 name=bbb from=3 to=5
        CALL at=0 name=ccc from=4 to=6
    """)
    assert out[3:6] == ["0 ASSIGN 7 DOWN A", "0 ASSIGN 3 UP B", "0 ASSIGN 4 UP A"]


def test_lobby_only_does_not_put_the_top_floor_first():
    # With LOBBY, (7, DOWN) is not a priority call, so with LAST and NEAREST, the lobby call goes first to A (at 0)
    # and (7, DOWN), the older call, goes to B at 7 anyway; with ENDS it goes first.
    spec = spec_of(starts=(0, 7, 0), features=priority(floors="LOBBY", others="LAST"))
    out = run(spec, """
        CALL at=0 name=aaa from=7 to=2
        CALL at=0 name=bbb from=0 to=5
    """)
    assert out[2:4] == ["0 ASSIGN 0 UP A", "0 ASSIGN 7 DOWN B"]
    out = run(spec_of(starts=(0, 7, 0), features=priority(floors="ENDS", others="LAST")), """
        CALL at=0 name=aaa from=7 to=2
        CALL at=0 name=bbb from=0 to=5
    """)
    assert out[2:4] == ["0 ASSIGN 7 DOWN B", "0 ASSIGN 0 UP A"]


def test_priority_smoke_and_witnesses():
    smoke(["priority"], n_specs=10, n_workloads=10)
    smoke(["priority", "patience", "service", "weights"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("priority", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 15, found
