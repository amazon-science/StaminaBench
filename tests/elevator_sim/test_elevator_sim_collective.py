"""Collective on hand-derived workloads: coming cars and idle cars in the order of `first`, open cars by `open`, the
field <coming>, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def collective(first="COMING", opened="OTHER"):
    return {"collective": {"first": first, "open": opened}}


def _first_run(first):
    spec = spec_of(starts=(0, 5, 0), policy="COLLECTIVE", features=collective(first=first))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=2 name=bbb from=4 to=7
    """)


def test_coming_car_first():
    # At tick 0 both cars are idle (the second group with COMING first) and A is nearer: A gets (0, UP). At tick 2
    # A is MOVING UP with floor 1, below the UP call of floor 4: it is coming toward the call, the first group, so it
    # gets the call although the idle B is nearer (1 floor against 3). <coming> of A counts that ASSIGN event.
    assert _first_run("COMING") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 4 UP", "2 ASSIGN 4 UP A",
        "5 OPEN A 4 UP", "5 BOARD bbb A", "5 CLOSE A 4", "5 DEPART A 4 UP",
        "7 OPEN A 6 UP", "7 ALIGHT aaa A", "7 CLOSE A 6", "7 DEPART A 6 UP",
        "8 OPEN A 7 NONE", "8 ALIGHT bbb A", "8 CLOSE A 7",
        "END 9", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 8 3 3", "CAR A 7 7 4 1", "CAR B 5 0 0 0",
    ]


def test_idle_cars_first():
    # With IDLE first, the idle B is in the first group and gets (4, UP). B departs down, and at 4 it stops for its
    # call in the opposite direction, as it has no work below. A passes 4 at tick 5.
    assert _first_run("IDLE") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 4 UP", "2 ASSIGN 4 UP B", "2 DEPART B 5 DOWN",
        "3 OPEN B 4 UP", "3 BOARD bbb B", "3 CLOSE B 4", "3 DEPART B 4 UP",
        "6 OPEN B 7 NONE", "6 ALIGHT bbb B", "6 CLOSE B 7",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "END 8", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 6 1 3", "CAR A 6 6 2 0", "CAR B 7 4 2 0",
    ]


def _open_run(opened):
    spec = spec_of(starts=(1, 3, 0), dwell=2, policy="COLLECTIVE", features=collective(opened=opened))
    return run(spec, """
        CALL at=0 name=aaa from=1 to=6
        CALL at=1 name=bbb from=4 to=7
    """)


def test_open_car_counts_as_coming():
    # D = 2. At tick 1 A is OPEN at 1 with the direction UP (the assignment step comes before the doors step, so aaa
    # has not boarded yet). With open COMING it is coming toward (4, UP), so it gets the call before the idle B.
    assert _open_run("COMING") == [
        "0 CALL aaa 1 UP", "0 ASSIGN 1 UP A", "0 OPEN A 1 UP",
        "1 CALL bbb 4 UP", "1 ASSIGN 4 UP A", "1 BOARD aaa A",
        "2 CLOSE A 1", "2 DEPART A 1 UP",
        "5 OPEN A 4 UP", "5 BOARD bbb A",
        "6 CLOSE A 4", "6 DEPART A 4 UP",
        "8 OPEN A 6 UP", "8 ALIGHT aaa A",
        "9 CLOSE A 6", "9 DEPART A 6 UP",
        "10 OPEN A 7 NONE", "10 ALIGHT bbb A",
        "11 CLOSE A 7",
        "END 12", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 10 4 5", "CAR A 7 6 4 1", "CAR B 3 0 0 0",
    ]


def test_open_car_is_another_car():
    # With open OTHER the open A is in the last group, so the idle B gets (4, UP), departs at tick 1 and opens at 4
    # at tick 2, in the motion step, before A closes in the doors step.
    assert _open_run("OTHER") == [
        "0 CALL aaa 1 UP", "0 ASSIGN 1 UP A", "0 OPEN A 1 UP",
        "1 CALL bbb 4 UP", "1 ASSIGN 4 UP B", "1 BOARD aaa A", "1 DEPART B 3 UP",
        "2 OPEN B 4 UP", "2 CLOSE A 1", "2 BOARD bbb B", "2 DEPART A 1 UP",
        "3 CLOSE B 4", "3 DEPART B 4 UP",
        "6 OPEN B 7 NONE", "6 ALIGHT bbb B",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE B 7",
        "8 CLOSE A 6",
        "END 9", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 6 1 4", "CAR A 6 5 2 0", "CAR B 7 4 2 0",
    ]


def test_coming_field_counts_under_another_policy():
    # NEAREST is in force: at tick 2 A (floor 1, moving UP) is nearer than B (floor 5) to (3, UP) and gets it; it is
    # coming toward the call, so <coming> of A is 1 although COLLECTIVE is not the policy.
    spec = spec_of(starts=(0, 5, 0), policy="NEAREST", features=collective())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=2 name=bbb from=3 to=7
    """)
    assert out[-2:] == ["CAR A 7 7 4 1", "CAR B 5 0 0 0"]
    assert "2 ASSIGN 3 UP A" in out


def test_collective_smoke_and_witnesses():
    smoke(["collective"], n_specs=10, n_workloads=10)
    smoke(["collective", "doortime", "breakdowns", "sleep", "zones", "service"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("collective", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
