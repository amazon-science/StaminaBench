"""Call age on hand-derived workloads: URGENT, the check right after, idle cars, the meeting with Priority, smoke and
witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def callage(limit=5, move="ANY"):
    return {"callage": {"limit": limit, "move": move}}


def _far_call(move):
    # Travel 2: A takes aaa's call at 7 and departs up at tick 0; it is at 2 from tick 4 on.
    return run(spec_of(travel=2, features=callage(5, move)), "CALL at=0 name=aaa from=7 to=6")


def test_urgent_and_the_check_with_any_idle_car():
    # aaa's age is 1 after the tally step of tick 0 and reaches 5 at tick 4: URGENT. In the assignment step of tick
    # 5, its car A is moving, and B is idle: with ANY, the call goes to B (NEAREST among [B]). A, with no work left,
    # halts at 3 at tick 6. B departs at 5, reaches 7 at tick 19 and boards aaa in the doors step of that tick.
    assert _far_call("ANY") == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN A", "0 DEPART A 0 UP",
        "4 URGENT 7 DOWN",
        "5 REASSIGN 7 DOWN A B", "5 ASSIGN 7 DOWN B", "5 DEPART B 0 UP",
        "6 HALT A 3",
        "19 OPEN B 7 DOWN", "19 BOARD aaa B", "19 CLOSE B 7", "19 DEPART B 7 DOWN",
        "21 OPEN B 6 NONE", "21 ALIGHT aaa B", "21 CLOSE B 6",
        "END 22", "PASSENGER aaa DONE 21 19 2", "CAR A 3 3 0", "CAR B 6 8 2", "URGENT_CALLS 1 1",
    ]


def test_nearer_keeps_the_call_when_the_idle_car_is_farther():
    # With NEARER, B at 0 (distance 7) is not nearer than A at 2 (distance 5): A keeps the call and the check is not
    # made again.
    assert _far_call("NEARER") == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN A", "0 DEPART A 0 UP",
        "4 URGENT 7 DOWN",
        "14 OPEN A 7 DOWN", "14 BOARD aaa A", "14 CLOSE A 7", "14 DEPART A 7 DOWN",
        "16 OPEN A 6 NONE", "16 ALIGHT aaa A", "16 CLOSE A 6",
        "END 17", "PASSENGER aaa DONE 16 14 2", "CAR A 6 8 2", "CAR B 0 0 0", "URGENT_CALLS 1 0",
    ]


def test_nearer_idle_car_by_round_moves_the_turn():
    # ROUND gives (7, DOWN) to A at 0 although B waits at 6. URGENT at 4; at tick 5 B (distance 1) is nearer than A
    # (at 2, distance 5) and idle: ROUND among [B] gives B and counts, so bbb's new lobby call, assigned after the
    # check, goes to the car after B: A. bbb's own call becomes urgent at tick 9 (it began to wait at 5); at tick 10
    # the only idle car, B at 6, is not nearer than A at 1, so A keeps it.
    spec = spec_of(starts=(0, 6, 0), travel=2, policy="ROUND", features=callage(5, "NEARER"))
    out = run(spec, """
        CALL at=0 name=aaa from=7 to=6
        CALL at=5 name=bbb from=0 to=1
    """)
    assert out == [
        "0 CALL aaa 7 DOWN", "0 ASSIGN 7 DOWN A", "0 DEPART A 0 UP",
        "4 URGENT 7 DOWN",
        "5 CALL bbb 0 UP", "5 REASSIGN 7 DOWN A B", "5 ASSIGN 7 DOWN B", "5 ASSIGN 0 UP A", "5 DEPART B 6 UP",
        "6 HALT A 3", "6 DEPART A 3 DOWN",
        "7 OPEN B 7 DOWN", "7 BOARD aaa B", "7 CLOSE B 7", "7 DEPART B 7 DOWN",
        "9 OPEN B 6 NONE", "9 ALIGHT aaa B", "9 CLOSE B 6", "9 URGENT 0 UP",
        "12 OPEN A 0 UP", "12 BOARD bbb A", "12 CLOSE A 0", "12 DEPART A 0 UP",
        "14 OPEN A 1 NONE", "14 ALIGHT bbb A", "14 CLOSE A 1",
        "END 15", "PASSENGER aaa DONE 9 7 2", "PASSENGER bbb DONE 14 7 2", "CAR A 1 7 2", "CAR B 6 2 2",
        "URGENT_CALLS 2 1",
    ]


def test_urgent_call_goes_before_a_priority_call():
    # Capacity 1, keep off, doors before assignment. A takes (5, UP) at tick 0 and opens there at 5; ccc boards, and
    # the call, still on for ddd, loses A when A closes. ddd's age is 5 (tally steps 0 to 4): the call is urgent. In
    # the same step eee's lobby call is new. Priority puts the lobby call first, but urgent calls go before all
    # others: (5, UP) gets B by ROUND (both cars idle, after A), and (0, UP) gets A. eee's call becomes urgent at 9;
    # at 10 its car A is moving and B has just closed at 5: idle, so the call goes to B (ROUND among [B]). A halts at
    # 3.
    spec = spec_of(capacity=1, policy="ROUND", assign_first=False,
                   features={"priority": {"floors": "LOBBY", "pick": "POLICY", "others": "ANY"}, **callage(5)})
    out = run(spec, """
        CALL at=0 name=ccc from=5 to=7
        CALL at=0 name=ddd from=5 to=6
        CALL at=5 name=eee from=0 to=2
    """)
    assert out == [
        "0 CALL ccc 5 UP", "0 CALL ddd 5 UP", "0 ASSIGN 5 UP A", "0 DEPART A 0 UP",
        "4 URGENT 5 UP",
        "5 OPEN A 5 UP", "5 CALL eee 0 UP", "5 BOARD ccc A", "5 CLOSE A 5", "5 ASSIGN 5 UP B", "5 ASSIGN 0 UP A",
        "5 DEPART A 5 UP", "5 DEPART B 0 UP",
        "7 OPEN A 7 DOWN", "7 ALIGHT ccc A", "7 CLOSE A 7", "7 DEPART A 7 DOWN",
        "9 URGENT 0 UP",
        "10 OPEN B 5 UP", "10 BOARD ddd B", "10 CLOSE B 5", "10 REASSIGN 0 UP A B", "10 ASSIGN 0 UP B",
        "10 DEPART B 5 UP",
        "11 HALT A 3", "11 OPEN B 6 DOWN", "11 ALIGHT ddd B", "11 CLOSE B 6", "11 DEPART B 6 DOWN",
        "17 OPEN B 0 UP", "17 BOARD eee B", "17 CLOSE B 0", "17 DEPART B 0 UP",
        "19 OPEN B 2 NONE", "19 ALIGHT eee B", "19 CLOSE B 2",
        "END 20", "PASSENGER ccc DONE 7 5 2", "PASSENGER ddd DONE 11 10 1", "PASSENGER eee DONE 19 12 2",
        "CAR A 3 11 2", "CAR B 2 14 4", "PRIORITY 2", "URGENT_CALLS 2 1",
    ]


def _service_run(features):
    # Three cars, travel 2. aaa's call (6, UP) goes to A at 1 (distance 5 against 6 and 6); bbb's lobby call goes to
    # B (distance 0, before C by car order), which opens at 0, takes bbb at tick 1 and departs up: it is at 2 from
    # tick 5 to tick 6. A departs up at 0 and is at 4 at tick 6.
    spec = spec_of(cars=3, starts=(1, 0, 0), travel=2,
                   features={"service": {"mode": "EMPTY"}, **features})
    return run(spec, """
        CALL at=0 name=aaa from=6 to=7
        CALL at=0 name=bbb from=0 to=5
        SERVICE at=6 car=A ticks=3
    """)


def test_urgent_call_with_no_car_prefers_an_idle_car():
    # (6, UP) becomes urgent at tick 4. At tick 5, with NEARER, the only idle car, C at 0 (distance 6), is not nearer
    # than A at 3 (distance 3): A keeps it. At tick 6 SERVICE takes the call from A, which cannot take calls any
    # more. In the assignment step the call has no car and is urgent: of B (moving, at 2) and C (idle, at 0), NEAREST
    # picks only among the idle cars: C. Without Call age, NEAREST gives it to B, the nearer car.
    out = _service_run(callage(5, "NEARER"))
    assert out[out.index("4 URGENT 6 UP"):out.index("6 ASSIGN 6 UP C") + 1] == [
        "4 URGENT 6 UP", "6 SERVICE A", "6 ASSIGN 6 UP C"]
    assert "6 ASSIGN 6 UP B" in _service_run({})


def test_callage_smoke_and_witnesses():
    smoke(["callage"], n_specs=10, n_workloads=10)
    smoke(["callage", "reassign", "priority", "patience", "service", "weights"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("callage", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
