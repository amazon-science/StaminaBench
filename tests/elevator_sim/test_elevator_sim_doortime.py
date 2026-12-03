"""Doortime on hand-derived workloads: opening and closing ticks, the doors step by car state, reopening, and the
meeting with Service."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def doortime(opening=1, closing=1, reopen="OFF"):
    return {"opening": opening, "closing": closing, "reopen": reopen}


def test_one_trip_takes_opening_and_closing_ticks():
    # Tick 0: A gets the call and, idle with a call of its floor, begins to open in the departure step. Its first
    # opening tick counts in the doors step of tick 1: the door is open, A takes UP (the direction of its call) and
    # boards only from the doors step of tick 2, where its 1 open tick runs out and it begins to close. Tick 3: the
    # closing tick runs out, CLOSE, and the departure step sends it up. It reaches 3 at tick 6 in the motion step and
    # begins to open; the doors step of that tick counts its opening tick: OPEN with NONE and aaa alights. Tick 7:
    # its open tick runs out (CLOSING), tick 8: CLOSE; tick 9 ends. A was OPENING or CLOSING at the tally of ticks 0,
    # 2 and 7: doors 3.
    out = run(spec_of(features={"doortime": doortime()}), "CALL at=0 name=aaa from=0 to=3")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0",
        "1 OPEN A 0 UP",
        "2 BOARD aaa A", "2 CLOSING A 0",
        "3 CLOSE A 0", "3 DEPART A 0 UP",
        "6 OPENING A 3", "6 OPEN A 3 NONE", "6 ALIGHT aaa A",
        "7 CLOSING A 3",
        "8 CLOSE A 3",
        "END 9", "PASSENGER aaa DONE 6 2 4", "CAR A 3 3 2 3", "CAR B 0 0 0 0",
    ]


WORKLOAD = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=3 name=bbb from=0 to=5
"""


def test_a_passenger_reopens_a_closing_car():
    # A begins to close at 2 with 2 closing ticks. bbb begins to wait at 0 at tick 3 in A's direction (UP), A has
    # room: REOPEN right after the CALL event, and A is OPEN with 1 open tick (the core's) and UP. The assignment step
    # then gives (0, UP) to A (both cars at 0, car order), and in the doors step bbb boards and A begins to close
    # again: CLOSE at 5 after 2 closing ticks. At 3, A opens with UP (work beyond: 5), at 5 with NONE.
    out = run(spec_of(features={"doortime": doortime(1, 2, "ON")}), WORKLOAD)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0",
        "1 OPEN A 0 UP",
        "2 BOARD aaa A", "2 CLOSING A 0",
        "3 CALL bbb 0 UP", "3 REOPEN A", "3 ASSIGN 0 UP A", "3 BOARD bbb A", "3 CLOSING A 0",
        "5 CLOSE A 0", "5 DEPART A 0 UP",
        "8 OPENING A 3", "8 OPEN A 3 UP", "8 ALIGHT aaa A",
        "9 CLOSING A 3",
        "11 CLOSE A 3", "11 DEPART A 3 UP",
        "13 OPENING A 5", "13 OPEN A 5 NONE", "13 ALIGHT bbb A",
        "14 CLOSING A 5",
        "16 CLOSE A 5",
        "END 17", "PASSENGER aaa DONE 8 2 6", "PASSENGER bbb DONE 13 0 10", "CAR A 5 5 3 8", "CAR B 0 0 0 0",
    ]


def test_without_reopening_the_call_loses_its_closing_car():
    # The same workload with reopen OFF: A keeps closing; (0, UP) is assigned to A at 3, and with keep off it loses
    # A at the CLOSE of tick 4. The assignment step of tick 5 gives it to B (floor 0 against A's floor 1). B begins
    # to open in the departure step of 5, is open at 6, bbb boards at 7 while A, which reached 3 at 7, opens there.
    out = run(spec_of(features={"doortime": doortime(1, 2, "OFF")}), WORKLOAD)
    assert out[:14] == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0",
        "1 OPEN A 0 UP",
        "2 BOARD aaa A", "2 CLOSING A 0",
        "3 CALL bbb 0 UP", "3 ASSIGN 0 UP A",
        "4 CLOSE A 0", "4 DEPART A 0 UP",
        "5 ASSIGN 0 UP B", "5 OPENING B 0",
        "6 OPEN B 0 UP",
        "7 OPENING A 3",
    ]
    assert out[14:19] == ["7 OPEN A 3 NONE", "7 ALIGHT aaa A", "7 BOARD bbb B", "7 CLOSING B 0", "8 CLOSING A 3"]
    assert out[-4:] == ["PASSENGER aaa DONE 7 2 5", "PASSENGER bbb DONE 14 4 7", "CAR A 3 3 2 5", "CAR B 5 5 2 5"]


def test_service_now_on_a_closing_car():
    # A is CLOSING at 0 with aaa when SERVICE takes it at 3: it becomes OPEN at once without an event, so Service lets
    # aaa alight (she waits at 0 again) and makes A close at once, which begins to close (2 ticks). A goes out right
    # after its CLOSE at 4 and comes back at 6. (0, UP) goes to B, which opens at 4; aaa rides B to 3.
    spec = spec_of(features={"service": {"mode": "NOW"}, "doortime": doortime(1, 2, "OFF")})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        SERVICE at=3 car=A ticks=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPENING A 0",
        "1 OPEN A 0 UP",
        "2 BOARD aaa A", "2 CLOSING A 0",
        "3 SERVICE A", "3 ALIGHT aaa A", "3 CALL aaa 0 UP", "3 CLOSING A 0", "3 ASSIGN 0 UP B", "3 OPENING B 0",
        "4 CLOSE A 0", "4 OUT A 0", "4 OPEN B 0 UP",
        "5 BOARD aaa B", "5 CLOSING B 0",
        "6 BACK A",
        "7 CLOSE B 0", "7 DEPART B 0 UP",
        "10 OPENING B 3", "10 OPEN B 3 NONE", "10 ALIGHT aaa B",
        "11 CLOSING B 3",
        "13 CLOSE B 3",
        "END 14", "PASSENGER aaa DONE 10 4 6", "CAR A 0 0 1 2 3", "CAR B 3 3 2 0 5",
    ]


def test_doortime_smoke_and_witnesses():
    smoke(["doortime"], n_specs=10, n_workloads=10)
    smoke(["patience", "service", "weights", "doortime", "reopen", "nudging", "holddoor", "boardtime"], n_specs=10,
          n_workloads=10, seed=1)
    found = witnessed_changes("doortime", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("Opening the door of a car", 0) >= 4 and found.get("Closing the door of a car", 0) >= 4, found
