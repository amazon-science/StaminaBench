"""Idle first on hand-derived workloads: idle cars first, free cars with no stops, the two fallbacks when no car comes
first, and the idle count of the CAR lines."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def idle_spec(idle, fallback, **core):
    return spec_of(policy="IDLEFIRST", features={"idlefirst": {"idle": idle, "fallback": fallback}}, **core)


TRIPS = """
    CALL at=0 name=aaa from=0 to=6
    CALL at=2 name=bbb from=2 to=0
    CALL at=2 name=ccc from=5 to=0
"""


def test_free_cars_first_then_the_fewest_calls():
    # 8 floors, A at 0, B at 7. Tick 0: 0 UP goes to A, free and nearest; A opens in the departure step. Tick 1: aaa
    # boards, A departs UP. Tick 2: A, moving, has reached 1. bbb's 2 DOWN goes to B, the only free car, although A
    # is nearer. Then ccc's 5 DOWN: B has a stop now and is not free, A is moving: no car is free, and A has fewer
    # calls (0 against 1): A. A passes 5 at tick 6 as it has work beyond (aaa to 6), opens at 6 at tick 7 with the
    # direction DOWN for its stop 5, and stops for its call 5 DOWN at tick 8. Idle counts: A 1 (tick 0), B 1.
    out = run(idle_spec("FREE", "LEAST", starts=(0, 7, 0)), TRIPS)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 2 DOWN", "2 CALL ccc 5 DOWN", "2 ASSIGN 2 DOWN B", "2 ASSIGN 5 DOWN A", "2 DEPART B 7 DOWN",
        "7 OPEN A 6 DOWN", "7 ALIGHT aaa A", "7 OPEN B 2 DOWN", "7 CLOSE A 6", "7 BOARD bbb B", "7 CLOSE B 2",
        "7 DEPART A 6 DOWN", "7 DEPART B 2 DOWN",
        "8 OPEN A 5 DOWN", "8 BOARD ccc A", "8 CLOSE A 5", "8 DEPART A 5 DOWN",
        "9 OPEN B 0 NONE", "9 ALIGHT bbb B", "9 CLOSE B 0",
        "13 OPEN A 0 NONE", "13 ALIGHT ccc A", "13 CLOSE A 0",
        "END 14", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 9 5 2", "PASSENGER ccc DONE 13 6 5",
        "CAR A 0 12 4 1", "CAR B 0 7 2 1",
    ]


def test_idle_cars_with_stops_and_the_nearest_fallback():
    # IDLE: B is still `IDLE` after it got 2 DOWN, so 5 DOWN goes to B too, its second call while idle. B then opens
    # at 5, 2 and 0.
    out = run(idle_spec("IDLE", "LEAST", starts=(0, 7, 0)), TRIPS)
    assert out[8:10] == ["2 ASSIGN 2 DOWN B", "2 ASSIGN 5 DOWN B"]
    assert out[-1] == "CAR B 0 7 3 2"
    # FREE with the fallback NEAREST: no car is free, and B at 7 is nearer to 5 than A at 1.
    out = run(idle_spec("FREE", "NEAREST", starts=(0, 7, 0)), TRIPS)
    assert out[8:10] == ["2 ASSIGN 2 DOWN B", "2 ASSIGN 5 DOWN B"]


def test_with_no_idle_car_the_call_goes_by_the_fallback():
    # 8 floors, A at 0, B at 3, assignment before doors. Tick 0: aaa's 0 UP goes to A, the nearest of the two idle
    # cars. A is still `IDLE` after it got the call, so for bbb's 3 UP both cars are idle, and B is nearer: B. Both
    # open in the departure step for their calls of their floors. Tick 1: both cars are open when the assignment step
    # takes ccc's 1 UP, so no car is idle. LEAST: A has 1 call (0 UP is still on: aaa boards in the doors step,
    # after), B 1 (3 UP): equal, and A is nearer (1 against 2): A. Then ddd's 1 DOWN: A has 2 calls now, B 1: B.
    # NEAREST gives both to A, 1 floor away against 2.
    workload = """
        CALL at=0 name=aaa from=0 to=5
        CALL at=0 name=bbb from=3 to=7
        CALL at=1 name=ccc from=1 to=4
        CALL at=1 name=ddd from=1 to=0
    """
    out = run(idle_spec("IDLE", "LEAST", starts=(0, 3, 0)), workload)
    assert out[2:6] == ["0 ASSIGN 0 UP A", "0 ASSIGN 3 UP B", "0 OPEN A 0 UP", "0 OPEN B 3 UP"]
    assert out[8:10] == ["1 ASSIGN 1 UP A", "1 ASSIGN 1 DOWN B"]
    out = run(idle_spec("IDLE", "NEAREST", starts=(0, 3, 0)), workload)
    assert out[8:10] == ["1 ASSIGN 1 UP A", "1 ASSIGN 1 DOWN A"]


def test_the_core_ties_among_equally_near_idle_cars():
    # A at 2 and B at 4, both idle; a call at 3 is 1 floor from each: car order gives A.
    out = run(idle_spec("IDLE", "LEAST", starts=(2, 4, 0)), "CALL at=0 name=aaa from=3 to=0")
    assert out[1] == "0 ASSIGN 3 DOWN A"


def test_idlefirst_smoke_and_witnesses():
    smoke(["idlefirst", "patience", "service", "weights", "sleep", "nightmode", "doortime"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("idlefirst", n_specs=6)
    assert found.get("add", 0) >= 5, found
    idle = (found.get("Under the policy `IDLEFIRST`, every idle car", 0)
            + found.get("Under the policy `IDLEFIRST`, only an idle car with no stops", 0))
    assert idle >= 4, found
    assert found.get("Under the policy `IDLEFIRST`, when no car comes first, the call", 0) >= 4, found
