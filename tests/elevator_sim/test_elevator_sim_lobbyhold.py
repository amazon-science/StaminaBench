"""Lobby hold on hand-derived workloads: waiting for riders, the limit per opening, STANDBY and the order of the
doors step, a car under recall, smoke and witnesses."""

from staminabench.benchmarks.elevator_sim.describe import describe_spec
from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def lobbyhold(fill=2, hold=3, when="ALWAYS"):
    return {"lobbyhold": {"fill": fill, "hold": hold, "when": when}}


def test_the_car_waits_until_it_has_fill_riders():
    # A opens at the lobby with UP at tick 0. At tick 1 aaa boards and the open ticks reach 0 with 1 rider, fewer
    # than 2: A waits (LOBBYWAIT, 1 open tick). bbb arrives at tick 2, its call goes to A (open at 0), it boards, and
    # with 2 riders A closes when its open ticks reach 0 again. bbb boards before the tally step of tick 2, so its
    # wait time is 0.
    spec = spec_of(starts=(0, 5, 0), features=lobbyhold())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=4
        CALL at=2 name=bbb from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 LOBBYWAIT A",
        "2 CALL bbb 0 UP", "2 ASSIGN 0 UP A", "2 BOARD bbb A", "2 CLOSE A 0", "2 DEPART A 0 UP",
        "5 OPEN A 3 UP", "5 ALIGHT bbb A", "5 CLOSE A 3", "5 DEPART A 3 UP",
        "6 OPEN A 4 NONE", "6 ALIGHT aaa A", "6 CLOSE A 4",
        "END 7", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 5 0 3", "CAR A 4 4 3 1", "CAR B 5 0 0 0",
    ]


def test_a_car_waits_at_most_hold_times_per_opening():
    # aaa is alone: A waits at ticks 1 and 2 and closes at tick 3, after 2 LOBBYWAIT events since its OPEN event.
    spec = spec_of(starts=(0, 5, 0), features=lobbyhold(hold=2))
    out = run(spec, "CALL at=0 name=aaa from=0 to=2")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 LOBBYWAIT A", "2 LOBBYWAIT A", "3 CLOSE A 0", "3 DEPART A 0 UP",
        "5 OPEN A 2 NONE", "5 ALIGHT aaa A", "5 CLOSE A 2",
        "END 6", "PASSENGER aaa DONE 5 1 4", "CAR A 2 2 2 2", "CAR B 5 0 0 0",
    ]


def test_a_car_with_a_call_of_another_floor_does_not_wait():
    # A gets both calls (distance 0 and 2 against 7 and 5 for B). At tick 1 it has 1 rider, fewer than 2, but its
    # call (2, UP) is of another floor, so it closes at once and serves it.
    spec = spec_of(starts=(0, 7, 0), features=lobbyhold())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=4
        CALL at=0 name=bbb from=2 to=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 2 UP", "0 ASSIGN 0 UP A", "0 ASSIGN 2 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 OPEN A 2 UP", "3 BOARD bbb A", "3 CLOSE A 2", "3 DEPART A 2 UP",
        "5 OPEN A 4 UP", "5 ALIGHT aaa A", "5 CLOSE A 4", "5 DEPART A 4 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT bbb A", "6 CLOSE A 5",
        "END 7", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 6 3 3", "CAR A 5 5 4 0", "CAR B 7 0 0 0",
    ]


STANDBY = """
    CALL at=0 name=aaa from=0 to=4
    CALL at=0 name=ccc from=5 to=7
"""


def test_standby_looks_at_the_other_cars_in_the_middle_of_the_doors_step():
    # A opens at 5 for ccc and B at the lobby for aaa, both at tick 0. In the doors step of tick 1, A takes its turn
    # first: ccc boards and A closes, so it is IDLE when B's open ticks reach 0, and B waits. In the doors step of
    # tick 2, A is moving: no other car is idle, and B closes.
    spec = spec_of(starts=(5, 0, 0), features=lobbyhold(hold=3, when="STANDBY"))
    assert run(spec, STANDBY) == [
        "0 CALL aaa 0 UP", "0 CALL ccc 5 UP", "0 ASSIGN 0 UP B", "0 ASSIGN 5 UP A", "0 OPEN A 5 UP",
        "0 OPEN B 0 UP",
        "1 BOARD ccc A", "1 CLOSE A 5", "1 BOARD aaa B", "1 LOBBYWAIT B", "1 DEPART A 5 UP",
        "2 CLOSE B 0", "2 DEPART B 0 UP",
        "3 OPEN A 7 NONE", "3 ALIGHT ccc A", "3 CLOSE A 7",
        "6 OPEN B 4 NONE", "6 ALIGHT aaa B", "6 CLOSE B 4",
        "END 7", "PASSENGER aaa DONE 6 1 5", "PASSENGER ccc DONE 3 1 2", "CAR A 7 2 2 0", "CAR B 4 4 2 1",
    ]


def test_always_waits_whatever_the_other_cars_do():
    # With ALWAYS, B also waits at ticks 2 and 3 (at tick 3 after A, which comes first in car order, closes at
    # 7), and closes at tick 4 after its third wait.
    spec = spec_of(starts=(5, 0, 0), features=lobbyhold(hold=3, when="ALWAYS"))
    out = run(spec, STANDBY)
    assert out[8:18] == ["1 BOARD aaa B", "1 LOBBYWAIT B", "1 DEPART A 5 UP", "2 LOBBYWAIT B",
                         "3 OPEN A 7 NONE", "3 ALIGHT ccc A", "3 CLOSE A 7", "3 LOBBYWAIT B", "4 CLOSE B 0",
                         "4 DEPART B 0 UP"]


RECALL = {"lobbyhold": {"fill": 2, "hold": 3, "when": "ALWAYS"}, "breakdowns": {"calls": "KEEP"},
          "fire": {"floor": "TOP", "riders": "WAIT"}}


def test_a_car_under_recall_does_not_wait():
    # A opens at the lobby with UP for aaa at tick 0 with 2 open ticks, and breaks down at tick 1, before the doors
    # step, so aaa does not board. FIRE at tick 2: the call loses A, and B departs toward the top floor, 7, which it
    # reaches at tick 4. A is repaired at tick 4 and gets back the state OPEN: it is under recall and not parked, so
    # nobody may board it, and its open ticks reach 0 at tick 5. It is at the lobby with UP and has no rider, but
    # under recall it does not wait: it closes and departs toward 7, which it reaches at tick 12. CLEAR at tick 12
    # gives both cars 2 open ticks, and aaa's call goes to A (both at 7, car order). A fetches aaa at tick 20, and
    # now it waits at the lobby 3 times, as aaa is its only rider.
    out = run(spec_of(starts=(0, 5, 0), dwell=2, features=RECALL), """
        CALL at=0 name=aaa from=0 to=4
        BREAK at=1 car=A ticks=3
        FIRE at=2
        CLEAR at=12
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BROKEN A",
        "2 FIRE", "2 DEPART B 5 UP",
        "4 OPEN B 7 NONE", "4 RECALL B 7", "4 REPAIRED A",
        "5 CLOSE A 0", "5 DEPART A 0 UP",
        "12 OPEN A 7 NONE", "12 RECALL A 7", "12 CLEAR", "12 ASSIGN 0 UP A",
        "13 CLOSE A 7", "13 CLOSE B 7", "13 DEPART A 7 DOWN",
        "20 OPEN A 0 UP", "20 BOARD aaa A",
        "21 LOBBYWAIT A", "22 LOBBYWAIT A", "23 LOBBYWAIT A", "24 CLOSE A 0", "24 DEPART A 0 UP",
        "28 OPEN A 4 NONE", "28 ALIGHT aaa A", "29 CLOSE A 4",
        "END 30", "PASSENGER aaa DONE 28 20 8", "CAR A 4 18 4 3 3", "CAR B 7 2 1 0 0", "FIRETIME 10",
    ]


def test_the_recall_condition_is_in_the_text_only_with_fire():
    # With ALWAYS, it is the last condition, which ends with a full stop.
    condition = "- it is not under recall (see Fire), as no passenger may board a car under recall."
    assert condition in describe_spec(spec_of(features=RECALL))
    assert "recall" not in describe_spec(spec_of(features=lobbyhold()))


def test_lobbyhold_smoke_and_witnesses():
    smoke(["lobbyhold"], n_specs=10, n_workloads=10)
    smoke(["lobbyhold", "uppeak", "doortime", "nudging", "reopen", "holddoor", "boardtime", "independent",
           "groups", "wheelchair"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("lobbyhold", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 15, found
