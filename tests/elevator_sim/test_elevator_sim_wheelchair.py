"""Wheelchair on hand-derived workloads: 2 riders (SHARE) or a whole car (ALONE), the open ticks added when a car
opens with a wheelchair rider and when one boards, its meeting with groups, and the CAR field held."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_share_counts_two_riders_and_holds_the_door():
    # Capacity 3, SHARE, 1 extra tick. At tick 1 aaa boards (1 rider), bbb in a wheelchair makes 3 and boards, and
    # its BOARD adds 1 open tick (2, then 1 after the doors step), so A stays open; ccc has no room in both doors
    # steps. A closes at 2, (0, UP) loses A and gets it again at 3. A opens at 3 with bbb inside: 2 open ticks, so
    # it closes at 6. held: 1 (boarding) + 1 (opening).
    spec = spec_of(capacity=3, starts=(0, 7, 0), features={"wheelchair": {"mode": "SHARE", "extra": 1}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=0 to=3 chair=1
        CALL at=0 name=ccc from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A",
        "2 CLOSE A 0", "2 DEPART A 0 UP",
        "3 ASSIGN 0 UP A",
        "5 OPEN A 3 DOWN", "5 ALIGHT aaa A", "5 ALIGHT bbb A",
        "6 CLOSE A 3", "6 DEPART A 3 DOWN",
        "9 OPEN A 0 UP", "9 BOARD ccc A", "9 CLOSE A 0", "9 DEPART A 0 UP",
        "12 OPEN A 3 NONE", "12 ALIGHT ccc A", "12 CLOSE A 3",
        "END 13", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 5 1 4", "PASSENGER ccc DONE 12 9 3",
        "CAR A 3 9 4 2", "CAR B 7 0 0 0",
    ]


def test_alone_needs_an_empty_car_and_fills_it():
    # Capacity 3, ALONE, 2 extra ticks: bbb counts as 3 riders. At tick 1 aaa boards, bbb has no room, ccc boards.
    # A comes back for (0, UP) and opens at 0 at 7 with no riders: bbb boards (3 open ticks, 2 after that doors
    # step), and ddd, who arrived at 6, has no room in the steps of 7, 8 and 9. A closes at 9; (0, UP) loses it and
    # gets it again at 10. A opens at 3 with bbb inside, 3 open ticks: it closes at 14. held: 2 + 2.
    spec = spec_of(capacity=3, starts=(0, 7, 0), features={"wheelchair": {"mode": "ALONE", "extra": 2}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3
        CALL at=0 name=bbb from=0 to=3 chair=1
        CALL at=0 name=ccc from=0 to=3
        CALL at=6 name=ddd from=0 to=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD ccc A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 ALIGHT ccc A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "6 CALL ddd 0 UP",
        "7 OPEN A 0 UP", "7 BOARD bbb A",
        "9 CLOSE A 0", "9 DEPART A 0 UP",
        "10 ASSIGN 0 UP A",
        "12 OPEN A 3 DOWN", "12 ALIGHT bbb A",
        "14 CLOSE A 3", "14 DEPART A 3 DOWN",
        "17 OPEN A 0 UP", "17 BOARD ddd A", "17 CLOSE A 0", "17 DEPART A 0 UP",
        "19 OPEN A 2 NONE", "19 ALIGHT ddd A", "19 CLOSE A 2",
        "END 20", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 12 7 5", "PASSENGER ccc DONE 4 1 3",
        "PASSENGER ddd DONE 19 11 2", "CAR A 2 14 6 4", "CAR B 7 0 0 0",
    ]


def test_block_of_groups_also_stops_at_a_wheelchair_without_room():
    # Groups BLOCK, SHARE, capacity 3: aaa (a group of 2) boards; bbb in a wheelchair (2 riders) has no room, so
    # the boarding ends and ccc does not try. At 7 bbb boards (+1 open tick) and ccc makes 3 riders; A closes at 8
    # and opens at 3 with bbb inside (2 open ticks). CAR A: people 2 + 1 + 1, held 1 + 1.
    spec = spec_of(capacity=3, starts=(0, 7, 0), features={
        "groups": {"mode": "BLOCK"}, "wheelchair": {"mode": "SHARE", "extra": 1}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=3 group=2
        CALL at=0 name=bbb from=0 to=3 chair=1
        CALL at=0 name=ccc from=0 to=3
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 ASSIGN 0 UP A",
        "4 OPEN A 3 DOWN", "4 ALIGHT aaa A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 BOARD ccc A",
        "8 CLOSE A 0", "8 DEPART A 0 UP",
        "11 OPEN A 3 NONE", "11 ALIGHT bbb A", "11 ALIGHT ccc A",
        "12 CLOSE A 3",
        "END 13", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 11 7 4", "PASSENGER ccc DONE 11 7 4",
        "CAR A 3 9 4 4 2", "CAR B 7 0 0 0 0",
    ]


def test_a_wheelchair_group_counts_k_plus_one_riders():
    # Groups SKIP, SHARE, capacity 4: aaa, a wheelchair group of 2, counts as 3 riders and boards (+1 open tick);
    # bbb, a group of 2, would make 5 and has no room in the steps of 1 and 2; ccc makes 4. A opens at 2 with aaa
    # inside (2 open ticks) and comes back for bbb. people: 2 + 1 + 2, held: 1 + 1.
    spec = spec_of(capacity=4, starts=(0, 7, 0), features={
        "groups": {"mode": "SKIP"}, "wheelchair": {"mode": "SHARE", "extra": 1}})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=2 group=2 chair=1
        CALL at=0 name=bbb from=0 to=2 group=2
        CALL at=0 name=ccc from=0 to=2
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 CALL ccc 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD ccc A",
        "2 CLOSE A 0", "2 DEPART A 0 UP",
        "3 ASSIGN 0 UP A",
        "4 OPEN A 2 DOWN", "4 ALIGHT aaa A", "4 ALIGHT ccc A",
        "5 CLOSE A 2", "5 DEPART A 2 DOWN",
        "7 OPEN A 0 UP", "7 BOARD bbb A", "7 CLOSE A 0", "7 DEPART A 0 UP",
        "9 OPEN A 2 NONE", "9 ALIGHT bbb A", "9 CLOSE A 2",
        "END 10", "PASSENGER aaa DONE 4 1 3", "PASSENGER bbb DONE 9 7 2", "PASSENGER ccc DONE 4 1 3",
        "CAR A 2 6 4 5 2", "CAR B 7 0 0 0 0",
    ]


def test_wheelchair_smoke_and_witnesses():
    smoke(["wheelchair"], n_specs=10, n_workloads=10)
    smoke(["wheelchair", "groups", "weights", "service"], n_specs=10, n_workloads=10, seed=2)
    found = witnessed_changes("wheelchair", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A wheelchair passenger", 0) >= 4, found
    assert found.get("The open ticks that wheelchair passengers add to a car are", 0) >= 6, found
