"""Breakdowns on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_moving_car_reaches_the_next_floor_n_ticks_later():
    # A departs up from 0 at tick 1 and reaches 1 at tick 2. It breaks down in the commands step of tick 2 for 3
    # ticks: it would have reached 2 at tick 3, so it reaches it at 3 + 3 = 6, after its repair at the start of the
    # commands step of tick 5. Its rider's ride time grows while it is broken; the broken field counts the tally
    # steps of ticks 2, 3 and 4.
    spec = spec_of(starts=(0, 7, 0), features={"breakdowns": {"calls": "DROP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=4
        BREAK at=2 car=A ticks=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 BROKEN A",
        "5 REPAIRED A",
        "8 OPEN A 4 NONE", "8 ALIGHT aaa A", "8 CLOSE A 4",
        "END 9", "PASSENGER aaa DONE 8 1 7", "CAR A 4 4 2 3", "CAR B 7 0 0 0",
    ]


def _idle_break(calls):
    spec = spec_of(starts=(0, 7, 0), features={"breakdowns": {"calls": calls}})
    return run(spec, """
        CALL at=0 name=aaa from=3 to=5
        BREAK at=0 car=A ticks=4
    """)


def test_drop_a_broken_car_takes_no_call():
    # With DROP the broken A cannot take the call of 3, so B (7) gets it; A is repaired at tick 4 and stays idle.
    # B reaches 3 at tick 4 and stops for its call in the opposite direction, as it has no work below 3.
    assert _idle_break("DROP") == [
        "0 CALL aaa 3 UP", "0 BROKEN A", "0 ASSIGN 3 UP B", "0 DEPART B 7 DOWN",
        "4 OPEN B 3 UP", "4 REPAIRED A", "4 BOARD aaa B", "4 CLOSE B 3", "4 DEPART B 3 UP",
        "6 OPEN B 5 NONE", "6 ALIGHT aaa B", "6 CLOSE B 5",
        "END 7", "PASSENGER aaa DONE 6 4 2", "CAR A 0 0 0 4", "CAR B 5 6 2 0",
    ]


def test_keep_a_broken_car_can_take_a_call():
    # With KEEP the broken A (3 floors away) is nearer than B (4 floors) and takes the call; it departs only in the
    # departure step of tick 4, after its repair.
    assert _idle_break("KEEP") == [
        "0 CALL aaa 3 UP", "0 BROKEN A", "0 ASSIGN 3 UP A",
        "4 REPAIRED A", "4 DEPART A 0 UP",
        "7 OPEN A 3 UP", "7 BOARD aaa A", "7 CLOSE A 3", "7 DEPART A 3 UP",
        "9 OPEN A 5 NONE", "9 ALIGHT aaa A", "9 CLOSE A 5",
        "END 10", "PASSENGER aaa DONE 9 7 2", "CAR A 5 5 2 4", "CAR B 7 0 0 0",
    ]


def test_open_car_keeps_its_open_ticks_and_nobody_boards():
    # A opens at 0 at tick 0 with 2 open ticks. It breaks down at tick 1 before any doors step, and with DROP its call
    # (0, UP) loses it and goes to B. It is repaired at tick 3 with its 2 open ticks: aaa and bbb board it in the doors
    # step of tick 3, the call goes off and B, which was moving to it, halts at 4. A closes at tick 4. At 3 it
    # opens at tick 8 and closes after the doors steps of ticks 8 and 9.
    spec = spec_of(starts=(0, 7, 0), dwell=2, features={"breakdowns": {"calls": "DROP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        BREAK at=1 car=A ticks=2
        CALL at=1 name=bbb from=0 to=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BROKEN A", "1 CALL bbb 0 UP", "1 ASSIGN 0 UP B", "1 DEPART B 7 DOWN",
        "3 REPAIRED A", "3 BOARD aaa A", "3 BOARD bbb A",
        "4 HALT B 4", "4 CLOSE A 0", "4 DEPART A 0 UP",
        "6 OPEN A 2 UP", "6 ALIGHT bbb A",
        "7 CLOSE A 2", "7 DEPART A 2 UP",
        "8 OPEN A 3 NONE", "8 ALIGHT aaa A",
        "9 CLOSE A 3",
        "END 10", "PASSENGER aaa DONE 8 3 5", "PASSENGER bbb DONE 6 2 3", "CAR A 3 3 3 2", "CAR B 4 3 0 0",
    ]


def test_break_failed():
    # C is not a car of the group; A is broken at tick 1, so its second BREAK fails. A is repaired at tick 2.
    spec = spec_of(features={"breakdowns": {"calls": "KEEP"}})
    out = run(spec, """
        BREAK at=0 car=C ticks=2
        BREAK at=0 car=A ticks=2
        BREAK at=1 car=A ticks=2
    """)
    assert out == ["0 BREAK_FAILED C", "0 BROKEN A", "1 BREAK_FAILED A", "2 REPAIRED A",
                   "END 3", "CAR A 0 0 0 2", "CAR B 0 0 0 0"]


def test_service_of_a_broken_car_waits_for_the_repair():
    # A breaks down between 1 and 2 at tick 2; SERVICE (NOW) at tick 3 writes SERVICE but the car stays broken. At its
    # repair (tick 4) it is moving and going out of service, so it stops at the next floor it reaches: it would have
    # reached 2 at tick 3, so it reaches it at 5, opens with NONE and lets aaa out, who waits at 2 and gets B. A goes
    # out when it closes (tick 5) and comes back at 5 + 2 = 7.
    spec = spec_of(starts=(0, 7, 0), features={"service": {"mode": "NOW"}, "breakdowns": {"calls": "DROP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        BREAK at=2 car=A ticks=2
        SERVICE at=3 car=A ticks=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 BROKEN A", "3 SERVICE A", "4 REPAIRED A",
        "5 OPEN A 2 NONE", "5 ALIGHT aaa A", "5 CALL aaa 2 UP", "5 ASSIGN 2 UP B", "5 CLOSE A 2", "5 OUT A 2",
        "5 DEPART B 7 DOWN",
        "7 BACK A",
        "10 OPEN B 2 UP", "10 BOARD aaa B", "10 CLOSE B 2", "10 DEPART B 2 UP",
        "13 OPEN B 5 NONE", "13 ALIGHT aaa B", "13 CLOSE B 5",
        "END 14", "PASSENGER aaa DONE 13 6 7", "CAR A 2 2 2 2 2", "CAR B 5 8 2 0 0",
    ]


def test_breakdowns_smoke_and_witnesses():
    smoke(["breakdowns"], n_specs=6, n_workloads=10)
    smoke(["patience", "service", "weights", "breakdowns"], n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("breakdowns", n_specs=5)
    assert found.get("add", 0) >= 4 and sum(v for k, v in found.items() if k != "add") >= 4, found
