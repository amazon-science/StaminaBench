"""Score on hand-derived workloads: the weights of riders and calls, groups in the riders count, the measure TURN for
cars that move away from the call, and the scored sum of the CAR lines."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def score_spec(wr, wc, measure="FLOORS", extra=None, **core):
    features = {"score": {"wr": wr, "wc": wc, "measure": measure}}
    features.update(extra or {})
    return spec_of(policy="SCORE", features=features, **core)


LOADED = """
    CALL at=0 name=aaa from=0 to=7
    CALL at=2 name=bbb from=2 to=0
"""


def test_a_loaded_car_scores_its_riders():
    # 8 floors, A at 0, B at 4, scores D + 2 × R + 1 × C. Tick 0: 0 UP: A scores 0, B 4: A, which opens for it in the
    # departure step. Tick 1: aaa boards, A departs UP. Tick 2: A reaches 1; the call 2 DOWN: A scores 1 + 2 × 1 = 3,
    # B scores 2: B, which departs DOWN, stops at 2 at tick 4 for its call and takes bbb to 0. Scored sums: A 0, B 2.
    out = run(score_spec(2, 1, starts=(0, 4, 0)), LOADED)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 2 DOWN", "2 ASSIGN 2 DOWN B", "2 DEPART B 4 DOWN",
        "4 OPEN B 2 DOWN", "4 BOARD bbb B", "4 CLOSE B 2", "4 DEPART B 2 DOWN",
        "6 OPEN B 0 NONE", "6 ALIGHT bbb B", "6 CLOSE B 0",
        "8 OPEN A 7 NONE", "8 ALIGHT aaa A", "8 CLOSE A 7",
        "END 9", "PASSENGER aaa DONE 8 1 7", "PASSENGER bbb DONE 6 2 2", "CAR A 7 7 2 0", "CAR B 0 4 2 2",
    ]


def test_the_weight_of_riders_and_the_riders_count_of_groups():
    # With the weight 1 for riders, A scores 1 + 1 = 2 and B 2: equal, so car order gives A; with idle cars first,
    # B, which is idle while A moves.
    assert "2 ASSIGN 2 DOWN A" in run(score_spec(1, 1, starts=(0, 4, 0)), LOADED)
    assert "2 ASSIGN 2 DOWN B" in run(score_spec(1, 1, starts=(0, 4, 0), ties="IDLE"), LOADED)
    # aaa is a group of 2, which counts as 2 riders in the riders count: A scores 1 + 1 × 2 = 3 against 2: B.
    group = LOADED.replace("to=7", "to=7 group=2")
    assert "2 ASSIGN 2 DOWN B" in run(score_spec(1, 1, extra={"groups": {"mode": "SKIP"}}, starts=(0, 4, 0)), group)


def test_calls_assigned_earlier_in_the_step_count_with_their_weight():
    # A at 0, B at 2, scores D + 1 × R + 3 × C. Both calls of floor 1 at tick 0: 1 UP (aaa first) scores 1 for both
    # cars: A by car order. Then 1 DOWN: A scores 1 + 3 × 1 = 4, B 1: B. Each car adds the score it had right before
    # the call became its call, 1 each. NEAREST would give both to A. A travels 0 to 1 to 5, B 2 to 1 to 0.
    workload = """
        CALL at=0 name=aaa from=1 to=5
        CALL at=0 name=bbb from=1 to=0
    """
    out = run(score_spec(1, 3, starts=(0, 2, 0)), workload)
    assert out[2:4] == ["0 ASSIGN 1 UP A", "0 ASSIGN 1 DOWN B"]
    assert out[-2:] == ["CAR A 5 5 2 1", "CAR B 0 2 2 1"]


AWAY = """
    CALL at=0 name=aaa from=0 to=6
    CALL at=2 name=bbb from=1 to=0
"""


def test_turn_counts_the_trip_to_the_end_and_back_for_a_car_that_moves_away():
    # 8 floors (top 7), A at 0, B at 7, scores D + 1 × R + 1 × C. Tick 2: A, moving UP with aaa, has just reached
    # floor 1, the floor of bbb's call 1 DOWN, so it moves away from it: D = (7 − 1) + (7 − 1) = 12, and A scores
    # 13; B, idle at 7, scores 6: B. B adds 6 to its scored sum, A 0 (its call 0 UP at tick 0, D = 0).
    out = run(score_spec(1, 1, "TURN", starts=(0, 7, 0)), AWAY)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL bbb 1 DOWN", "2 ASSIGN 1 DOWN B", "2 DEPART B 7 DOWN",
        "7 OPEN A 6 NONE", "7 ALIGHT aaa A", "7 CLOSE A 6",
        "8 OPEN B 1 DOWN", "8 BOARD bbb B", "8 CLOSE B 1", "8 DEPART B 1 DOWN",
        "9 OPEN B 0 NONE", "9 ALIGHT bbb B", "9 CLOSE B 0",
        "END 10", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 9 6 1", "CAR A 6 6 2 0", "CAR B 0 7 2 6",
    ]
    # FLOORS: A scores 0 + 1 = 1 against 6: A.
    assert "2 ASSIGN 1 DOWN A" in run(score_spec(1, 1, "FLOORS", starts=(0, 7, 0)), AWAY)


def test_turn_down_and_a_car_moving_toward_the_call():
    # A at 7, B at 0, scores D + 3 × R + 1 × C, TURN. Tick 2: A, moving DOWN with aaa, has just reached 6. bbb's call
    # 6 UP is at its floor: A moves away, D = 6 + 6 = 12, score 15; B scores 6: B. Then ccc's 5 UP is below A, so A
    # does not move away: D = 1, score 1 + 3 × 1 = 4; B scores 5 + 1 × 1 = 6: A.
    out = run(score_spec(3, 1, "TURN", starts=(7, 0, 0)), """
        CALL at=0 name=aaa from=7 to=0
        CALL at=2 name=bbb from=6 to=7
        CALL at=2 name=ccc from=5 to=7
    """)
    assert out[6:10] == ["2 CALL bbb 6 UP", "2 CALL ccc 5 UP", "2 ASSIGN 6 UP B", "2 ASSIGN 5 UP A"]
    # Scored sums: A 0 (7 DOWN at tick 0) + 4 = 4, B 6.
    assert [(line.split()[1], line.split()[-1]) for line in out[-2:]] == [("A", "4"), ("B", "6")]


def test_score_smoke_and_witnesses():
    smoke(["score", "patience", "service", "weights", "groups", "wheelchair", "breakdowns"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("score", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("In the score of a car, the weight of its riders is", 0) >= 5, found
    assert found.get("In the score of a car, the weight of its calls is", 0) >= 5, found
    measure = (found.get("In the score of a car, a car that moves away from the floor of the call", 0)
               + found.get("In the score of a car, the distance is", 0))
    assert measure >= 5, found
