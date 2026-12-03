"""Groups on hand-derived workloads: the riders count, SKIP and BLOCK, the cap at the capacity, the weight of a
group, the stop for a hall call that is not the car's call, and the CAR field people."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    CALL at=0 name=aaa from=0 to=3 group=2
    CALL at=0 name=bbb from=0 to=3 group=2
    CALL at=0 name=ccc from=0 to=3
"""


def test_skip_lets_a_passenger_with_room_board_after_a_group_without_room():
    # Capacity 3. At tick 1 aaa (2 riders) boards; bbb would make 4 riders and has no room; with SKIP ccc still tries
    # and makes 3. The call (0, UP) keeps bbb, so it loses A at the close and gets A again at tick 2 (A at 1, B at 7).
    # A opens at 3 with DOWN (work at 0 in the opposite direction), comes back, stops at 0 for that call (reason 4)
    # and opens with UP, the direction of the call. people: 2 + 1 + 2.
    out = run(spec_of(capacity=3, starts=(0, 7, 0), features={"groups": {"mode": "SKIP"}}), THREE)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 ALIGHT ccc A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "10 OPEN A 3 NONE", "10 ALIGHT bbb A", "10 CLOSE A 3",
        "END 11", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 10 7 3", "PASSENGER ccc DONE 4 1 3",
        "CAR A 3 9 4 5", "CAR B 7 0 0 0",
    ]


def test_block_ends_the_boarding_at_the_group_without_room():
    # Same workload with BLOCK: bbb has no room at tick 1, so ccc does not try; both board at 7 (2 + 1 = 3 riders).
    out = run(spec_of(capacity=3, starts=(0, 7, 0), features={"groups": {"mode": "BLOCK"}}), THREE)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 BOARD ccc A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "10 OPEN A 3 NONE", "10 ALIGHT bbb A", "10 ALIGHT ccc A", "10 CLOSE A 3",
        "END 11", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 10 7 3", "PASSENGER ccc DONE 10 7 3",
        "CAR A 3 9 4 5", "CAR B 7 0 0 0",
    ]


def test_a_group_larger_than_the_capacity_and_heavier_than_the_limit_fills_an_empty_car():
    # Capacity 2: the group of 3 counts as 2 riders and its weight 3 x 90 = 270 is cut to the load limit 200, so it
    # boards the empty car A at tick 1. bbb then has no room (riders count 2) and is not weighed. A opens at 2 with
    # DOWN for the call (0, UP) that it got again at tick 2, and bbb boards at 5. load 0 at the end, peak 200.
    spec = spec_of(capacity=2, starts=(0, 7, 0), features={
        "groups": {"mode": "SKIP"}, "weights": {"limit": 200, "default": 70, "mode": "STOP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2 group=3 kg=90
        CALL at=0 name=bbb from=0 to=2 kg=40
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "3 OPEN A 2 DOWN", "3 ALIGHT aaa A", "3 CLOSE A 2", "3 DEPART A 2 DOWN",
        "5 OPEN A 0 UP", "5 BOARD bbb A", "5 CLOSE A 0", "5 DEPART A 0 UP",
        "7 OPEN A 2 NONE", "7 ALIGHT bbb A", "7 CLOSE A 2",
        "END 8", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 7 5 2", "CAR A 2 6 4 4 0 200", "CAR B 7 0 0 0 0 0",
    ]


def test_a_group_without_room_is_not_weighed_and_does_not_stop_the_boarding_by_weight():
    # Weights STOP, groups SKIP, capacity 3. aaa (60 kg) boards; bbb, a group of 3 (weight 120), would make 4 riders:
    # it has no room, so it is not weighed and the STOP of Weights does not apply; ccc (1 + 1 riders, 110 kg) boards.
    # bbb boards at 5 (3 riders, 120 kg): peak 120.
    spec = spec_of(capacity=3, starts=(0, 7, 0), features={
        "groups": {"mode": "SKIP"}, "weights": {"limit": 200, "default": 70, "mode": "STOP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2 kg=60
        CALL at=0 name=bbb from=0 to=2 group=3 kg=40
        CALL at=0 name=ccc from=0 to=2 kg=50
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "3 OPEN A 2 DOWN", "3 ALIGHT aaa A", "3 ALIGHT ccc A", "3 CLOSE A 2", "3 DEPART A 2 DOWN",
        "5 OPEN A 0 UP", "5 BOARD bbb A", "5 CLOSE A 0", "5 DEPART A 0 UP",
        "7 OPEN A 2 NONE", "7 ALIGHT bbb A", "7 CLOSE A 2",
        "END 8", "PASSENGER aaa DONE 3 1 2", "PASSENGER bbb DONE 7 5 2", "PASSENGER ccc DONE 3 1 2",
        "CAR A 2 6 4 5 0 120", "CAR B 7 0 0 0 0 0",
    ]


def test_a_car_with_a_full_riders_count_does_not_stop_for_a_call_that_is_not_its_call():
    # stop_any, capacity 3, ROUND: (0, UP) goes to A and (3, UP) to B. A carries a group of 2 and bbb: 2 riders but a
    # riders count of 3, so at tick 4 it goes on past 3, where ccc waits on B's call (with the core's count of 2
    # riders it would stop). B comes down from 7, stops at 3 for its call in the opposite direction (reason 4) at
    # tick 5 and opens with UP. At tick 6 A opens at 5 (motion), then B goes on past 4, then A closes (doors).
    spec = spec_of(capacity=3, starts=(0, 7, 0), policy="ROUND", stop_any=True, features={"groups": {"mode": "SKIP"}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5 group=2
        CALL at=0 name=bbb from=0 to=5
        CALL at=1 name=ccc from=3 to=6
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 CALL ccc 3 UP", "1 ASSIGN 3 UP B", "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "1 DEPART B 7 DOWN",
        "5 OPEN B 3 UP", "5 BOARD ccc B", "5 CLOSE B 3", "5 DEPART B 3 UP",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 ALIGHT bbb A", "6 CLOSE A 5",
        "8 OPEN B 6 NONE", "8 ALIGHT ccc B", "8 CLOSE B 6",
        "END 9", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 6 1 5", "PASSENGER ccc DONE 8 4 3",
        "CAR A 5 5 2 3", "CAR B 6 7 2 1",
    ]


def test_groups_smoke_and_witnesses():
    smoke(["groups"], n_specs=10, n_workloads=10)
    smoke(["groups", "wheelchair", "balk", "repress", "weights", "patience", "service"], n_specs=10, n_workloads=10,
          seed=1)
    found = witnessed_changes("groups", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(v for k, v in found.items() if k != "add") >= 6, found
