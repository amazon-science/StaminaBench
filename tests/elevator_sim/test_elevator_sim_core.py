"""The core rules on hand-derived workloads, and the dataset machinery on a small spec."""

import random

from elevator_sim_helpers import run, spec_of

from staminabench.benchmarks.elevator_sim.changes import sample_changes
from staminabench.benchmarks.elevator_sim.describe import describe_spec
from staminabench.benchmarks.elevator_sim.sampling import sample_initial_spec
from staminabench.benchmarks.elevator_sim.test_gen import build_test_cases


def test_one_trip():
    # A and B are both at 0, so NEAREST ties and car order gives A. A opens at once for its call at its floor in the
    # departure step of tick 0; aaa boards in the doors step of tick 1, A closes and departs; it reaches 1, 2, 3 at
    # ticks 2, 3, 4 and opens with NONE, as it has no work beyond 3 and no call there.
    out = run(spec_of(), "CALL at=0 name=aaa from=0 to=3")
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT aaa A", "4 CLOSE A 3",
        "END 5", "PASSENGER aaa DONE 4 1 3", "CAR A 3 3 2", "CAR B 0 0 0",
    ]


def test_left_behind_call_loses_its_car_and_is_assigned_again():
    # Capacity 1: bbb stays in the waiting line, and the call (0, UP) loses A when A closes at tick 1. The next
    # assignment step (tick 2) gives it to A again, the nearest car (floor 1 against 7). At 2, A has no work beyond
    # 2 upward and no call there, so it opens with the opposite direction, DOWN. At 0 it stops for its call in the
    # opposite direction, as it has no work below 0, and opens with the direction of that call.
    spec = spec_of(capacity=1, starts=(0, 7, 0))
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        CALL at=0 name=bbb from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "3 OPEN A 2 DOWN", "3 ALIGHT aaa A", "3 CLOSE A 2", "3 DEPART A 2 DOWN",
        "5 OPEN A 0 UP", "5 BOARD bbb A", "5 CLOSE A 0", "5 DEPART A 0 UP",
        "8 OPEN A 3 NONE", "8 ALIGHT bbb A", "8 CLOSE A 3",
        "END 9", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 8 5 3", "CAR A 3 7 4", "CAR B 7 0 0",
    ]


def test_car_halts_when_another_car_takes_its_call():
    # ROUND gives the first call to A and the second to B. A opens at 3 with NONE at tick 4, takes the direction of
    # aaa, the first passenger of the waiting line, and aaa boards A: the call (3, UP) goes off and B loses it. B
    # reaches 3 at tick 5 with no work and halts there.
    spec = spec_of(policy="ROUND")
    out = run(spec, """
        CALL at=0 name=ppp from=0 to=3
        CALL at=2 name=aaa from=3 to=6
    """)
    assert out == [
        "0 CALL ppp 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD ppp A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL aaa 3 UP", "2 ASSIGN 3 UP B", "2 DEPART B 0 UP",
        "4 OPEN A 3 NONE", "4 ALIGHT ppp A", "4 BOARD aaa A", "4 CLOSE A 3", "4 DEPART A 3 UP",
        "5 HALT B 3",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "END 8", "PASSENGER ppp DONE 4 1 3", "PASSENGER aaa DONE 7 2 3", "CAR A 6 6 3", "CAR B 3 3 0",
    ]


def test_texts_render_and_turns_sample():
    rnd = random.Random(4)
    spec = sample_initial_spec(rnd)
    assert "## Cars" in describe_spec(spec)
    turn = sample_changes(rnd, spec, 10)
    assert 1 <= len(turn.steps) <= 10
    cases = build_test_cases(turn.after, 0, 1, turn)
    assert len({c.name for c in cases}) == len(cases)
