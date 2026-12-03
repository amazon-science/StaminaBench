"""Walk-in on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def walkin(mode, press):
    return {"walkin": {"mode": mode, "press": press}}


def test_the_door_closes_in_front_of_a_walk_in():
    # A opens at 0 for aaa in the departure step of tick 0. bbb begins to wait at 0 at tick 1, and A has been open
    # since tick 0: bbb may not board it at tick 1. aaa boards, A closes (1 open tick) in front of bbb, and the call of
    # 0 UP, still on for bbb, loses A (keep off). At tick 2 A, at 1, is nearer than B and gets it again. A delivers aaa
    # at 3 (tick 4, opening DOWN), comes back to 0 at tick 7, where it opens in the motion step with UP for its call,
    # and bbb boards it in the doors step of that tick.
    spec = spec_of(starts=(0, 7, 0), features=walkin("OPENED", "OFF"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=1 name=bbb from=0 to=4
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 0 UP", "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "11 OPEN A 4 NONE", "11 ALIGHT bbb A", "11 CLOSE A 4",
        "END 12", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 11 6 4", "CAR A 4 10 4", "CAR B 7 0 0",
    ]


def test_press_keeps_the_door_open_one_more_tick():
    # The same workload with press ON: right after bbb's CALL, A is OPEN at 0 with UP and bbb may not board it, so
    # bbb presses: WALKIN, and A's open ticks grow from 1 to 2. In the doors step of tick 1 aaa boards and the ticks
    # go down to 1; at tick 2 bbb may board and does, and A closes. walkins 1 for A.
    spec = spec_of(starts=(0, 7, 0), features=walkin("OPENED", "ON"))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=1 name=bbb from=0 to=4
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL bbb 0 UP", "1 WALKIN bbb A", "1 BOARD aaa A",
        "2 BOARD bbb A", "2 CLOSE A 0", "2 DEPART A 0 UP",
        "5 OPEN A 3 UP", "5 ALIGHT aaa A", "5 CLOSE A 3", "5 DEPART A 3 UP",
        "6 OPEN A 4 NONE", "6 ALIGHT bbb A", "6 CLOSE A 4",
        "END 7", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 6 1 4", "CAR A 4 4 3 1", "CAR B 7 0 0 0",
    ]


def car_opened_this_tick(mode):
    # A departs at 0 for aaa's call at 1 and opens there in the motion step of tick 1; bbb's CALL comes in the
    # commands step of the same tick.
    spec = spec_of(starts=(0, 7, 0), features=walkin(mode, "OFF"))
    return run(spec, """
        CALL at=0 name=aaa from=1 to=3
        CALL at=1 name=bbb from=1 to=4
    """)


def test_a_car_that_opened_in_the_tick_and_mode_first():
    # OPENED: A's OPEN event is at tick 1, so bbb may board it in the doors step of tick 1.
    assert car_opened_this_tick("OPENED")[3:7] == ["1 OPEN A 1 UP", "1 CALL bbb 1 UP", "1 BOARD aaa A",
                                                   "1 BOARD bbb A"]
    # FIRST: bbb may board no car at tick 1. A closes, the call loses it, gets it back at tick 2 (A at 2 is nearer
    # than B), A delivers aaa at 3 (tick 3, opening DOWN), comes back to 1 at tick 5, opening there in the motion
    # step, and bbb boards it in the doors step of tick 5.
    assert car_opened_this_tick("FIRST") == [
        "0 CALL aaa 1 UP", "0 ASSIGN 1 UP A", "0 DEPART A 0 UP",
        "1 OPEN A 1 UP", "1 CALL bbb 1 UP", "1 BOARD aaa A", "1 CLOSE A 1", "1 DEPART A 1 UP",
        "2 ASSIGN 1 UP A",
        "3 OPEN A 3 DOWN", "3 ALIGHT aaa A", "3 CLOSE A 3", "3 DEPART A 3 DOWN",
        "5 OPEN A 1 UP", "5 BOARD bbb A", "5 CLOSE A 1", "5 DEPART A 1 UP",
        "8 OPEN A 4 NONE", "8 ALIGHT bbb A", "8 CLOSE A 4",
        "END 9", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 8 4 3", "CAR A 4 8 4", "CAR B 7 0 0",
    ]


def test_walkin_smoke_and_witnesses():
    smoke(["walkin", "doortime", "reopen", "holddoor", "boardtime", "nudging", "couriers", "transfers"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("walkin", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert sum(v for k, v in found.items() if k.startswith("A passenger who has just begun")) >= 5, found
    assert sum(v for k, v in found.items() if k.startswith("A passenger who misses")) >= 5, found
