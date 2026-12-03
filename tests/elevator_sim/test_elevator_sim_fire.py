"""Fire on hand-derived workloads."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_lobby_recall_turns_back_and_evacuates():
    # FIRE at tick 3: A is moving up between 2 and 3 with aaa, B is idle at 7. B departs toward the lobby in the
    # departure step. A reaches 3 at tick 4 moving away from the lobby: it turns back with no event and goes on; it
    # passes 2, where bbb waits, and reaches the lobby at 7: it opens with NONE, aaa (to 5) is evacuated, and A is
    # parked (its open ticks become 1 instead of letting it close). CLEAR at 8 gives A 1 open tick, so it closes in
    # that doors step; bbb's call goes to B, whose floor is 2 (it is moving down from 2), so B halts at 1 and
    # comes back up.
    spec = spec_of(starts=(0, 7, 0), features={"fire": {"floor": "LOBBY", "riders": "LEAVE"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        FIRE at=3
        CALL at=4 name=bbb from=2 to=6
        CLEAR at=8
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "3 FIRE", "3 DEPART B 7 DOWN",
        "4 CALL bbb 2 UP",
        "7 OPEN A 0 NONE", "7 EVACUATE aaa A", "7 RECALL A 0",
        "8 CLEAR", "8 ASSIGN 2 UP B", "8 CLOSE A 0",
        "9 HALT B 1", "9 DEPART B 1 UP",
        "10 OPEN B 2 UP", "10 BOARD bbb B", "10 CLOSE B 2", "10 DEPART B 2 UP",
        "14 OPEN B 6 NONE", "14 ALIGHT bbb B", "14 CLOSE B 6",
        "END 15", "PASSENGER aaa LEFT 7 1 6", "PASSENGER bbb DONE 14 6 4", "CAR A 0 6 2", "CAR B 6 11 2",
        "FIRETIME 5",
    ]


def test_top_recall_closes_open_cars_and_parks_them():
    # A opened at 0 for aaa at tick 0 (2 open ticks). FIRE at tick 1 comes before the doors step: the call loses A,
    # A closes at once, and both cars depart toward the top floor, 5, which they reach at tick 6 and are parked.
    # CLEAR at 9 gives both 2 open ticks; aaa's call goes to A (both are 5 floors away, car order), which closes at
    # tick 10 and fetches aaa.
    spec = spec_of(floors=6, dwell=2, features={"fire": {"floor": "TOP", "riders": "WAIT"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2
        FIRE at=1
        CLEAR at=9
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 FIRE", "1 CLOSE A 0", "1 DEPART A 0 UP", "1 DEPART B 0 UP",
        "6 OPEN A 5 NONE", "6 RECALL A 5", "6 OPEN B 5 NONE", "6 RECALL B 5",
        "9 CLEAR", "9 ASSIGN 0 UP A",
        "10 CLOSE A 5", "10 CLOSE B 5", "10 DEPART A 5 DOWN",
        "15 OPEN A 0 UP", "15 BOARD aaa A",
        "16 CLOSE A 0", "16 DEPART A 0 UP",
        "18 OPEN A 2 NONE", "18 ALIGHT aaa A",
        "19 CLOSE A 2",
        "END 20", "PASSENGER aaa DONE 18 15 3", "CAR A 2 12 4", "CAR B 5 5 1", "FIRETIME 8",
    ]


def test_wait_riders_alight_at_the_recall_floor_and_wait_there():
    # aaa rides A up from 3 when FIRE comes at tick 2; A turns back at 5 and reaches the lobby at tick 8, where every
    # rider alights: aaa begins to wait at 0. B (from 7) is parked at the lobby at tick 9. CLEAR at 10: aaa's call
    # goes to A (both at 0, car order), A takes aaa's direction in the doors step and aaa boards; both cars close.
    spec = spec_of(starts=(3, 7, 0), features={"fire": {"floor": "LOBBY", "riders": "WAIT"}})
    out = run(spec, """
        CALL at=0 name=aaa from=3 to=6
        FIRE at=2
        FIRE at=4
        CLEAR at=10
        CLEAR at=12
    """)
    assert out == [
        "0 CALL aaa 3 UP", "0 ASSIGN 3 UP A", "0 OPEN A 3 UP",
        "1 BOARD aaa A", "1 CLOSE A 3", "1 DEPART A 3 UP",
        "2 FIRE", "2 DEPART B 7 DOWN",
        "8 OPEN A 0 NONE", "8 ALIGHT aaa A", "8 CALL aaa 0 UP", "8 RECALL A 0",
        "9 OPEN B 0 NONE", "9 RECALL B 0",
        "10 CLEAR", "10 ASSIGN 0 UP A", "10 BOARD aaa A", "10 CLOSE A 0", "10 CLOSE B 0", "10 DEPART A 0 UP",
        "16 OPEN A 6 NONE", "16 ALIGHT aaa A", "16 CLOSE A 6",
        "END 17", "PASSENGER aaa DONE 16 3 13", "CAR A 6 13 3", "CAR B 0 7 1", "FIRETIME 8",
    ]


def test_fire_smoke_and_witnesses():
    smoke(["fire"], n_specs=6, n_workloads=10)
    smoke(["patience", "service", "breakdowns", "fire", "weights"], n_specs=6, n_workloads=10, seed=1)
    found = witnessed_changes("fire", n_specs=5)
    assert found.get("add", 0) >= 4 and sum(v for k, v in found.items() if k != "add") >= 8, found
