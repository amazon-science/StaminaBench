"""Batching on hand-derived workloads: the batch ticks, calls that lost their car, calls that go on again, pressed
calls, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def batching(period=2, mode="ALL"):
    return {"batching": {"period": period, "mode": mode}}


def test_a_new_call_waits_for_the_batch_tick():
    # The batch ticks are 0, 3, 6...: aaa's call goes on at tick 1 and is held at ticks 1 and 2. At tick 3 it goes to
    # A (both cars at distance 2, car order), which departs up at once and opens at 2 at tick 5.
    spec = spec_of(features=batching(period=3))
    out = run(spec, "CALL at=1 name=aaa from=2 to=5")
    assert out == [
        "1 CALL aaa 2 UP",
        "3 ASSIGN 2 UP A", "3 DEPART A 0 UP",
        "5 OPEN A 2 UP", "5 BOARD aaa A", "5 CLOSE A 2", "5 DEPART A 2 UP",
        "8 OPEN A 5 NONE", "8 ALIGHT aaa A", "8 CLOSE A 5",
        "END 9", "PASSENGER aaa DONE 8 4 3", "CAR A 5 5 2", "CAR B 0 0 0", "BATCHING 2",
    ]


LEFT_BEHIND = """
    CALL at=0 name=aaa from=0 to=3
    CALL at=0 name=bbb from=0 to=3
    CALL at=0 name=ccc from=0 to=3
"""


def left_behind_spec(mode):
    # Capacity 2 and the doors step before the assignment step: A leaves ccc behind at tick 1, and (0, UP) loses A
    # when A closes (keep is off), before the assignment step of tick 1, which is not a batch tick.
    return spec_of(capacity=2, assign_first=False, features=batching(period=2, mode=mode))


def test_all_holds_the_call_that_lost_its_car():
    # ALL: (0, UP) is held at tick 1 and assigned at tick 2, when A has left the lobby (floor 1) and B is nearer.
    assert run(left_behind_spec("ALL"), LEFT_BEHIND) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP B", "2 OPEN B 0 UP",
        "3 BOARD ccc B", "3 CLOSE B 0", "3 DEPART B 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 ALIGHT bbb A", "4 CLOSE A 3",
        "6 OPEN B 3 NONE", "6 ALIGHT ccc B", "6 CLOSE B 3",
        "END 7", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 4 1 3", "PASSENGER ccc DONE 6 3 3",
        "CAR A 3 3 2", "CAR B 3 3 2", "BATCHING 1",
    ]


def test_new_assigns_the_call_that_lost_its_car_between_batch_ticks():
    # NEW: (0, UP) had A, so it lost its car and is assigned at tick 1: to A (both cars at 0, car order), which still
    # departs up first (it has work beyond in its direction). At 3 it opens with DOWN (its call at 0 is behind it)
    # and comes back to 0 at tick 7 for its call in the opposite direction.
    assert run(left_behind_spec("NEW"), LEFT_BEHIND) == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 ASSIGN 0 UP A", "1 DEPART A 0 UP",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 ALIGHT bbb A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD ccc A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "10 OPEN A 3 NONE", "10 ALIGHT ccc A", "10 CLOSE A 3",
        "END 11", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 4 1 3", "PASSENGER ccc DONE 10 7 3",
        "CAR A 3 9 4", "CAR B 0 0 0", "BATCHING 0",
    ]


def test_a_call_that_goes_on_again_is_new():
    # aaa's call (5, UP) is assigned to A at tick 0 and goes off when aaa gives up in the tally step of tick 0. bbb
    # puts it on again at tick 1: it has had no car since, so NEW holds it at ticks 1 and 2. A halts at 1 at tick 1
    # (no work left) and gets the call at the batch tick 3 (distance 4 against 5 for B).
    spec = spec_of(features={"patience": {"limit": 9, "counts": "ALL"}, **batching(period=3, mode="NEW")})
    out = run(spec, """
        CALL at=0 name=aaa from=5 to=6 patience=1
        CALL at=1 name=bbb from=5 to=6
    """)
    assert out == [
        "0 CALL aaa 5 UP", "0 ASSIGN 5 UP A", "0 DEPART A 0 UP", "0 GIVEUP aaa 5",
        "1 HALT A 1", "1 CALL bbb 5 UP",
        "3 ASSIGN 5 UP A", "3 DEPART A 1 UP",
        "7 OPEN A 5 UP", "7 BOARD bbb A", "7 CLOSE A 5", "7 DEPART A 5 UP",
        "8 OPEN A 6 NONE", "8 ALIGHT bbb A", "8 CLOSE A 6",
        "END 9", "PASSENGER aaa LEFT 0 1 0", "PASSENGER bbb DONE 8 6 1", "CAR A 6 6 2", "CAR B 0 0 0",
        "GAVEUP 1", "BATCHING 2",
    ]


def test_a_pressed_call_is_never_held():
    # Travel 2: A departs down from 7 at tick 0 and reaches 6 at tick 2. aaa presses again in the tally step of tick
    # 2 (press count 3), and its call loses A. The next assignment step, at tick 3, is not a batch tick, but it takes
    # the pressed call: A at 6 is nearer than B at 7. A reaches 0 at tick 14.
    spec = spec_of(starts=(7, 7, 0), travel=2, features={"repress": {"after": 3, "assign": "POLICY",
                                                                       "repeat": "ONCE"}, **batching(period=2)})
    out = run(spec, "CALL at=0 name=aaa from=0 to=1")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 DEPART A 7 DOWN",
        "2 REPRESS aaa 0",
        "3 ASSIGN 0 UP A",
        "14 OPEN A 0 UP", "14 BOARD aaa A", "14 CLOSE A 0", "14 DEPART A 0 UP",
        "16 OPEN A 1 NONE", "16 ALIGHT aaa A", "16 CLOSE A 1",
        "END 17", "PASSENGER aaa DONE 16 14 2 1", "CAR A 1 8 2", "CAR B 7 0 0", "BATCHING 0",
    ]


def test_batching_smoke_and_witnesses():
    smoke(["batching"], n_specs=10, n_workloads=10)
    smoke(["batching", "reassign", "callage", "priority", "repress", "patience", "service"], n_specs=8,
          n_workloads=10, seed=1)
    found = witnessed_changes("batching", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 12, found
