"""Lightest on hand-derived workloads: the policies LIGHT and CALLS, the head count by `count` (riders, or also the
passengers who wait in the car's calls), groups in the riders count, the field <heads>, smoke and witnesses."""

from elevator_sim_helpers import run, smoke, spec_of, witnessed_changes


def lightest(count="RIDERS"):
    return {"lightest": {"count": count}}


def test_light_prefers_the_empty_car():
    # At tick 2 A (floor 1) has 2 riders and B (floor 7) none: LIGHT gives (2, UP) to B although A is nearer. A
    # passes 2 at tick 3 (not its call). B comes down and stops at 2 for its call in the opposite direction. Both
    # head counts at the ASSIGN events are 0 (A at tick 0, before anyone boarded; B at tick 2).
    spec = spec_of(starts=(0, 7, 0), policy="LIGHT", features=lightest())
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=5
        CALL at=0 name=bbb from=0 to=5
        CALL at=2 name=ccc from=2 to=6
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 CALL bbb 0 UP", "0 ASSIGN 0 UP A", "0 OPEN A 0 UP",
        "1 BOARD aaa A", "1 BOARD bbb A", "1 CLOSE A 0", "1 DEPART A 0 UP",
        "2 CALL ccc 2 UP", "2 ASSIGN 2 UP B", "2 DEPART B 7 DOWN",
        "6 OPEN A 5 NONE", "6 ALIGHT aaa A", "6 ALIGHT bbb A", "6 CLOSE A 5",
        "7 OPEN B 2 UP", "7 BOARD ccc B", "7 CLOSE B 2", "7 DEPART B 2 UP",
        "11 OPEN B 6 NONE", "11 ALIGHT ccc B", "11 CLOSE B 6",
        "END 12", "PASSENGER aaa DONE 6 1 5", "PASSENGER bbb DONE 6 1 5", "PASSENGER ccc DONE 11 5 4",
        "CAR A 5 5 2 0", "CAR B 6 9 2 0",
    ]


def _count_run(count):
    spec = spec_of(starts=(7, 0, 0), policy="LIGHT", features=lightest(count))
    return run(spec, """
        CALL at=0 name=aaa from=0 to=4
        CALL at=0 name=bbb from=5 to=1
        CALL at=0 name=ccc from=5 to=1
        CALL at=2 name=eee from=3 to=0
    """)


def test_riders_count_only_riders():
    # Tick 0: (0, UP) goes to B (equal head counts 0, B nearer) and (5, DOWN) to A (0 and 0, A nearer). At tick 2 B
    # has the rider aaa and A none yet (bbb and ccc board A in the doors step after the assignment): RIDERS gives
    # (3, DOWN) to A, with head count 0 against 1.
    assert _count_run("RIDERS") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 5 DOWN", "0 CALL ccc 5 DOWN", "0 ASSIGN 0 UP B", "0 ASSIGN 5 DOWN A",
        "0 DEPART A 7 DOWN", "0 OPEN B 0 UP",
        "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART B 0 UP",
        "2 OPEN A 5 DOWN", "2 CALL eee 3 DOWN", "2 ASSIGN 3 DOWN A", "2 BOARD bbb A", "2 BOARD ccc A",
        "2 CLOSE A 5", "2 DEPART A 5 DOWN",
        "4 OPEN A 3 DOWN", "4 BOARD eee A", "4 CLOSE A 3", "4 DEPART A 3 DOWN",
        "5 OPEN B 4 NONE", "5 ALIGHT aaa B", "5 CLOSE B 4",
        "6 OPEN A 1 DOWN", "6 ALIGHT bbb A", "6 ALIGHT ccc A", "6 CLOSE A 1", "6 DEPART A 1 DOWN",
        "7 OPEN A 0 NONE", "7 ALIGHT eee A", "7 CLOSE A 0",
        "END 8", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 6 2 4", "PASSENGER ccc DONE 6 2 4",
        "PASSENGER eee DONE 7 2 3", "CAR A 0 7 4 0", "CAR B 4 4 2 0",
    ]


def test_people_count_the_passengers_who_wait_in_its_calls():
    # With PEOPLE, at tick 2 A's head count is 0 riders plus bbb and ccc, who wait in its call (5, DOWN): 2, against
    # 1 for B (aaa): B gets (3, DOWN). <heads>: A got (5, DOWN) at tick 0 with bbb and ccc waiting in it, 2; B got
    # (0, UP) with aaa waiting in it, 1, and (3, DOWN) with the rider aaa and eee waiting in the new call, 2.
    assert _count_run("PEOPLE") == [
        "0 CALL aaa 0 UP", "0 CALL bbb 5 DOWN", "0 CALL ccc 5 DOWN", "0 ASSIGN 0 UP B", "0 ASSIGN 5 DOWN A",
        "0 DEPART A 7 DOWN", "0 OPEN B 0 UP",
        "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART B 0 UP",
        "2 OPEN A 5 DOWN", "2 CALL eee 3 DOWN", "2 ASSIGN 3 DOWN B", "2 BOARD bbb A", "2 BOARD ccc A",
        "2 CLOSE A 5", "2 DEPART A 5 DOWN",
        "5 OPEN B 4 DOWN", "5 ALIGHT aaa B", "5 CLOSE B 4", "5 DEPART B 4 DOWN",
        "6 OPEN A 1 NONE", "6 ALIGHT bbb A", "6 ALIGHT ccc A", "6 OPEN B 3 DOWN", "6 CLOSE A 1", "6 BOARD eee B",
        "6 CLOSE B 3", "6 DEPART B 3 DOWN",
        "9 OPEN B 0 NONE", "9 ALIGHT eee B", "9 CLOSE B 0",
        "END 10", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 6 2 4", "PASSENGER ccc DONE 6 2 4",
        "PASSENGER eee DONE 9 4 3", "CAR A 1 6 2 2", "CAR B 0 8 4 3",
    ]


def test_calls_counts_a_group_as_its_riders():
    # CALLS: the head count plus the calls. At tick 1 (6, UP) goes to A: 0 + 0 against B's 0 + 1 (its call (0, UP),
    # aaa boards after the assignment). At tick 2 B has the group of 2 aaa as rider: riders count 2 + 0 calls = 2,
    # while A has 0 riders + 1 call (bbb has not boarded yet) = 1, so A gets (2, UP) although B is nearer. The
    # field <people> of Groups comes before <heads>.
    spec = spec_of(starts=(7, 0, 0), policy="CALLS", features={"groups": {"mode": "SKIP"}, **lightest()})
    out = run(spec, """
        CALL at=0 name=aaa from=0 to=4 group=2
        CALL at=1 name=bbb from=6 to=7
        CALL at=2 name=ccc from=2 to=5
    """)
    assert out == [
        "0 CALL aaa 0 UP", "0 ASSIGN 0 UP B", "0 OPEN B 0 UP",
        "1 CALL bbb 6 UP", "1 ASSIGN 6 UP A", "1 BOARD aaa B", "1 CLOSE B 0", "1 DEPART A 7 DOWN",
        "1 DEPART B 0 UP",
        "2 OPEN A 6 UP", "2 CALL ccc 2 UP", "2 ASSIGN 2 UP A", "2 BOARD bbb A", "2 CLOSE A 6", "2 DEPART A 6 UP",
        "3 OPEN A 7 DOWN", "3 ALIGHT bbb A", "3 CLOSE A 7", "3 DEPART A 7 DOWN",
        "5 OPEN B 4 NONE", "5 ALIGHT aaa B", "5 CLOSE B 4",
        "8 OPEN A 2 UP", "8 BOARD ccc A", "8 CLOSE A 2", "8 DEPART A 2 UP",
        "11 OPEN A 5 NONE", "11 ALIGHT ccc A", "11 CLOSE A 5",
        "END 12", "PASSENGER aaa DONE 5 1 4", "PASSENGER bbb DONE 3 1 1", "PASSENGER ccc DONE 11 6 3",
        "CAR A 5 10 4 2 0", "CAR B 4 4 2 2 0",
    ]


def test_lightest_smoke_and_witnesses():
    smoke(["lightest"], n_specs=10, n_workloads=10)
    smoke(["lightest", "groups", "wheelchair", "patience", "repress", "service"], n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("lightest", n_specs=6)
    assert found.get("add", 0) >= 5, found
    assert sum(found.values()) >= 10, found
