"""Fewest stops on hand-derived workloads: the policy STOPS with the three counts of stops, calls assigned earlier in
the same step, and the stop sum of the CAR lines."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def stops_spec(count, **core):
    return spec_of(policy="STOPS", features={"stopsrule": {"count": count}}, **core)


TWO_CALLS = """
    CALL at=0 name=aaa from=0 to=5
    CALL at=1 name=bbb from=3 to=7
"""


def test_the_car_with_fewer_stops_gets_the_call():
    # 8 floors, A at 0, B at 7, travel 1, dwell 1. Tick 0: aaa's call 0 UP goes to A (both cars have 0 stops, A is
    # nearer); in the departure step A opens for its call of its floor, with the direction of that call. Tick 1: the
    # assignment step comes before the doors step, so A is still open at 0 with its call 0 UP: A has 1 stop, B none,
    # and the call 3 UP goes to B although A is nearer (3 against 4). Then A boards aaa and closes, A departs UP and B,
    # whose nearest stop 3 is below it, departs DOWN. B reaches 3 at 5 and stops for its call in the opposite
    # direction, as it has no work beyond; A reaches 5 at 6. Stop sums: A has 1 stop at the tally steps of ticks 0 to
    # 5 (its call of floor 0, then aaa's destination), B 1 stop at the tally steps of ticks 1 to 8.
    out = run(stops_spec("ALL", starts=(0, 7, 0)), TWO_CALLS)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 3 UP", "1 ASSIGN 3 UP B", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 DEPART B 7 DOWN",
        "5 OPEN B 3 UP", "5 BOARD bbb B", "5 CLOSE B 3", "5 DEPART B 3 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 CLOSE A 5",
        "9 OPEN B 7 NONE", "9 ALIGHT bbb B", "9 CLOSE B 7",
        "END 10", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 9 4 4", "CAR A 5 5 2 6", "CAR B 7 8 2 8",
    ]


def test_the_count_decides_whether_the_floor_of_the_car_and_of_the_call_count():
    # The same workload. OTHER: at tick 1 the stop of A is its own floor, which does not count, so both cars have 0
    # stops and the nearer car, A, gets 3 UP. WITH: A has its stop 0 and the floor 3 of the call, 2, and B only the
    # floor 3, 1: B.
    assert "1 ASSIGN 3 UP A" in run(stops_spec("OTHER", starts=(0, 7, 0)), TWO_CALLS)
    assert "1 ASSIGN 3 UP B" in run(stops_spec("WITH", starts=(0, 7, 0)), TWO_CALLS)
    # The core policy NEAREST gives it to A.
    assert "1 ASSIGN 3 UP A" in run(spec_of(starts=(0, 7, 0), features={"stopsrule": {"count": "ALL"}}), TWO_CALLS)


RIDER_TO_THE_CALL = """
    CALL at=0 name=aaa from=0 to=4
    CALL at=3 name=bbb from=4 to=0
"""


def test_with_the_floor_of_the_call_a_car_that_stops_there_anyway_loses_nothing():
    # A takes aaa at 0 (open at tick 0, boards and departs at 1) and reaches floor 2 at tick 3, moving UP with aaa
    # to 4. The call 4 DOWN of bbb: ALL: A has 1 stop (4), B at 7 none: B. WITH: A has the stops {4}, which already
    # hold the floor of the call, 1; B has {4}, 1: equal, and A is nearer (2 against 3).
    assert "3 ASSIGN 4 DOWN B" in run(stops_spec("ALL", starts=(0, 7, 0)), RIDER_TO_THE_CALL)
    out = run(stops_spec("WITH", starts=(0, 7, 0)), RIDER_TO_THE_CALL)
    # A reaches 4 at tick 5: aaa alights, A takes the direction of its call 4 DOWN, bbb boards, A goes down to 0.
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 CALL bbb 4 DOWN", "3 ASSIGN 4 DOWN A",
        "5 OPEN A 4 DOWN", "5 ALIGHT aaa A", "5 BOARD bbb A", "5 CLOSE A 4", "5 DEPART A 4 DOWN",
        "9 OPEN A 0 NONE", "9 ALIGHT bbb A", "9 CLOSE A 0",
        # A has 1 stop at the tally steps of ticks 0 to 8: its call of 0, aaa's destination 4 (with the call of 4
        # from tick 3 on, the same floor), then bbb's destination 0.
        "END 10", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 9 2 4", "CAR A 0 8 3 9", "CAR B 7 0 0 0",
    ]


def test_calls_assigned_earlier_in_the_step_count():
    # Both calls at tick 0, A at 0, B at 7. 2 UP (aaa, the first waiting number) goes to A, nearer with 0 stops each.
    # Then A has the stop 2, so 3 UP goes to B, with 0 stops, although A is nearer (3 against 4). NEAREST gives both
    # to A.
    workload = """
        CALL at=0 name=aaa from=2 to=5
        CALL at=0 name=bbb from=3 to=6
    """
    out = run(stops_spec("ALL", starts=(0, 7, 0)), workload)
    assert out[2:4] == ["0 ASSIGN 2 UP A", "0 ASSIGN 3 UP B"]
    out = run(spec_of(starts=(0, 7, 0), features={"stopsrule": {"count": "ALL"}}), workload)
    assert out[2:4] == ["0 ASSIGN 2 UP A", "0 ASSIGN 3 UP A"]


def test_the_stop_sum_counts_each_floor_once():
    # A at 0 takes aaa and bbb, both to 3. Tick 0: the calls 0 UP of both is one call, assigned to A, which opens. At
    # the tally step of tick 0, A has 1 stop (0). Tick 1: both board, A departs; tally steps of ticks 1 to 3: 1 stop
    # (3, twice a destination). A reaches 3 at tick 4 and both alight: 0 stops. The sum is 4.
    out = run(stops_spec("ALL"), """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=0 to=3
    """)
    assert out[-2:] == ["CAR A 3 3 2 4", "CAR B 0 0 0 0"]


def test_stopsrule_smoke_and_witnesses():
    smoke(["stopsrule", "patience", "service", "weights", "groups", "parking", "breakdowns"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("stopsrule", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("Under the policy `STOPS`, the number of stops of a car", 0) >= 9, found  # both other counts
