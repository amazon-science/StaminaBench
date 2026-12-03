"""Sectors on hand-derived workloads: the sectors of 6 to 9 floors and 2 or 3 cars, the policy SECTOR with the ranks
NEAREST and LEAST, the cars outside the sector, the position NEXT of moving cars, and the sector count."""

from staminabench.benchmarks.elevator_sim.describe import describe_spec
from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def sector_spec(rank="NEAREST", position="FLOOR", **core):
    return spec_of(policy="SECTOR", features={"sectorpolicy": {"rank": rank, "position": position}}, **core)


def test_the_text_lists_the_sectors_of_the_formula():
    # floor f is in sector ⌊f × n / floors⌋: 8 floors and 3 cars give 0 to 2, 3 to 5, 6 and 7; 7 floors and 2 cars
    # give 0 to 3 and 4 to 6; 6 floors and 3 cars pairs of floors.
    text = describe_spec(sector_spec(floors=8, cars=3))
    assert ("So sector 0 holds floors 0 to 2, sector 1 holds floors 3 to 5 and sector 2 holds floors 6 and 7."
            in text)
    assert "So sector 0 holds floors 0 to 3 and sector 1 holds floors 4 to 6." in describe_spec(sector_spec(floors=7))
    assert ("So sector 0 holds floors 0 and 1, sector 1 holds floors 2 and 3 and sector 2 holds floors 4 and 5."
            in describe_spec(sector_spec(floors=6, cars=3)))


def test_a_car_in_the_sector_comes_before_a_nearer_car():
    # 8 floors, 2 cars: sectors 0 to 3 and 4 to 7. A at 3 (sector 0), B at 7 (sector 1). aaa's call 4 DOWN is in
    # sector 1: B, although A is nearer (1 against 3). bbb's call 1 UP is in sector 0: A. B counts its call as one in
    # its sector, A too. NEAREST gives 4 DOWN to A.
    workload = """
        CALL at=0 name=aaa from=4 to=0
        CALL at=0 name=bbb from=1 to=2
    """
    out = run(sector_spec(starts=(3, 7, 0)), workload)
    assert out == [
        "0 CALL aaa 4 DOWN", "0 CALL bbb 1 UP", "0 ASSIGN 4 DOWN B", "0 ASSIGN 1 UP A",
        "0 DEPART A 3 DOWN", "0 DEPART B 7 DOWN",
        # A reaches 1 at tick 2, its call in the opposite direction with no work beyond: it opens UP and takes bbb.
        # B reaches 4 at tick 3 for its call 4 DOWN.
        "2 OPEN A 1 UP", "2 BOARD bbb A", "2 CLOSE A 1", "2 DEPART A 1 UP",
        "3 OPEN A 2 NONE", "3 ALIGHT bbb A", "3 OPEN B 4 DOWN", "3 CLOSE A 2", "3 BOARD aaa B", "3 CLOSE B 4",
        "3 DEPART B 4 DOWN",
        "7 OPEN B 0 NONE", "7 ALIGHT aaa B", "7 CLOSE B 0",
        "END 8", "PASSENGER aaa DONE 7 3 4", "PASSENGER bbb DONE 3 2 1", "CAR A 2 3 2 1", "CAR B 0 7 2 1",
    ]
    assert "0 ASSIGN 4 DOWN A" in run(spec_of(starts=(3, 7, 0), features={"sectorpolicy": {
        "rank": "NEAREST", "position": "FLOOR"}}), workload)


def test_with_no_car_in_the_sector_the_nearest_car():
    # 8 floors, 3 cars: sectors 0 to 2, 3 to 5, 6 and 7. A at 3 and C at 5 are in sector 1, B at 0 in sector 0. The
    # call 7 DOWN is in sector 2, where no car is: the nearest car, C (2 floors). The call 2 DOWN is in sector 0: B,
    # although A is nearer (1 against 2). Sector counts: A 0, B 1, C 0.
    out = run(sector_spec(cars=3, starts=(3, 0, 5)), """
        CALL at=0 name=aaa from=7 to=6
        CALL at=0 name=bbb from=2 to=1
    """)
    assert out[2:4] == ["0 ASSIGN 7 DOWN C", "0 ASSIGN 2 DOWN B"]
    assert [line.split()[-1] for line in out[-3:]] == ["0", "1", "0"]


def test_the_rank_least_inside_the_sector():
    # 8 floors, 2 cars, A at 0 and B at 2, both in sector 0. Both calls of floor 1 at tick 0. 1 UP: equal distances,
    # car order: A. 1 DOWN: NEAREST gives A again; LEAST gives B, which has fewer calls (0 against 1).
    workload = """
        CALL at=0 name=aaa from=1 to=5
        CALL at=0 name=bbb from=1 to=0
    """
    assert run(sector_spec("NEAREST", starts=(0, 2, 0)), workload)[2:4] == ["0 ASSIGN 1 UP A", "0 ASSIGN 1 DOWN A"]
    assert run(sector_spec("LEAST", starts=(0, 2, 0)), workload)[2:4] == ["0 ASSIGN 1 UP A", "0 ASSIGN 1 DOWN B"]


NEXT = """
    CALL at=0 name=aaa from=0 to=6
    CALL at=4 name=bbb from=5 to=7
"""


def test_the_position_of_a_moving_car_is_the_next_floor():
    # 8 floors, 2 cars, A at 0, B at 7. A takes aaa at 0 (opens at tick 0, departs at tick 1) and reaches floor 3 at
    # tick 4. bbb's call 5 UP is in sector 1. FLOOR: A's position is 3, in sector 0, so B, the only car in sector 1,
    # gets it. NEXT: A's position is 4, in sector 1, 1 floor from 5, nearer than B (2 floors): A, and A counts both of
    # its calls as calls in its sector.
    out = run(sector_spec(position="FLOOR", starts=(0, 7, 0)), NEXT)
    assert "4 ASSIGN 5 UP B" in out
    out = run(sector_spec(position="NEXT", starts=(0, 7, 0)), NEXT)
    # A reaches 5 at tick 6 and stops for its call 5 UP; it goes on with aaa and bbb, aaa alights at 6 at tick 7 and
    # bbb at 7 at tick 8.
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "4 CALL bbb 5 UP", "4 ASSIGN 5 UP A",
        "6 OPEN A 5 UP", "6 BOARD bbb A", "6 CLOSE A 5", "6 DEPART A 5 UP",
        "7 OPEN A 6 UP", "7 ALIGHT aaa A", "7 CLOSE A 6", "7 DEPART A 6 UP",
        "8 OPEN A 7 NONE", "8 ALIGHT bbb A", "8 CLOSE A 7",
        "END 9", "PASSENGER aaa DONE 7 1 6", "PASSENGER bbb DONE 8 2 2", "CAR A 7 7 4 2", "CAR B 7 0 0 0",
    ]


def test_sectorpolicy_smoke_and_witnesses():
    smoke(["sectorpolicy", "patience", "service", "weights", "breakdowns", "zones", "priority"], n_specs=8,
          n_workloads=10)
    found = witnessed_changes("sectorpolicy", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert found.get("The position of a moving car is", 0) >= 4, found
    assert found.get("Under the policy `SECTOR`, the cars in the sector of a call", 0) >= 4, found
