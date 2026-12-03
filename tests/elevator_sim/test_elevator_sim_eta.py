"""ETA on hand-derived workloads: the start of a moving and an open car, the three cases of L and K, the modes of
`way` and `count`, the field <eta>, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def eta(way="SAME", count="STOPS"):
    return {"eta": {"way": way, "count": count}}


def test_moving_car_turns_before_a_call_behind_it():
    # T = 1, D = 1. At tick 2 A has departed from 0 and reached 1 (x = 1), moving UP with 1 tick left to floor 2: its
    # start floor is 2 and S = 1. The call (0, UP) is behind its start floor, so case 3: its turn floor is its stop 5
    # (aaa's destination), L = (5 - 2) + (5 - 0) = 8, and K counts the stop 5: ETA = 1 + 8 + 1 = 10. B, idle at 6
    # with no direction, has ETA 6 (case 1), so B gets the call although A is nearer. The field <eta> sums the ETAs
    # at the ASSIGN events: A got (0, UP) at tick 0 with ETA 0, B got the call at tick 2 with ETA 6.
    spec = spec_of(starts=(0, 6, 0), policy="ETA", features=eta())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=2 name=bbb from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 0 UP", "2 ASSIGN 0 UP B", "2 DEPART B 6 DOWN",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 CLOSE A 5",
        "8 OPEN B 0 UP", "8 BOARD bbb B", "8 CLOSE B 0", "8 DEPART B 0 UP",
        "11 OPEN B 3 NONE", "11 ALIGHT bbb B", "11 CLOSE B 3",
        "END 12", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 11 6 3", "CAR A 5 5 2 0", "CAR B 3 9 2 6",
    ]


def _way_run(way):
    spec = spec_of(starts=(0, 7, 0), policy="ETA", features=eta(way=way))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=4
        CALL at=2 name=bbb from=3 to=1
    """)


def test_way_same_sends_a_call_of_the_other_direction_round_the_turn():
    # At tick 2 A is at x = 1 moving UP, start floor 2, S = 1. The call (3, DOWN) is ahead but not in A's direction:
    # with SAME it is case 3, turn floor 4 (its stop, beyond f = 3), L = (4 - 2) + (4 - 3) = 3, K = 1 (the stop 4):
    # ETA 5. B idle at 7: ETA 4, so B gets it. A passes 3 at tick 4 (not its call) and opens at 4 at tick 5.
    assert _way_run("SAME") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 3 DOWN", "2 ASSIGN 3 DOWN B", "2 DEPART B 7 DOWN",
        "5 OPEN A 4 NONE", "5 ALIGHT aaa A", "5 CLOSE A 4",
        "6 OPEN B 3 DOWN", "6 BOARD bbb B", "6 CLOSE B 3", "6 DEPART B 3 DOWN",
        "8 OPEN B 1 NONE", "8 ALIGHT bbb B", "8 CLOSE B 1",
        "END 9", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 8 4 2", "CAR A 4 4 2 0", "CAR B 1 6 2 4",
    ]


def test_way_any_counts_a_call_ahead_as_on_the_way():
    # With ANY the call (3, DOWN) is on A's way: L = 3 - 2 = 1, no stop strictly between 1 and 3, ETA 1 + 1 = 2 < 4.
    # A gets it (the ETA at the ASSIGN event, with the call now A's, is still 2). A goes on past 3 at tick 4 (work
    # beyond, so reason 3 does not hold), opens at 4 with DOWN (work below), and comes back to 3 at tick 6.
    assert _way_run("ANY") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 3 DOWN", "2 ASSIGN 3 DOWN A",
        "5 OPEN A 4 DOWN", "5 ALIGHT aaa A", "5 CLOSE A 4", "5 DEPART A 4 DOWN",
        "6 OPEN A 3 DOWN", "6 BOARD bbb A", "6 CLOSE A 3", "6 DEPART A 3 DOWN",
        "8 OPEN A 1 NONE", "8 ALIGHT bbb A", "8 CLOSE A 1",
        "END 9", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 8 4 2", "CAR A 1 7 4 2", "CAR B 7 0 0 0",
    ]


def _count_run(count):
    spec = spec_of(starts=(0, 0, 0), dwell=2, policy="ETA", features=eta(count=count))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=6
        CALL at=3 name=bbb from=2 to=3
        CALL at=3 name=ccc from=4 to=7
    """)


def test_count_stops_counts_a_call_assigned_earlier_in_the_step():
    # T = 1, D = 2. At tick 3 A is at x = 1 moving UP, start floor 2, S = 1. (2, UP) comes first: on the way, L = 0,
    # ETA 1 against 2 for B (idle at 0), so A. Then (4, UP): on the way, L = 2, and with STOPS K counts the stop 2
    # of the call assigned just before: ETA 1 + 2 + 2 = 5 > 4 for B, so B gets it.
    assert _count_run("STOPS") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A",
        "2 CLOSE A 0", "2 DEPART A 0 UP",
        "3 CALL bbb 2 UP", "3 CALL ccc 4 UP", "3 ASSIGN 2 UP A", "3 ASSIGN 4 UP B", "3 DEPART B 0 UP",
        "4 OPEN A 2 UP", "4 BOARD bbb A",
        "5 CLOSE A 2", "5 DEPART A 2 UP",
        "6 OPEN A 3 UP", "6 ALIGHT bbb A",
        "7 OPEN B 4 UP", "7 CLOSE A 3", "7 BOARD ccc B", "7 DEPART A 3 UP",
        "8 CLOSE B 4", "8 DEPART B 4 UP",
        "10 OPEN A 6 NONE", "10 ALIGHT aaa A",
        "11 OPEN B 7 NONE", "11 ALIGHT ccc B", "11 CLOSE A 6",
        "12 CLOSE B 7",
        "END 13", "PASSENGER aaa DONE 10 1 9", "PASSENGER bbb DONE 6 1 2", "PASSENGER ccc DONE 11 4 4",
        "CAR A 6 6 4 1", "CAR B 7 7 2 4",
    ]


def test_count_riders_ignores_calls_on_the_way():
    # With RIDERS, K for (4, UP) counts only the riders whose destination lies strictly between 1 and 4: aaa goes
    # to 6, so K = 0 and the ETA is 3 < 4: A gets both calls. <eta> of A: 0 + 1 + 3.
    assert _count_run("RIDERS") == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A",
        "2 CLOSE A 0", "2 DEPART A 0 UP",
        "3 CALL bbb 2 UP", "3 CALL ccc 4 UP", "3 ASSIGN 2 UP A", "3 ASSIGN 4 UP A",
        "4 OPEN A 2 UP", "4 BOARD bbb A",
        "5 CLOSE A 2", "5 DEPART A 2 UP",
        "6 OPEN A 3 UP", "6 ALIGHT bbb A",
        "7 CLOSE A 3", "7 DEPART A 3 UP",
        "8 OPEN A 4 UP", "8 BOARD ccc A",
        "9 CLOSE A 4", "9 DEPART A 4 UP",
        "11 OPEN A 6 UP", "11 ALIGHT aaa A",
        "12 CLOSE A 6", "12 DEPART A 6 UP",
        "13 OPEN A 7 NONE", "13 ALIGHT ccc A",
        "14 CLOSE A 7",
        "END 15", "PASSENGER aaa DONE 11 1 10", "PASSENGER bbb DONE 6 1 2", "PASSENGER ccc DONE 13 5 5",
        "CAR A 7 7 6 4", "CAR B 0 0 0 0",
    ]


def test_open_car_counts_its_open_ticks():
    # D = 3. A opens at 2 at tick 0 and has 2 open ticks left after the doors step of tick 1. At tick 2 bbb puts on
    # (2, UP) again: A is OPEN with the direction UP, so the call is on its way with L = 0 and its ETA is S = 2,
    # against 1 for B, idle at 3. B gets the call, but bbb boards A in the doors step of the same tick, the call goes
    # off and B loses it.
    spec = spec_of(starts=(2, 3, 0), dwell=3, policy="ETA", features=eta())
    out = run(spec, """
        CALL at=0 name=aaa from=2 to=5
        CALL at=2 name=bbb from=2 to=6
    """)
    assert out == [
        "0 CALL aaa 2 UP", "0 ASSIGN 2 UP A", "0 OPEN A 2 UP",
        "1 BOARD aaa A",
        "2 CALL bbb 2 UP", "2 ASSIGN 2 UP B", "2 BOARD bbb A",
        "3 CLOSE A 2", "3 DEPART A 2 UP",
        "6 OPEN A 5 UP", "6 ALIGHT aaa A",
        "8 CLOSE A 5", "8 DEPART A 5 UP",
        "9 OPEN A 6 NONE", "9 ALIGHT bbb A",
        "11 CLOSE A 6",
        "END 12", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 9 0 7", "CAR A 6 4 3 0", "CAR B 3 0 0 1",
    ]


def test_eta_field_after_parking_ends():
    # NEAREST is in force. B parks at the tally step of tick 1 and departs toward the lobby at tick 2. At tick 3 it
    # is at x = 3 moving DOWN (start floor 2, S = 1) and gets (2, UP), the nearer car. The call ends its parking, so
    # at the ASSIGN event its stops are {2}: case 3 with the turn floor 2, L = 0, K = 0, and its ETA is 1 (with the
    # lobby still a stop it would be 1 + 4 + 1 = 6). The run ends at tick 10, before B could park again.
    spec = spec_of(starts=(0, 4, 0), features={"parking": {"after": 2, "floors": "LOBBY", "arrive": "HALT"},
                                               **eta()})
    out = run(spec, "CALL at=3 name=aaa from=2 to=7")
    assert out == [
        "1 PARK B 0", "2 DEPART B 4 DOWN",
        "3 CALL aaa 2 UP", "3 ASSIGN 2 UP B",
        "4 OPEN B 2 UP", "4 BOARD aaa B", "4 CLOSE B 2", "4 DEPART B 2 UP",
        "9 OPEN B 7 NONE", "9 ALIGHT aaa B", "9 CLOSE B 7",
        "END 10", "PASSENGER aaa DONE 9 1 5", "CAR A 0 0 0 0 0", "CAR B 7 7 2 1 1",
    ]


def test_eta_smoke_and_witnesses():
    smoke(["eta"], n_specs=10, n_workloads=10)
    smoke(["eta", "doortime", "breakdowns", "accel", "parking", "groups", "service"], n_specs=8, n_workloads=10,
          seed=1)
    found = witnessed_changes("eta", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 15, found
